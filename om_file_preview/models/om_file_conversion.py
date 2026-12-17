import logging
import os
import shutil
import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None

from odoo import api, fields, models
from odoo.tools import BinaryBytes

_logger = logging.getLogger(__name__)

CONVERTIBLE_EXTENSIONS = frozenset((
    'doc', 'docm', 'docx', 'dot', 'dotm', 'dotx', 'odt', 'ott', 'rtf',
    'ods', 'ots', 'xls', 'xlsb', 'xlsm', 'xlsx', 'xltm', 'xltx',
    'odp', 'otp', 'pot', 'potm', 'potx', 'pps', 'ppsm', 'ppsx', 'ppt', 'pptm', 'pptx',
))
CONVERTER_PATHS = (
    '/usr/bin/soffice',
    '/usr/lib/libreoffice/program/soffice',
    '/opt/libreoffice/program/soffice',
    '/snap/bin/libreoffice',
    '/Applications/LibreOffice.app/Contents/MacOS/soffice',
    'C:\\Program Files\\LibreOffice\\program\\soffice.exe',
)
CONVERSION_TIMEOUT = 90  # seconds
KEEP_DAYS = 30

# The files come from anyone: no macro runs, and no linked image or document is fetched from another address.
CONVERTER_PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse">
<value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse">
<value>3</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks"
oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableActiveContent" oor:op="fuse">
<value>true</value></prop></item>
</oor:items>
"""


def _lift_memory_limit():
    """ The converter reserves more address space than the memory limit of an Odoo worker. """
    hard = resource.getrlimit(resource.RLIMIT_AS)[1]
    resource.setrlimit(resource.RLIMIT_AS, (hard, hard))


class OmFileConversion(models.Model):
    """ The PDF of an office document, made in the background by LibreOffice when the server has it.

    The rows are read and created with sudo() by the controller, once the user is known to have access to the file. """
    _name = 'om.file.conversion'
    _description = 'Office File Converted to PDF'
    _rec_name = 'checksum'

    checksum = fields.Char(required=True, readonly=True)
    extension = fields.Char(required=True, readonly=True)
    res_model = fields.Char(readonly=True)
    res_id = fields.Many2oneReference(model_field='res_model', readonly=True)
    res_field = fields.Char(readonly=True)
    state = fields.Selection(
        [('pending', 'Waiting'), ('done', 'Done'), ('failed', 'Failed')],
        default='pending', required=True, readonly=True)
    pdf = fields.Binary(readonly=True, attachment=True)
    last_use = fields.Datetime(default=fields.Datetime.now, readonly=True)

    _checksum_uniq = models.Constraint('unique(checksum, extension)', 'A file is converted only once.')

    @api.model
    def _find_converter(self):
        """ The path of LibreOffice on the server, False without it. """
        for name in ('soffice', 'libreoffice'):
            if path := shutil.which(name):
                return path
        return next((path for path in CONVERTER_PATHS if os.path.exists(path)), False)

    @api.model
    def _get_converter(self):
        """ The path of LibreOffice, False when it is missing or turned off in the settings. """
        if not self.env['ir.config_parameter'].sudo().get_bool('om_file_preview.exact', True):
            return False
        return self._find_converter()

    @api.model
    def _request(self, record, field, checksum, extension, retry=False):
        """ The conversion of a file, queued when it is not done yet.

        :param retry: queue a file that failed before
        """
        domain = [('checksum', '=', checksum), ('extension', '=', extension)]
        conversion = self.search(domain)
        source = {'res_model': record._name, 'res_id': record.id, 'res_field': field}
        if not conversion:
            self.env.cr.execute(
                """INSERT INTO om_file_conversion (checksum, extension, res_model, res_id, res_field, state, last_use,
                                                   create_uid, create_date, write_uid, write_date)
                   VALUES (%s, %s, %s, %s, %s, 'pending', now() at time zone 'UTC',
                           %s, now() at time zone 'UTC', %s, now() at time zone 'UTC')
                   ON CONFLICT (checksum, extension) DO NOTHING""",
                [checksum, extension, record._name, record.id, field, self.env.uid, self.env.uid])
            conversion = self.search(domain)
            self._trigger_queue()
        elif retry and conversion.state == 'failed':
            conversion.write({**source, 'state': 'pending'})
            self._trigger_queue()
        return conversion

    @api.model
    def _trigger_queue(self):
        self.env.ref('om_file_preview.ir_cron_convert_files').sudo()._trigger()

    @api.model
    def _cron_convert(self, limit=20):
        """ Convert the files waiting, one at a time. """
        conversions = self.search([('state', '=', 'pending')], limit=limit, order='id')
        self.env['ir.cron']._commit_progress(remaining=self.search_count([('state', '=', 'pending')]))
        for conversion in conversions:
            pdf = conversion._convert()
            conversion.write({
                'state': 'done' if pdf else 'failed',
                'pdf': BinaryBytes(pdf) if pdf else False,
                'last_use': fields.Datetime.now(),
            })
            if not self.env['ir.cron']._commit_progress(1):
                break

    def _read_source(self):
        """ The content of the file to convert, False when it is gone or was changed since. """
        self.ensure_one()
        if self.res_model not in self.env:
            return False
        record = self.env[self.res_model].browse(self.res_id).exists()
        if not record or self.res_field not in record._fields:
            return False
        stream = self.env['ir.binary']._get_stream_from(record, self.res_field)
        if stream.type == 'url' or stream.etag != self.checksum:
            return False
        return stream.read()

    def _convert(self):
        """ The file as a PDF, False when LibreOffice cannot make it. """
        self.ensure_one()
        converter = self._get_converter()
        content = converter and self.extension in CONVERTIBLE_EXTENSIONS and self._read_source()
        if not content:
            return False
        with tempfile.TemporaryDirectory(prefix='om_file_preview_') as folder:
            folder = Path(folder)
            (folder / 'profile' / 'user').mkdir(parents=True)
            (folder / 'profile' / 'user' / 'registrymodifications.xcu').write_text(CONVERTER_PROFILE, encoding='utf-8')
            source = folder / f'source.{self.extension}'
            source.write_bytes(content)
            try:
                subprocess.run(
                    [
                        converter, f'-env:UserInstallation={(folder / "profile").as_uri()}',
                        '--headless', '--norestore', '--nolockcheck', '--nodefault',
                        '--convert-to', 'pdf', '--outdir', str(folder), str(source),
                    ],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=CONVERSION_TIMEOUT, check=True,
                    preexec_fn=_lift_memory_limit if resource else None)
                return (folder / 'source.pdf').read_bytes()
            except (OSError, subprocess.SubprocessError) as error:
                _logger.warning("File %s (.%s) could not be converted to PDF: %s", self.checksum, self.extension, error)
                return False

    @api.autovacuum
    def _gc_conversions(self):
        """ Drop the PDF files nobody opened for a while. """
        self.search([('last_use', '<', fields.Datetime.now() - timedelta(days=KEEP_DAYS))]).unlink()

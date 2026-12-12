import csv
import io
import unicodedata
from urllib.parse import urlencode

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes


class FecExportWizard(models.TransientModel):
    _inherit = 'l10n_fr.fec.export.wizard'

    company_id = fields.Many2one('res.company', required=True,
        default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)])

    @api.onchange('company_id')
    def _onchange_fec_company(self):
        self.excluded_journal_ids = False
        self.fec_confirm_lock = False
        self.fec_file = False
        self.filename = False

    def write(self, vals):
        if 'company_id' in vals:
            self.check_access('write')
            if vals['company_id'] not in self.env.user.company_ids.ids:
                raise UserError(self.env._("Select an authorized company."))
            for wizard in self:
                if wizard.company_id.id != vals['company_id'] and wizard.fec_file:
                    raise UserError(self.env._("Create a new FEC assistant to change company."))
        return super().write(vals)

    fec_file = fields.Binary(readonly=True, attachment=False)
    fec_encoding = fields.Selection([
        ('utf-8', 'UTF-8'), ('iso-8859-15', 'ISO-8859-15'),
    ], string='Encoding', required=True, default='utf-8')
    fec_confirm_lock = fields.Boolean(
        string='Lock the period up to the end date',
        help="An official FEC (Test File unticked) sets the Global Lock Date of the company to the end date, as Odoo "
             "does when it generates an official FEC: no entry up to that date can be posted or changed any more. "
             "Nothing changes if the lock date is already on or after the end date. An accounting administrator can "
             "move the Global Lock Date back later in the Accounting settings; the Hard Lock Date is never changed.")

    @api.onchange('test_file', 'date_from', 'date_to', 'export_type', 'excluded_journal_ids', 'fec_encoding',
                  'company_id')
    def _onchange_fec_confirm_lock(self):
        self.fec_confirm_lock = False

    def _fec_encode(self, content):
        self.ensure_one()
        if self.fec_encoding == 'utf-8':
            return content
        text = content.decode('utf-8')
        try:
            return text.encode('iso-8859-15', errors='strict')
        except UnicodeEncodeError:
            reader = csv.reader(io.StringIO(text, newline=''), delimiter='|')
            headers = next(reader, [])
            details = []
            count = 0
            for number, row in enumerate(reader, 2):
                for index, value in enumerate(row):
                    for char in sorted(set(value)):
                        try:
                            char.encode('iso-8859-15')
                        except UnicodeEncodeError:
                            count += 1
                            if len(details) < 20:
                                details.append(self.env._(
                                    "Row %(row)s — journal %(journal)s — entry %(entry)s — field %(field)s: "
                                    "%(character)s (%(code)s, %(name)s)",
                                    row=number, journal=row[0], entry=row[2] if len(row) > 2 else '',
                                    field=headers[index] if index < len(headers) else str(index + 1),
                                    character=repr(char), code=f'U+{ord(char):04X}',
                                    name=unicodedata.name(char, 'UNKNOWN')))
            raise UserError(self.env._(
                "ISO-8859-15 cannot represent some characters. Select UTF-8. No characters have been replaced.\n"
                "Detected incompatible character groups: %(count)s (first 20 shown).\n%(details)s",
                count=count, details='\n'.join(details))) from None

    def generate_fec(self):
        self.ensure_one()
        self.check_access('write')
        company = self.company_id
        if not company or company not in self.env.companies:
            raise UserError(self.env._("Select an authorized company."))
        # The company and its branches selected in the company switcher, as the Odoo export does; never
        # another company, whose accounts have no code for this one.
        companies = company._accessible_branches()
        # Inspect all selected journals before company rules can hide them.
        if any(journal.company_id not in companies for journal in self.sudo().excluded_journal_ids):
            raise UserError(self.env._("Excluded journals must belong to the selected company or its branches."))
        self = self.with_context(allowed_company_ids=(company | companies).ids).with_company(company)
        if not self.date_from or not self.date_to or self.date_from > self.date_to:
            raise UserError(self.env._("Please select a valid date range."))
        if not self.test_file:
            if self.export_type != 'official' or self.excluded_journal_ids:
                raise UserError(self.env._("An export with unposted entries or excluded journals requires test mode."))
            if not self.fec_confirm_lock:
                raise UserError(self.env._(
                    "Confirm the accounting lock before generating an official file outside test mode."))
        lock_requested = not self.test_file
        company = self.env.company
        with self.env.cr.savepoint():
            # Generate using the native test mode, without advancing the lock.
            if lock_requested:
                self.write({'test_file': True})
            result = super(FecExportWizard, self.with_context(fec_test_mode=True)).generate_fec()
            content = self._fec_encode(b''.join(result['file_content']))
            self.write({'filename': result['file_name'], 'fec_file': BinaryBytes(content), 'fec_confirm_lock': False,
                        'test_file': not lock_requested})
            # Preserve the native lock condition and all company.write checks.
            if lock_requested and (not company.fiscalyear_lock_date or company.fiscalyear_lock_date < self.date_to):
                company.write({'fiscalyear_lock_date': self.date_to})
        return dict(result, file_content=[content])

    def create_fec_report_action(self):
        self.ensure_one()
        self.generate_fec()
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?' + urlencode({
                'model': self._name, 'id': self.id, 'field': 'fec_file',
                'filename_field': 'filename', 'download': 'true',
            }),
            'target': 'download',
        }

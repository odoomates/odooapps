import base64
import binascii

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.exceptions import UserError
from odoo.fields import Datetime
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import BinaryBytes, replace_exceptions

from odoo.addons.mail.tools.discuss import Store

from ..models.om_file_conversion import CONVERTIBLE_EXTENSIONS

MAX_THUMBNAIL_SIZE = 500 * 1024


class OmFilePreview(http.Controller):

    def _get_source(self, model, res_id, field, access_token, name):
        """ The file as ``/web/content`` would serve it to the user.

        :return: (record, checksum, extension)
        """
        extension = (name or '').rpartition('.')[2].lower()
        conversions = request.env['om.file.conversion'].sudo()
        if not request.env.user._is_internal() or extension not in CONVERTIBLE_EXTENSIONS \
                or not conversions._get_converter() or model not in request.env:
            raise NotFound
        if field not in request.env[model]._fields or request.env[model]._fields[field].type != 'binary':
            raise NotFound
        with replace_exceptions(UserError, by=NotFound()):
            binary = request.env['ir.binary']
            record = binary._find_record(None, model, int(res_id), access_token, field=field)
            stream = binary._get_stream_from(record, field)
        max_size = max(request.env['ir.config_parameter'].sudo().get_int('om_file_preview.max_size', 50), 1)
        if stream.type == 'url' or not stream.etag or (stream.size or 0) > max_size * 1024 * 1024:
            raise NotFound
        return record, stream.etag, extension

    @http.route('/om_file_preview/exact', type='jsonrpc', auth='user')
    def exact(self, model, res_id, field, name, access_token=None, retry=False):
        """ Ask for the PDF of an office document, made in the background.

        :return: pending, done or failed
        """
        record, checksum, extension = self._get_source(model, res_id, field, access_token, name)
        conversions = request.env['om.file.conversion'].sudo()
        return conversions._request(record, field, checksum, extension, retry=retry).state

    @http.route('/om_file_preview/exact/pdf', type='http', auth='user')
    def exact_pdf(self, model, res_id, field, name, access_token=None, **kwargs):
        _record, checksum, extension = self._get_source(model, res_id, field, access_token, name)
        conversion = request.env['om.file.conversion'].sudo().search([
            ('checksum', '=', checksum), ('extension', '=', extension), ('state', '=', 'done'),
        ])
        if not conversion:
            raise NotFound
        conversion.last_use = Datetime.now()
        pdf = conversion.pdf.content
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf)),
            ('Content-Disposition', content_disposition(name.rpartition('.')[0] + '.pdf', 'inline')),
            ('Cache-Control', 'private, no-cache'),
            ('X-Content-Type-Options', 'nosniff'),
        ])

    @http.route('/om_file_preview/thumbnail', type='jsonrpc', auth='user')
    def thumbnail(self, attachment_id, thumbnail, access_token=None):
        """ Keep the first page of a file, drawn by the browser of a user who may change the file. """
        attachment = request.env['ir.attachment'].browse(int(attachment_id)).exists()
        if not attachment or (
            not attachment.has_access('write') and not attachment._has_attachments_ownership([access_token])
        ):
            raise NotFound
        try:
            image = base64.b64decode(thumbnail, validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise NotFound from None
        if not image.startswith(b'\xff\xd8\xff') or len(image) > MAX_THUMBNAIL_SIZE:
            raise NotFound
        attachment_sudo = attachment.sudo()  # the access is checked above
        if not attachment_sudo.thumbnail:
            attachment_sudo.thumbnail = BinaryBytes(image)
            Store(bus_channel=attachment_sudo).add(attachment_sudo, ['has_thumbnail'])

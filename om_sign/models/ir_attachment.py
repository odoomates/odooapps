from odoo import api, models
from odoo.exceptions import UserError

# what makes an attachment the file it is
FILE_FIELDS = {'raw', 'datas', 'db_datas', 'store_fname', 'type', 'url', 'mimetype', 'res_model', 'res_id',
               'res_field'}


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _signed_pdfs(self):
        """ :return: the attachments that are the signed PDF of a request """
        files = self.sudo().filtered(lambda file: file.res_model == 'sign.request' and not file.res_field)
        if not files:
            return files
        return self.env['sign.request'].sudo().search(
            [('signed_attachment_id', 'in', files.ids)]).signed_attachment_id & files

    def _check_signed_files(self):
        """ The document of a request sent, the signatures and the signed PDF are kept as they were made. """
        drawn = self.sudo().filtered(
            lambda file: file.res_field and file.res_model in ('sign.request.signer', 'sign.request.value'))
        documents = self.sudo().filtered(lambda file: file.res_field and file.res_model == 'sign.request')
        requests = self.env['sign.request'].sudo().browse(documents.mapped('res_id')).exists()
        if drawn or any(request.state != 'draft' for request in requests) or self._signed_pdfs():
            raise UserError(self.env._('A signature request changes as it is signed, not by hand.'))

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        if not self.env.su:
            attachments._check_signed_files()
        return attachments

    def write(self, vals):
        by_hand = not self.env.su and FILE_FIELDS & set(vals)
        if by_hand:
            self._check_signed_files()
        elif {'res_model', 'res_id'} & set(vals) and self._signed_pdfs():
            raise UserError(self.env._('A signature request changes as it is signed, not by hand.'))
        result = super().write(vals)
        if by_hand:
            self._check_signed_files()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_except_signed(self):
        if not self.env.su:
            self._check_signed_files()
        elif self._signed_pdfs():
            # the signed PDF stays with its request
            raise UserError(self.env._('A signature request changes as it is signed, not by hand.'))

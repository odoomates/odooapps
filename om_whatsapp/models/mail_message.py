from odoo import api, fields, models


class MailMessage(models.Model):
    _inherit = 'mail.message'

    om_whatsapp_button = fields.Char(
        'WhatsApp Button Tapped', readonly=True, copy=False, index='btree_not_null',
        help="The key of the button the customer tapped (its label without a key): for automation rules.")

    @api.model
    def _om_social_guarded_fields(self):
        return super()._om_social_guarded_fields() | {'om_whatsapp_button'}


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | {'om_whatsapp_button'}

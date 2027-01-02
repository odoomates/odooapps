from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.om_whatsapp.tools import MetaApiError


class OmWhatsappBroadcastTest(models.TransientModel):
    """ The broadcast sent to one number, with the values of one contact. """
    _name = 'om.whatsapp.broadcast.test'
    _description = 'Test a WhatsApp Broadcast'

    broadcast_id = fields.Many2one('om.whatsapp.broadcast', required=True, ondelete='cascade', readonly=True)
    partner_id = fields.Many2one(
        'res.partner', 'Values of', required=True, compute='_compute_partner_id', store=True, readonly=False,
        precompute=True)
    number = fields.Char('Send to', required=True, default=lambda self: self.env.user.partner_id.phone)

    @api.depends('broadcast_id')
    def _compute_partner_id(self):
        for wizard in self:
            wizard.partner_id = wizard.broadcast_id.preview_partner_id

    def action_send(self):
        self.ensure_one()
        broadcast = self.broadcast_id
        broadcast._check_launch()
        account = broadcast.account_id
        number = self.env.user._phone_format(number=self.number, country=account.company_id.country_id)
        if not number:
            raise UserError(self.env._("%(number)s is not a valid number.", number=self.number))
        if account._om_broadcast_opted_out([number]):
            raise UserError(self.env._("%(number)s opted out: it is in the phone blacklist.", number=number))
        payload, _text = account._om_broadcast_payload(
            broadcast._get_template(self.partner_id), self.partner_id, number)
        try:
            account._meta_api().send_message(account.meta_phone_number_id, payload)
        except MetaApiError as error:
            raise UserError(self.env._("Meta says: %(error)s", error=account._meta_explain(error))) from error
        broadcast.message_post(body=self.env._("Test sent to %(number)s.", number=number))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._("Test sent to %(number)s.", number=number),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

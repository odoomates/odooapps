from odoo import models


class OmSocialComposer(models.TransientModel):
    _inherit = 'om.social.composer'

    def action_send(self):
        """ A user who writes to one customer answers them: the bot stops. """
        if self.res_count == 1 and self.account_id.sudo()._om_bot_bots():
            self = self.with_context(om_bot_person_sends=True)
        return super().action_send()

    def _post_messages(self, records):
        return self._om_bot_stop(super()._post_messages(records))

    def _om_bot_stop(self, messages):
        """ The messages are made, and not sent yet. """
        if self.env.context.get('om_bot_person_sends'):
            addresses = messages._om_social_notifications().filtered(
                lambda n: n.notification_status == 'ready').mapped('om_social_address')
            channels = self.env['discuss.channel'].sudo().search([
                ('channel_type', '=', 'om_social'), ('om_social_account_id', '=', self.account_id.id),
                '|', ('om_social_address', 'in', addresses), ('om_social_identity_id.user_ref', 'in', addresses)])
            channels.with_env(self.env)._om_bot_person_writes()
        return messages


class OmWhatsappComposer(models.TransientModel):
    _inherit = 'om.whatsapp.composer'

    def _post_messages(self, records):
        return self._om_bot_stop(super()._post_messages(records))

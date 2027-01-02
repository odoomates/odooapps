from odoo import api, models


class OmWhatsappBotChat(models.Model):
    _inherit = 'om.whatsapp.bot.chat'

    @api.model
    def _take(self, channel):
        """ A chat the assistant handed to a person, before the bot replaced
        it on this account, is with that person still. """
        known = channel._om_bot_chat()
        chat = super()._take(channel)
        if not known and chat.state == 'bot':
            assistant = channel._om_ai_conversation()
            if assistant.state == 'human':
                chat._hold(assistant.handover_user_id, assistant.write_date)
        return chat

from odoo import models

from odoo.addons.mail.tools.discuss import Store


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _om_bot_chat(self):
        self.ensure_one()
        return self.env['om.whatsapp.bot.chat'].sudo().search([('channel_id', '=', self.id)], limit=1)

    def _om_bot_state(self):
        """ bot, person, or False when no bot answers on this number. """
        self.ensure_one()
        if not self.sudo().om_social_account_id._om_bot_bots():
            return False
        chat = self._om_bot_chat()
        return 'person' if chat and chat._is_silent() else 'bot'

    def _store_channel_fields(self, res):
        result = super()._store_channel_fields(res)
        self._store_om_bot_fields(res)
        return result

    def _store_om_bot_fields(self, res: Store.FieldList):
        res.attr('om_bot_state', lambda channel: channel._om_bot_state(),
                 predicate=lambda channel: channel.channel_type == 'om_social')

    def om_bot_action_take_over(self):
        return self._om_bot_switch('_person_answers', self.env.user)

    def om_bot_action_give_back(self):
        return self._om_bot_switch('_give_back')

    def _om_bot_switch(self, method, *args):
        self.ensure_one()
        self.om_social_account_id._om_social_check_user()
        getattr(self.env['om.whatsapp.bot.chat'].sudo()._take(self.sudo()), method)(*args)
        return self._om_bot_state()

    def _om_bot_person_writes(self):
        """ The current user is about to write to the customer: the bot stops
        first. Saved to the database before the message goes: when the bot
        was answering at the same moment, this is where the request runs
        again, with nothing sent yet. """
        for channel in self.sudo():
            if channel.om_social_account_id._om_bot_bots():
                self.env['om.whatsapp.bot.chat'].sudo()._take(channel)._person_answers(self.env.user)
        self.env.flush_all()

    def message_post(self, *, message_type='notification', **kwargs):
        if self.channel_type == 'om_social' and message_type == 'comment' and not self.env.user.share:
            self._om_bot_person_writes()
        return super().message_post(message_type=message_type, **kwargs)

    def _notify_get_recipients(self, message, **kwargs):
        """ What the bot says rings nobody's phone. """
        if self.env.context.get('om_bot_sending'):
            return []
        return super()._notify_get_recipients(message, **kwargs)

    def _om_social_merge_into(self, channel):
        """ Two chats of one customer become one: a person who had one of
        them has it still. """
        chat = self._om_bot_chat()
        held = chat and chat._is_silent()
        result = super()._om_social_merge_into(channel)
        if held:
            self.env['om.whatsapp.bot.job'].sudo()._enqueue(
                f'merge:{self.id}:{channel.id}', {'kind': 'person', 'channel_id': channel.id})
        return result

from odoo import models

from odoo.addons.om_whatsapp_bot.models.om_whatsapp_bot_engine import KEY
from odoo.addons.om_whatsapp_bot.models.om_whatsapp_bot_step import (
    MAX_BUTTON_TITLE,
    MAX_BUTTONS,
    MAX_LINE_DESCRIPTION,
    MAX_LINE_TITLE,
    MAX_LINES,
    MAX_MENU_TEXT,
)


def clip(text, size):
    """ ``text`` within a limit of WhatsApp, which refuses a longer one. """
    text = text or ''
    return text if len(text) <= size else text[:size - 1].rstrip() + '…'


class OmSocialAccount(models.Model):
    _inherit = 'om.social.account'

    def _om_bot_has_buttons(self):
        return self.provider == 'meta' or super()._om_bot_has_buttons()

    # ------------------------------------------------------------
    # RECEIVING
    # ------------------------------------------------------------

    def _meta_process_webhook(self, field, value):
        return self._om_bot_receive_safely(
            lambda account: super()._meta_process_webhook(field, value))

    def _meta_receive_message(self, message, profile_name=None, contact=None):
        """ What the bot needs of the message of Meta: the choice tapped, and
        when it was written. Groups, and what WhatsApp itself tells, are not
        for the bot. """
        kind = message.get('type')
        incoming = {'skip': bool(message.get('group_id')) or kind == 'system'}
        if str(message.get('timestamp') or '').isdecimal():
            incoming['sent'] = int(message['timestamp'])
        if kind == 'interactive':
            interactive = message.get('interactive') or {}
            key = (interactive.get('button_reply') or interactive.get('list_reply') or {}).get('id') or ''
            if key.startswith(KEY):
                incoming['tap'] = key
            else:
                incoming['aside'] = True
        elif kind == 'button':
            # a quick reply of a template: what it means is for who sent the template
            incoming['aside'] = True
        return super(OmSocialAccount, self.with_context(om_bot_incoming=incoming))._meta_receive_message(
            message, profile_name, contact=contact)

    # ------------------------------------------------------------
    # SENDING
    # ------------------------------------------------------------

    def _meta_send_notification(self, api, notification):
        said = self.env['om.whatsapp.bot.message'].sudo().search(
            [('message_id', '=', notification.mail_message_id.id), ('offered', '!=', False)], limit=1)
        if not said or not said.offered:
            return super()._meta_send_notification(api, notification)
        self._meta_check_window(notification.om_social_address)
        return api.send_message(self.meta_phone_number_id, {
            **self._meta_recipient(notification.om_social_address),
            'recipient_type': 'individual',
            'type': 'interactive',
            'interactive': self._om_bot_interactive(said),
        })

    def _om_bot_interactive(self, said):
        """ Up to three choices as buttons, more or with a description as a
        list. """
        offered = said.offered
        body = {'text': clip(said.text, MAX_MENU_TEXT)}
        titles = {clip(item['title'], MAX_BUTTON_TITLE) for item in offered}
        if said.as_list or len(offered) > MAX_BUTTONS or len(titles) < len(offered) \
                or any(item.get('description') for item in offered):
            rows = []
            for item in offered[:MAX_LINES]:
                row = {'id': item['key'], 'title': clip(item['title'], MAX_LINE_TITLE)}
                if item.get('description'):
                    row['description'] = clip(item['description'], MAX_LINE_DESCRIPTION)
                rows.append(row)
            button = clip(said.list_button or self.env._("Choose"), MAX_BUTTON_TITLE)
            return {'type': 'list', 'body': body, 'action': {'button': button, 'sections': [{'rows': rows}]}}
        return {'type': 'button', 'body': body, 'action': {'buttons': [
            {'type': 'reply', 'reply': {'id': item['key'], 'title': clip(item['title'], MAX_BUTTON_TITLE)}}
            for item in offered]}}

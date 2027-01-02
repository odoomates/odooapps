import logging
import time
from datetime import UTC, datetime

from psycopg2.errors import UniqueViolation

from odoo import fields, models
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from ..tools import split_words

_logger = logging.getLogger(__name__)

RECEIVE_TRIES = 5


class OmSocialAccount(models.Model):
    _inherit = 'om.social.account'

    om_bot_ids = fields.Many2many('om.whatsapp.bot', string='Bots', copy=False)

    def _om_bot_bots(self):
        """ The bots that answer on this account, in their order. """
        self.ensure_one()
        if self.channel != 'whatsapp' or not self.can_send_unattended:
            return self.env['om.whatsapp.bot'].sudo()
        return self.env['om.whatsapp.bot'].sudo().search([
            ('enabled', '=', True), ('account_ids', 'in', self.ids), ('company_id', '=', self.company_id.id)])

    def _om_bot_has_buttons(self):
        """ Whether the provider shows the choices of the bot as buttons and
        lists; the others get them numbered in the text. """
        return False

    def _om_bot_optout_words(self):
        """ The opt-out words of the account, besides the usual ones: the
        ones of the broadcasts, when they are installed. """
        if 'om_broadcast_optout_words' not in self._fields:
            return []
        return split_words(self.om_broadcast_optout_words)

    # ------------------------------------------------------------
    # RECEIVING: every provider ends here
    # ------------------------------------------------------------

    def _om_bot_receive_safely(self, receive):
        """ Run ``receive(account)``, which records what a provider posts. When
        the bot or a user changes the same chat at that moment, the database
        refuses it, and the webhook would lose the message: run it again, in
        a transaction that sees their change. """
        self.ensure_one()
        if not self._om_bot_bots():
            return receive(self)
        refused = (UniqueViolation, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY)
        try:
            with self.env.cr.savepoint():
                return receive(self)
        except refused as error:
            _logger.info("WhatsApp bot: %s recorded again: %s", self.name, error)
        for attempt in range(1, RECEIVE_TRIES + 1):
            time.sleep(0.05 * attempt)
            try:
                with self.env.registry.cursor() as cr:
                    # never wait for ever for what this request itself changed before
                    cr.execute("SET LOCAL lock_timeout = '5s'")
                    return receive(self.with_env(self.env(cr=cr)))
            except refused:
                if attempt == RECEIVE_TRIES:
                    raise
        return None

    def _om_whatsapp_receive_item(self, item):
        """ The providers that read WhatsApp itself tell when the message was
        written: the ones of hours ago are for a person. """
        sent = item.get('t')
        if item.get('kind') == 'message' and isinstance(sent, (int, float)) and sent > 0:
            self = self.with_context(om_bot_incoming={'sent': sent})
        return self._om_bot_receive_safely(
            lambda account: super()._om_whatsapp_receive_item(item))

    def _om_social_receive(self, address, body='', *args, from_me=False, **kwargs):
        if not self._om_bot_bots():
            return super()._om_social_receive(address, body, *args, from_me=from_me, **kwargs)
        message_id = kwargs.get('message_id')
        known = message_id and self.env['mail.message'].sudo().search_count(
            [('om_social_account_id', '=', self.id), ('om_social_message_id', '=', message_id)], limit=1)
        message = super()._om_social_receive(address, body, *args, from_me=from_me, **kwargs)
        if message and not known and message.model == 'discuss.channel':
            self.env.flush_all()
            try:
                with self.env.cr.savepoint():
                    self._om_bot_keep(message, body, from_me, kwargs.get('quoted_id'))
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                raise
            except Exception as error:
                _logger.warning("WhatsApp bot: message %s not kept for the bot: %s", message.id, error)
        return message

    def _om_bot_keep(self, message, body, from_me, quoted_id):
        """ Hand a message to the bot, for later. """
        incoming = self.env.context.get('om_bot_incoming') or {}
        if incoming.get('skip'):
            return
        Job = self.env['om.whatsapp.bot.job'].sudo()
        key = f'{self.id}:{message.om_social_message_id or message.id}'
        if from_me:
            # written on the phone, unless it is a message Odoo sent that comes back
            if message.create_date >= self.env.cr.now().replace(microsecond=0) and not self.env[
                    'om.whatsapp.bot.message'].sudo().search_count([('message_id', '=', message.id)], limit=1):
                Job._enqueue(key, {'kind': 'person', 'channel_id': message.res_id, 'message_id': message.id})
            return
        Job._enqueue(key, {
            'channel_id': message.res_id, 'message_id': message.id, 'text': body or '', 'tap': incoming.get('tap'),
            'aside': bool(incoming.get('aside')) or self._om_bot_is_aside(quoted_id),
            **({'sent_date': datetime.fromtimestamp(incoming['sent'], UTC).replace(tzinfo=None)}
               if incoming.get('sent') else {}),
        })

    def _om_bot_is_aside(self, quoted_id):
        """ Whether the customer answers a message of a person or about a
        document, not one of the bot. """
        if not quoted_id:
            return False
        quoted = self.env['mail.message'].sudo().search(
            [('om_social_account_id', '=', self.id), ('om_social_message_id', '=', quoted_id)])
        if not quoted._om_social_notifications():
            return False
        return not self.env['om.whatsapp.bot.message'].sudo().search_count([('message_id', 'in', quoted.ids)], limit=1)

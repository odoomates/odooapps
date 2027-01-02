import logging
import time
from datetime import timedelta

from odoo import api, fields, models
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

TRIES = 6
# a message older than this is for a person: WhatsApp was not connected, or Odoo did not run
TOO_OLD = timedelta(hours=1)
KEPT_DAYS = 30
CRON = 'om_whatsapp_bot.ir_cron_bot'


class OmWhatsappBotMessage(models.Model):
    """ A message of the bot: the choices it offers, and whether it went. It
    goes once: marked ``sending`` and saved before WhatsApp is called, it is
    never sent again, whatever happens then. """
    _name = 'om.whatsapp.bot.message'
    _description = 'WhatsApp Bot Message'
    _order = 'id'

    conversation_id = fields.Many2one('om.whatsapp.bot.conversation', required=True, ondelete='cascade', index=True)
    step_id = fields.Many2one('om.whatsapp.bot.step', ondelete='set null', index='btree_not_null')
    message_id = fields.Many2one('mail.message', ondelete='cascade', index=True)
    text = fields.Text(help="Without the choices.")
    offered = fields.Json()
    as_list = fields.Boolean()
    list_button = fields.Char()
    state = fields.Selection([
        ('queued', 'Queued'), ('sending', 'Sending'), ('sent', 'Sent'), ('canceled', 'Cancelled'),
    ], default='queued', required=True, index=True)
    company_id = fields.Many2one(related='conversation_id.company_id')
    account_id = fields.Many2one(related='conversation_id.account_id')

    def _notification(self):
        return self.message_id._om_social_notifications()[:1]

    def _deliver(self, job):
        """ Hand the message to WhatsApp, unless a person took the chat. """
        self.ensure_one()
        if not job._step(self._claim):
            return
        called = []
        try:
            job._step(lambda: self._send(called), retry=lambda: not called)
        except Exception as error:
            job._rollback()
            if not called:
                raise
            # it may have gone out: kept as sent, never sent again
            _logger.warning("WhatsApp bot: the answer of WhatsApp for %s is lost: %s", self, error)
            job._step(self._settle)

    def _claim(self):
        self.env.cr.execute(SQL(
            "SELECT id FROM om_whatsapp_bot_message WHERE id = %s AND state = 'queued' FOR UPDATE SKIP LOCKED",
            self.id))
        if not self.env.cr.fetchone():
            return False
        self.state = 'sending'
        return True

    def _send(self, called):
        conversation = self.conversation_id
        conversation.chat_id._take(conversation.channel_id)
        notification = self._notification()
        if self.state != 'sending' or notification.notification_status != 'process':
            return
        notification.notification_status = 'ready'
        self.state = 'sent'
        self.env.flush_all()
        called.append(True)
        conversation.account_id._om_social_send(notification)

    def _settle(self):
        self.state = 'sent'
        self._notification().filtered(lambda n: n.notification_status == 'process')._om_social_set_status('sent')


class OmWhatsappBotJob(models.Model):
    """ A message for the bot. The webhook of the provider only keeps it, and
    answers at once; a scheduled action does the rest. """
    _name = 'om.whatsapp.bot.job'
    _description = 'WhatsApp Bot Job'
    _order = 'id'

    key = fields.Char(required=True, help="The message, by its id in WhatsApp: received twice, it is answered once.")
    kind = fields.Selection([('customer', 'Customer'), ('person', 'Person')], required=True, default='customer')
    channel_id = fields.Many2one('discuss.channel', string='Chat', required=True, ondelete='cascade', index=True)
    account_id = fields.Many2one(related='channel_id.om_social_account_id', string='WhatsApp Account')
    message_id = fields.Many2one('mail.message', ondelete='set null', index='btree_not_null')
    text = fields.Text()
    tap = fields.Char('Choice Tapped')
    aside = fields.Boolean(help="The answer to a message that is not of the bot: only its words start it.")
    sent_date = fields.Datetime()
    state = fields.Selection(
        [('pending', 'Pending'), ('done', 'Done'), ('failed', 'Failed')], default='pending', required=True, index=True)
    silence = fields.Selection([
        ('no_bot', 'No bot on this account'),
        ('old', 'Too old'),
        ('optout', 'Opted out'),
        ('person', 'A person has the chat'),
        ('limit', 'Too many messages'),
        ('aside', 'About another message'),
        ('early', 'Written before the last answer'),
        ('no_start', 'Nothing starts the bot'),
    ], string='Not Answered')
    error = fields.Text()

    _key_unique = models.Constraint('UNIQUE (key)', 'A message is answered once.')

    @api.model
    def _enqueue(self, key, values):
        """ Keep a message for the bot, once: WhatsApp repeats what it
        posts, sometimes to two workers at the same time. """
        if self.search_count([('key', '=', key)], limit=1):
            return
        self.env.flush_all()
        values = {'kind': 'customer', 'state': 'pending', 'sent_date': fields.Datetime.now(), **values}
        columns = ['channel_id', 'kind', 'message_id', 'text', 'tap', 'aside', 'sent_date', 'state']
        # plain SQL: the one that comes second to the key is no error for the log
        self.env.cr.execute(SQL(
            "INSERT INTO om_whatsapp_bot_job (key, create_uid, create_date, %s)"
            " VALUES (%s, %s, NOW() AT TIME ZONE 'UTC', %s)"
            " ON CONFLICT (key) DO NOTHING",
            SQL(', ').join(map(SQL.identifier, columns)), key, self.env.uid,
            SQL(', ').join(SQL('%s', values.get(name) or None if name != 'aside' else bool(values.get(name)))
                           for name in columns)), log_exceptions=False)
        self.env.ref(CRON).sudo()._trigger()

    def _is_old(self):
        self.ensure_one()
        return bool(self.sent_date and self.sent_date < fields.Datetime.now() - TOO_OLD)

    # ------------------------------------------------------------
    # RUNNING
    # ------------------------------------------------------------

    def _commit(self, processed=0):
        return self.env['ir.cron']._commit_progress(processed)

    def _rollback(self):
        self.env.cr.rollback()
        self.env.transaction.clear()

    def _step(self, step, processed=0, retry=lambda: True):
        """ Run ``step`` and save it, in a transaction of its own; again when
        another one changed the same rows, as long as ``retry`` says so. """
        for attempt in range(1, TRIES + 1):
            try:
                self.env.invalidate_all()
                result = step()
                self.env.flush_all()
                self._commit(processed)
                return result
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                self._rollback()
                if attempt == TRIES or not retry():
                    raise
                time.sleep(0.05 * attempt)
        return None

    @api.model
    def _cron_run(self):
        self._step(self._settle_interrupted)
        self._deliver_queued([('create_date', '>=', fields.Datetime.now() - TOO_OLD)])
        Cron = self.env['ir.cron']
        Cron._commit_progress(remaining=self.search_count([('state', '=', 'pending')]))
        last, busy = 0, []
        while job := self.search(
                [('state', '=', 'pending'), ('id', '>', last), ('channel_id', 'not in', busy)], limit=1):
            last, channel_id = job.id, job.channel_id.id
            if not job._run():
                busy.append(channel_id)
            if not Cron._commit_progress(1):
                self.env.ref(CRON)._trigger()
                return
        if busy:
            self.env.ref(CRON)._trigger(fields.Datetime.now() + timedelta(minutes=1))
        self._step(self._leave_forgotten)

    def _run(self):
        """ :return: False when the chat is busy: the next run takes it """
        self.ensure_one()
        channel = self.channel_id
        try:
            self._step(self._answer)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            _logger.info("WhatsApp bot: message %s waits, its chat is busy", self.key)
            return False
        except Exception as error:
            _logger.exception("WhatsApp bot: message %s", self.key)
            self._rollback()
            message = repr(error)
            self._step(lambda: self._failed(message))
        self._deliver_queued([('conversation_id.channel_id', '=', channel.id)])
        return True

    def _answer(self):
        # another worker has it, or had it
        self.env.cr.execute(SQL(
            "SELECT id FROM om_whatsapp_bot_job WHERE id = %s AND state = 'pending' FOR UPDATE SKIP LOCKED", self.id))
        if not self.env.cr.fetchone():
            return
        chat = self.env['om.whatsapp.bot.chat']._take(self.channel_id)
        silence = False
        if self.kind == 'person':
            chat._person_answers()
        else:
            silence = chat._handle(self)
        self.write({'state': 'done', 'silence': silence})

    def _failed(self, error):
        """ The bot cannot answer: a person does. """
        self.write({'state': 'failed', 'error': error})
        chat = self.env['om.whatsapp.bot.chat']._take(self.channel_id)
        bots = chat._bots()
        if self.kind == 'person':
            chat._hold()
        elif bots and not chat._is_silent():
            conversation = chat.conversation_id
            if conversation.state != 'running':
                conversation = conversation._begin(chat, bots[0], self)
            conversation._in_lang()._bot_hand_over(self.env._("the bot met an error, see the log of the server"))

    def _deliver_queued(self, domain):
        Message = self.env['om.whatsapp.bot.message']
        for message in Message.search([('state', '=', 'queued'), *domain]):
            try:
                message._deliver(self)
            except Exception:
                _logger.exception("WhatsApp bot: %s not sent", message)
                self._rollback()

    def _settle_interrupted(self):
        """ Odoo was stopped while it sent: whether the message went is not
        known, so it is not sent again and a user sees it. What waited for
        too long never goes. """
        limit = fields.Datetime.now() - timedelta(minutes=10)
        Message = self.env['om.whatsapp.bot.message']
        for message in Message.search([('state', '=', 'sending'), ('write_date', '<', limit)]):
            message._notification().filtered(lambda n: n.notification_status == 'process')._om_social_set_status(
                'failed', self.env._("Odoo was stopped while sending: the message may have reached the customer."))
            message.state = 'sent'
        for message in Message.search([
                ('state', '=', 'queued'), ('create_date', '<', fields.Datetime.now() - TOO_OLD)]):
            message._notification()._om_social_set_status('cancel')
            message.state = 'canceled'

    def _leave_forgotten(self):
        conversations = self.env['om.whatsapp.bot.conversation'].search([
            ('state', '=', 'running'), ('last_date', '<', fields.Datetime.now() - timedelta(hours=1))])
        conversations.filtered(lambda c: c._is_forgotten()).write({'state': 'left', 'offered': False})

    @api.autovacuum
    def _gc_jobs(self):
        self.search([('state', '!=', 'pending'),
                     ('create_date', '<', fields.Datetime.now() - timedelta(days=KEPT_DAYS))], limit=10000).unlink()

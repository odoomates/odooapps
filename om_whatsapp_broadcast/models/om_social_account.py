import logging
import re
import time
import unicodedata
from datetime import timedelta

import requests
import urllib3

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import SQL

from odoo.addons.om_whatsapp.tools import MetaApiError

_logger = logging.getLogger(__name__)

TRIES = 6
DAY = timedelta(hours=24)
# the messaging limit of a number Meta says nothing of: the one of a new business
DEFAULT_LIMIT = 250
# Meta takes nothing more from the account for a while: the minutes before each
# new try, then a person has a look
HOLD_DELAYS = (5, 15, 60)
LIMIT_CODES = {4, 80007, 130429}
SERVICE_CODES = {1, 2, 131016, 131057, 133004}
# the whole account: quality, policy, payment, token, permissions, registration
ACCOUNT_CODES = {0, 3, 10, 190, 200, 368, 131005, 131031, 131042, 131045, 131048, 133010}
# the template, for every contact
TEMPLATE_CODES = {132000, 132001, 132007, 132012, 132015, 132016}
# the customer stopped the marketing messages of the business in WhatsApp
OPTOUT_CODES = {131050}
# too many messages to this customer: the others go on
PAIR_LIMIT_CODE = 131056

OPTOUT_WORDS = """\
stop
unsubscribe
opt out
stop promotions
arrêt
arrêter
désabonner
baja
parar
sair
abmelden
stopp
afmelden
disiscrivimi
إيقاف
إلغاء الاشتراك
"""


def normalise(text):
    """ Lower case, without accents nor punctuation around, single spaces. """
    text = unicodedata.normalize('NFKD', (text or '').casefold())
    text = ''.join(char for char in text if not unicodedata.combining(char))
    return re.sub(r'\s+', ' ', text).strip(' .!?,;:¡¿،؟。！"\'*_~')


def never_left(error):
    """ Whether the call that failed never reached Meta: no connection could
    be made. Any other silence (a timeout, a connection lost) may hide a
    message sent. """
    while error:
        if isinstance(error, requests.ConnectTimeout):
            return True
        reason = getattr(error.args[0], 'reason', None) if isinstance(error, requests.ConnectionError) and error.args \
            else None
        if isinstance(reason, urllib3.exceptions.NewConnectionError):
            return True
        error = error.__cause__ or error.__context__
    return False


class OmSocialAccount(models.Model):
    _inherit = 'om.social.account'

    om_broadcast_daily_limit = fields.Integer(
        'Own Daily Limit', copy=False,
        help="At most this many customers in 24 hours get a template from this number, when it is less than the "
             "messaging limit of Meta. 0: the limit of Meta only.")
    om_broadcast_optout_words = fields.Text(
        'Opt-out Words', default=lambda self: OPTOUT_WORDS,
        help="One a line. A message that is one of them, and nothing else, adds the number to the phone blacklist. Add "
             "the text of the opt-out button of your templates.")
    om_broadcast_optout_reply = fields.Text(
        'Opt-out Confirmation', translate=True,
        default=lambda self: self.env._("You will not get our news and offers on WhatsApp any more."),
        help="Sent once to the customer who opts out. Empty: nothing is sent.")
    om_broadcast_held = fields.Boolean('Broadcasts Stopped', readonly=True, copy=False)
    om_broadcast_hold_reason = fields.Text('Why Broadcasts Stopped', readonly=True, copy=False)
    om_broadcast_hold_until = fields.Datetime('Broadcasts Stopped Until', readonly=True, copy=False)
    om_broadcast_hold_count = fields.Integer(readonly=True, copy=False)

    def _om_broadcast_provider_problem(self):
        """ Why broadcasts cannot go from this account, for its kind. """
        self.ensure_one()
        if self.channel == 'whatsapp' and self.provider == 'meta':
            return False
        return self.env._(
            "Broadcasts go from the official WhatsApp Cloud API of Meta only. %(account)s is connected another way "
            "(WhatsApp Web, a linked phone or Click to Chat): WhatsApp blocks the numbers that send many messages "
            "like that.", account=self.name)

    @api.model
    def _om_broadcast_opted_out(self, numbers):
        """ The ones of ``numbers`` in the phone blacklist. """
        return set(self.env['phone.blacklist'].sudo().search([('number', 'in', numbers)]).mapped('number')) \
            if numbers else set()

    # ------------------------------------------------------------
    # STOPPED: the limits and the refusals of Meta
    # ------------------------------------------------------------

    def _om_broadcast_hold(self, reason, until=False):
        """ Stop the broadcasts of the account, until a date or, without one,
        until a WhatsApp manager resumes them. """
        self.ensure_one()
        self.sudo().write({'om_broadcast_held': True, 'om_broadcast_hold_reason': reason,
                           'om_broadcast_hold_until': until})
        if until:
            self.env['om.whatsapp.broadcast']._trigger_cron(until)
        else:
            _logger.info("WhatsApp broadcasts of %s stopped: %s", self.name, reason)
            for broadcast in self.env['om.whatsapp.broadcast'].sudo().search(
                    [('account_id', '=', self.id), ('state', '=', 'running')]):
                broadcast.message_post(body=self.env._("Stopped: %(reason)s", reason=reason))

    def _om_broadcast_hold_message(self):
        self.ensure_one()
        if not self.om_broadcast_held:
            return False
        if self.om_broadcast_hold_until:
            return self.env._(
                "Waiting until %(date)s: %(reason)s", reason=self.om_broadcast_hold_reason,
                date=fields.Datetime.context_timestamp(self, self.om_broadcast_hold_until).strftime('%Y-%m-%d %H:%M'))
        return self.env._("Stopped until a WhatsApp administrator resumes the account: %(reason)s",
                          reason=self.om_broadcast_hold_reason)

    def _om_broadcast_release(self):
        self.sudo().write({'om_broadcast_held': False, 'om_broadcast_hold_reason': False,
                           'om_broadcast_hold_until': False})

    def action_om_broadcast_resume(self):
        self.ensure_one()
        self._meta_check_manager()
        self._om_broadcast_release()
        self.sudo().om_broadcast_hold_count = 0
        self.env['om.whatsapp.broadcast']._trigger_cron()
        return True

    def _om_broadcast_hold_a_while(self, reason):
        """ A limit, or Meta down: again a little later, a few times. """
        count = self.om_broadcast_hold_count
        if count >= len(HOLD_DELAYS):
            self._om_broadcast_hold(reason)
            return
        self.sudo().om_broadcast_hold_count = count + 1
        self._om_broadcast_hold(reason, fields.Datetime.now() + timedelta(minutes=HOLD_DELAYS[count]))

    # ------------------------------------------------------------
    # THE MESSAGING LIMIT: customers written to in 24 hours
    # ------------------------------------------------------------

    def _om_broadcast_limit(self):
        """ How many customers may get a template in 24 hours; None for no
        limit. """
        self.ensure_one()
        tier = (self.meta_messaging_limit or '').upper()
        match = re.search(r'(\d+)(K|M)?$', tier)
        if 'UNLIMITED' in tier:
            limit = None
        elif match:
            limit = int(match.group(1)) * {'K': 1000, 'M': 1000000}.get(match.group(2), 1)
        else:
            limit = DEFAULT_LIMIT
        own = self.om_broadcast_daily_limit
        return min(own, limit or own) if own > 0 else limit

    def _om_broadcast_used(self):
        """ (customers who got a template in the last 24 hours, since when):
        broadcasts and documents, from every number of the business account,
        which shares the limit. """
        self.ensure_one()
        accounts = self.sudo().with_context(active_test=False).search([('meta_waba_id', '=', self.meta_waba_id)]) \
            if self.meta_waba_id else self
        since = fields.Datetime.now() - DAY
        self.env.flush_all()
        [(count, first)] = self.env.execute_query(SQL("""
            SELECT COUNT(DISTINCT number), MIN(date) FROM (
                SELECT number, send_date AS date
                  FROM om_whatsapp_broadcast_recipient
                 WHERE account_id IN %(accounts)s AND send_date >= %(since)s
                   AND (state IN ('sending', 'sent', 'delivered', 'read') OR message_id IS NOT NULL OR uncertain)
             UNION ALL
                SELECT notification.om_social_address, message.date
                  FROM mail_message message
                  JOIN mail_notification notification ON notification.mail_message_id = message.id
                 WHERE message.om_social_account_id IN %(accounts)s AND message.date >= %(since)s
                   AND message.om_whatsapp_template_id IS NOT NULL
                   AND notification.notification_type = 'om_social'
                   AND notification.notification_status IN ('pending', 'sent')
            ) written""", accounts=tuple(accounts.ids), since=since))
        return count, first

    def _om_broadcast_within_limit(self, pace):
        """ Whether one more customer may be written to now. The count is
        made again more and more often as the limit comes near; ``pace`` keeps
        how many may go before that. """
        self.ensure_one()
        if pace.get(self.id, 0) > 0:
            pace[self.id] -= 1
            return True
        limit = self._om_broadcast_limit()
        if limit is None:
            pace[self.id] = 1000
            return True
        used, first = self._om_broadcast_used()
        if used < limit:
            pace[self.id] = (limit - used) // 10
            return True
        now = fields.Datetime.now()
        # looked at again every hour: Meta may raise the limit meanwhile
        self._om_broadcast_hold(
            self.env._("%(used)s customers got a template in the last 24 hours, the limit of this number is %(limit)s.",
                       used=used, limit=limit),
            min(first + DAY if first else now + DAY, now + timedelta(hours=1)) + timedelta(minutes=1))
        return False

    def _om_broadcast_refresh_limit(self):
        """ Ask Meta the limit and the quality of the number, before a
        broadcast; without an answer, the ones known stay. """
        self.ensure_one()
        try:
            number = self._meta_api().get_phone_number(self.meta_phone_number_id)
        except (MetaApiError, UserError) as error:
            _logger.info("Messaging limit of %s not read: %s", self.name, error)
            return
        self.sudo().write({field: number[key] for field, key in (
            ('meta_messaging_limit', 'messaging_limit_tier'), ('meta_quality_rating', 'quality_rating'),
        ) if number.get(key)})

    # ------------------------------------------------------------
    # SENDING: claim and save, call Meta, save the answer
    # ------------------------------------------------------------

    def _om_broadcast_commit(self, processed=0, remaining=1):
        """ Save what was done; the seconds left to the scheduled action. """
        return self.env['ir.cron']._commit_progress(processed, remaining=remaining)

    def _om_broadcast_rollback(self):
        self.env.cr.rollback()
        self.env.clear()

    def _om_broadcast_step(self, step, processed=0, remaining=1):
        """ Run ``step`` and save it, in a transaction of its own; again when
        another one changed the same rows (a status of Meta, a user, a second
        worker).

        :return: (what ``step`` returns, the seconds left)
        """
        for attempt in range(1, TRIES + 1):
            try:
                self.env.invalidate_all()
                result = step()
                return result, self._om_broadcast_commit(processed, remaining)
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                self._om_broadcast_rollback()
                if attempt == TRIES:
                    raise
                time.sleep(0.05 * attempt)
        return None, 0

    def _om_broadcast_send_next(self, pace):
        """ Send the next message of the broadcasts of this account. The
        recipient is marked ``sending`` and saved before Meta is called: a
        crash, a second worker or a pause in between never sends it again.

        :return: (whether there may be more to send, the seconds left)
        """
        self.ensure_one()
        claim, time_left = self._om_broadcast_step(lambda: self._om_broadcast_claim(pace))
        if not claim:
            return False, time_left
        recipient, api, payload = claim
        if not recipient:
            return True, time_left
        attempt, message_id, error = recipient.attempt, False, None
        phone_number_id = self.meta_phone_number_id
        try:
            message_id = api.send_message(phone_number_id, payload)
        except MetaApiError as exception:
            error = exception
        except Exception as exception:
            # an answer nobody expected: the message may have gone out
            _logger.exception("WhatsApp broadcast message of %s", recipient)
            error = MetaApiError(str(exception))
        _result, time_left = self._om_broadcast_step(
            lambda: self._om_broadcast_sent(recipient, attempt, message_id, error), processed=1)
        return True, time_left

    def _om_broadcast_claim(self, pace):
        """ Take the next queued recipient, for this worker alone.

        :return: (recipient, the api of Meta, the payload), the recipient
            empty when this one is settled without a message; or None when
            nothing can go now
        """
        # the first query of the transaction: what it reads next is up to date, and the workers of an account take
        # their recipients one after the other
        if not self.try_lock_for_update(allow_referencing=True):
            self.env['om.whatsapp.broadcast']._trigger_cron(fields.Datetime.now() + timedelta(minutes=1))
            return None
        if self.om_broadcast_held:
            if not self.om_broadcast_hold_until or self.om_broadcast_hold_until > fields.Datetime.now():
                return None
            self._om_broadcast_release()
        Recipient = self.env['om.whatsapp.broadcast.recipient']
        recipient = Recipient.search(
            [('account_id', '=', self.id), ('state', '=', 'queued'), ('broadcast_id.state', '=', 'running')],
            order='id', limit=1)
        if not recipient:
            return None
        nobody = Recipient, None, None
        broadcast, partner = recipient.broadcast_id, recipient.partner_id
        if not partner:
            recipient._skip('deleted')
            return nobody
        if self._om_broadcast_opted_out([recipient.number]):
            recipient._skip('optout')
            return nobody
        if problem := broadcast.template_id._om_broadcast_problem(self):
            broadcast._pause(problem)
            return nobody
        problem = self._om_broadcast_provider_problem()
        if not problem and (self.meta_state == 'draft' or not self.meta_phone_number_id):
            problem = self.env._("%(account)s is not connected to Meta.", account=self.name)
        if problem:
            self._om_broadcast_hold(problem)
            return None
        try:
            api = self._meta_api()
        except UserError as error:
            self._om_broadcast_hold(str(error))
            return None
        if not self._om_broadcast_within_limit(pace):
            return None
        now = fields.Datetime.now()
        try:
            with self.env.cr.savepoint():
                payload, text = self._om_broadcast_payload(broadcast._get_template(partner), partner, recipient.number)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except Exception as error:  # noqa: BLE001 - a contact whose values cannot be read never stops the others
            _logger.warning("WhatsApp broadcast message of %s not made: %s", recipient, error)
            recipient.write({'state': 'failed', 'failure_reason': str(error), 'send_date': now})
            broadcast._check_failures()
            return nobody
        recipient.write({'state': 'sending', 'send_date': now, 'attempt': recipient.attempt + 1, 'body': text})
        payload['biz_opaque_callback_data'] = recipient._reference()
        return recipient, api, payload

    def _om_broadcast_payload(self, template, partner, number):
        """ The message of Meta for ``partner``, and the text they read. """
        components, text = template._om_broadcast_components(partner)
        return {
            **self._meta_recipient(number),
            'type': 'template',
            'template': {'name': template.meta_name, 'language': {'code': template.meta_language},
                         'components': components},
        }, text

    def _om_broadcast_sent(self, recipient, attempt, message_id, error):
        """ Save what Meta answered. The webhook may have told the status of
        the message already: it stays. """
        recipient = recipient.exists()
        if not recipient or recipient.attempt != attempt:
            return
        waiting = recipient.state == 'sending' or recipient.uncertain
        if not error:
            values = {}
            if message_id and not recipient.message_id:
                values['message_id'] = message_id
            if waiting:
                values.update(state='sent', uncertain=False, failure_reason=False)
            recipient.write(values)
            if self.om_broadcast_hold_count:
                self.om_broadcast_hold_count = 0
            return
        if not waiting:
            return
        reason = self._meta_explain(error)
        code = error.code
        # the limits and Meta down: ``temporary`` when om_whatsapp tells that Meta surely did not take the message
        refused = code in LIMIT_CODES or getattr(error, 'temporary', False)
        if code is None and never_left(error):
            recipient.write({'state': 'queued'})
            self._om_broadcast_hold_a_while(reason)
        elif code is None or (code in SERVICE_CODES and not refused):
            recipient.write({'state': 'failed', 'uncertain': True, 'failure_reason': self.env._(
                "%(reason)s The message may have reached the contact: it is not sent again.", reason=reason)})
            self._om_broadcast_hold_a_while(reason)
        elif code in ACCOUNT_CODES:
            recipient.write({'state': 'queued'})
            self._om_broadcast_hold(reason)
        elif code in SERVICE_CODES or (refused and code != PAIR_LIMIT_CODE):
            recipient.write({'state': 'queued'})
            self._om_broadcast_hold_a_while(reason)
        elif code in TEMPLATE_CODES:
            recipient.write({'state': 'queued'})
            if recipient.broadcast_id.state == 'running':
                recipient.broadcast_id._pause(reason)
        elif code in OPTOUT_CODES:
            recipient._skip('optout', reason)
        else:
            recipient.write({'state': 'failed', 'failure_reason': reason})
            recipient.broadcast_id._check_failures()

    # ------------------------------------------------------------
    # OTHER SENDS: a marketing template never goes to who opted out
    # ------------------------------------------------------------

    def _meta_send_notification(self, api, notification):
        template = notification.mail_message_id.sudo().om_whatsapp_template_id
        if template.meta_category == 'MARKETING' and self._om_broadcast_opted_out([notification.om_social_address]):
            raise UserError(self.env._("Number is opted out"))
        return super()._meta_send_notification(api, notification)

    # ------------------------------------------------------------
    # WHAT META TELLS
    # ------------------------------------------------------------

    def _meta_process_webhook(self, field, value):
        result = super()._meta_process_webhook(field, value)
        event = value.get('event')
        if field == 'phone_number_quality_update' and event == 'FLAGGED':
            self._om_broadcast_hold(self.env._(
                "Meta lowered the quality of this number to its worst: customers block or report its messages. More "
                "broadcasts now may get it blocked."))
        elif field == 'account_update' and (
                event in ('ACCOUNT_RESTRICTION', 'ACCOUNT_VIOLATION')
                or (event == 'DISABLED_UPDATE' and (value.get('ban_info') or {}).get('waba_ban_state') != 'REINSTATE')):
            self._om_broadcast_hold(self.env._(
                "Meta restricted the WhatsApp business account (%(event)s): see WhatsApp Manager.", event=event))
        return result

    def _meta_receive_status(self, status):
        super()._meta_receive_status(status)
        if not status.get('id') or not status.get('status'):
            return
        try:
            with self.env.cr.savepoint():
                self._om_broadcast_receive_status(status)
        except Exception:
            # the other messages of the same call of Meta are kept
            _logger.exception("WhatsApp status of a broadcast of %s not kept", self.name)

    def _om_broadcast_receive_status(self, status):
        recipient, current = self.env['om.whatsapp.broadcast.recipient'].sudo()._find_by_status(self, status)
        if not recipient:
            return
        errors = status.get('errors') or []
        codes = {error.get('code') for error in errors}
        reason = '; '.join(filter(None, (
            (error.get('error_data') or {}).get('details') or error.get('message') or error.get('title')
            for error in errors)))
        recipient._receive_status(status, reason, current=current, optout=bool(codes & OPTOUT_CODES))
        if status['status'] == 'failed' and current:
            if codes & ACCOUNT_CODES:
                if not self.om_broadcast_held or self.om_broadcast_hold_until:
                    self._om_broadcast_hold(reason)
            elif recipient.state == 'failed':
                recipient.broadcast_id._check_failures()

    # ------------------------------------------------------------
    # REPLIES
    # ------------------------------------------------------------

    def _om_broadcast_find_recipient(self, address, quoted_id=False):
        """ The broadcast message a message of ``address`` answers: the one it
        quotes, else the last one within the reply window when nothing was
        sent to them about a document since. """
        self.ensure_one()
        Recipient = self.env['om.whatsapp.broadcast.recipient'].sudo()
        if quoted_id:
            return Recipient.search([('account_id', '=', self.id), ('message_id', '=', quoted_id)], limit=1)
        if not address or self._om_social_is_user_ref(address) or self.reply_days <= 0:
            return Recipient
        recipient = Recipient.search([
            ('account_id', '=', self.id), ('state', 'in', ('sent', 'delivered', 'read')),
            ('send_date', '>=', fields.Datetime.now() - timedelta(days=self.reply_days)),
            '|', ('number', '=', address), ('wa_id', '=', address.lstrip('+')),
        ], order='send_date desc, id desc', limit=1)
        if recipient and self.env['mail.notification'].sudo().search_count([
            ('notification_type', '=', 'om_social'), ('om_social_address', '=', address),
            ('notification_status', 'in', ('pending', 'sent')),
            ('mail_message_id.om_social_account_id', '=', self.id),
            ('mail_message_id.model', 'not in', [False, 'discuss.channel']),
            ('mail_message_id.date', '>', recipient.send_date),
        ], limit=1):
            return Recipient
        return recipient

    def _om_social_find_document(self, address, quoted_id=False, user_ref=False):
        """ The answer to a broadcast is about no document. """
        if self.channel == 'whatsapp' and self._om_broadcast_find_recipient(address, quoted_id):
            return None
        return super()._om_social_find_document(address, quoted_id, user_ref=user_ref)

    def _om_social_receive(self, address, body='', *args, from_me=False, **kwargs):
        message_id = kwargs.get('message_id')
        if self.channel != 'whatsapp' or from_me or (message_id and self.env['mail.message'].sudo().search_count(
                [('om_social_account_id', '=', self.id), ('om_social_message_id', '=', message_id)], limit=1)):
            return super()._om_social_receive(address, body, *args, from_me=from_me, **kwargs)
        number = self._om_social_format_address(address) if address else False
        recipient = self._om_broadcast_find_recipient(number, kwargs.get('quoted_id'))
        if recipient:
            self._om_broadcast_quietly(self._om_broadcast_show_in_discuss, recipient, number, kwargs)
        message = super()._om_social_receive(address, body, *args, from_me=from_me, **kwargs)
        if self._om_broadcast_is_optout(body):
            self._om_broadcast_optout(number, recipient, message, body, kwargs.get('user_ref'))
        if recipient and not recipient.reply_date:
            self._om_broadcast_quietly(recipient.write, {'reply_date': fields.Datetime.now()})
        return message

    def _om_broadcast_quietly(self, function, *args):
        """ What broadcasts add to a message received never loses it. """
        try:
            with self.env.cr.savepoint():
                return function(*args)
        except Exception:
            _logger.exception("WhatsApp broadcast: %s of %s", getattr(function, '__name__', function), self.name)
            return None

    def _om_broadcast_show_in_discuss(self, recipient, address, received):
        """ The conversation shows the broadcast message before the first
        answer to it. Only then: a broadcast to thousands does not fill
        Discuss with conversations nobody had. """
        if recipient.conversation_message_id or not self._om_social_accepts(
                address, received.get('quoted_id') or False, user_ref=received.get('user_ref') or False):
            return
        partner = self._om_social_find_partner(address, user_ref=received.get('user_ref') or False)
        channel = self._om_social_get_channel(
            address, partner, profile_name=received.get('profile_name') or False,
            user_ref=received.get('user_ref') or False, username=received.get('username') or False)
        message = channel._message_om_social(
            self, recipient.body, recipient.number, partner=partner,
            status='pending' if recipient.state == 'sent' else 'sent',
            author_id=recipient.broadcast_id.launch_user_id.partner_id.id,
            om_social_message_id=recipient.message_id or False)
        if recipient.state == 'read':
            message._om_social_notifications()._om_social_set_status('read')
        recipient.conversation_message_id = message

    # ------------------------------------------------------------
    # OPT-OUT
    # ------------------------------------------------------------

    def _om_broadcast_is_optout(self, body):
        """ Whether the whole message is an opt-out word. """
        self.ensure_one()
        text = normalise(body)
        return bool(text) and text in {normalise(word) for word in (self.om_broadcast_optout_words or '').splitlines()}

    def _om_broadcast_optout(self, address, recipient, message, body, user_ref=False):
        """ The customer wants no more marketing: their number goes to the
        phone blacklist, and they are told, once. """
        self.ensure_one()
        numbers = set()
        if address and not self._om_social_is_user_ref(address):
            numbers.add(address)
            # WhatsApp may know the customer by other digits than the number broadcasts go to
            numbers |= set(self.env['om.whatsapp.broadcast.recipient'].sudo().search(
                [('wa_id', '=', address.lstrip('+'))]).mapped('number'))
        if recipient.number:
            numbers.add(recipient.number)
        if not numbers:
            numbers |= {partner.phone_sanitized for partner in self._om_social_find_partner(False, user_ref=user_ref)
                        if partner.phone_sanitized}
        new = numbers - self._om_broadcast_opted_out(list(numbers))
        Blacklist = self.env['phone.blacklist'].sudo()
        for number in new:
            self._om_broadcast_quietly(lambda number=number: Blacklist._add(
                [number], message=self.env._("Opted out on WhatsApp: %(text)s", text=body)))
        if recipient and not recipient.optout_date:
            self._om_broadcast_quietly(recipient.write, {'optout_date': fields.Datetime.now()})
        if new and message:
            self._om_broadcast_quietly(self._om_broadcast_confirm_optout, message, address or user_ref, body)

    def _om_broadcast_confirm_optout(self, message, address, body):
        if message.model != 'discuss.channel':
            return
        channel = self.env['discuss.channel'].sudo().browse(message.res_id)
        if not self.can_send_unattended or self._om_broadcast_assistant_confirms(channel, body):
            return
        partner = channel.om_social_partner_id
        reply = self.with_context(lang=partner.lang or self.env.lang).om_broadcast_optout_reply
        if reply:
            answer = channel._message_om_social(self, reply, address, partner=partner)
            self._om_social_send_automated(answer._om_social_notifications())

    def _om_broadcast_assistant_confirms(self, channel, body):
        """ Whether the AI assistant of om_ai_whatsapp, when it is installed
        and answers here, tells the customer itself. """
        if 'om.ai.whatsapp.conversation' not in self.env or not self.om_ai_active:
            return False
        from odoo.addons.om_ai_whatsapp.models.om_ai_whatsapp_conversation import STOP_WORDS  # noqa: PLC0415
        conversation = self.env['om.ai.whatsapp.conversation'].sudo()._om_ai_get(channel)
        return normalise(body) in STOP_WORDS and conversation.state != 'stopped'

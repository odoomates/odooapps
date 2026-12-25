import hashlib
import hmac
import logging
import re
import secrets
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL, email_normalize

from odoo.addons.mail.tools.discuss import Store

from ..tools import is_whole, split_words
from .om_whatsapp_bot import OPTOUT_WORDS
from .om_whatsapp_bot_step import ADDRESS_TYPES

_logger = logging.getLogger(__name__)

CODE_MINUTES = 15
# in an hour: more is somebody guessing, a person has a look
CODE_SENDS, CODE_TRIES, CODE_WINDOW = 3, 5, timedelta(hours=1)


class OmWhatsappBotChat(models.Model):
    """ What the bot knows of one WhatsApp chat, from one conversation to the
    next: whether a person has it, and who the customer is for certain. Its
    row is the lock between the bot and the people who answer. """
    _name = 'om.whatsapp.bot.chat'
    _description = 'WhatsApp Bot Chat'
    _order = 'write_date desc, id desc'
    _rec_name = 'channel_id'

    channel_id = fields.Many2one('discuss.channel', string='Chat', required=True, ondelete='cascade', readonly=True)
    account_id = fields.Many2one(related='channel_id.om_social_account_id', string='WhatsApp Account')
    number = fields.Char(related='channel_id.om_social_address')
    state = fields.Selection(
        [('bot', 'Bot'), ('person', 'Person')], string='Answered By', default='bot', required=True, readonly=True)
    silent_until = fields.Datetime(
        'Bot Silent Until', readonly=True, help="Empty while a person answers: until they give the chat back.")
    person_id = fields.Many2one('res.users', readonly=True, ondelete='set null')
    back_date = fields.Datetime('Given Back On', readonly=True)
    conversation_id = fields.Many2one(
        'om.whatsapp.bot.conversation', string='Last Conversation', readonly=True, ondelete='set null',
        index='btree_not_null')
    conversation_ids = fields.One2many('om.whatsapp.bot.conversation', 'chat_id', string='Conversations')
    code_hash = fields.Char(readonly=True, copy=False, groups=fields.NO_ACCESS)
    code_partner_id = fields.Many2one('res.partner', readonly=True, ondelete='set null', groups=fields.NO_ACCESS)
    code_expiry = fields.Datetime(readonly=True, groups=fields.NO_ACCESS)
    code_window_start = fields.Datetime(readonly=True, groups=fields.NO_ACCESS)
    code_sends = fields.Integer(readonly=True, groups=fields.NO_ACCESS)
    code_tries = fields.Integer(readonly=True, groups=fields.NO_ACCESS)

    _channel_unique = models.Constraint('UNIQUE (channel_id)', 'A chat is known once.')

    @api.model
    def _take(self, channel):
        """ The chat of ``channel``, made if needed, and locked until the end
        of the transaction: the bot, and a person who answers, come one after
        the other. The one who comes second to a chat changed meanwhile gets
        a serialization error, and runs again. """
        self.env.flush_all()
        self.env.cr.execute(SQL("""
            INSERT INTO om_whatsapp_bot_chat (channel_id, state, create_uid, create_date, write_uid, write_date)
                 VALUES (%(channel)s, 'bot', %(uid)s, NOW() AT TIME ZONE 'UTC', %(uid)s, NOW() AT TIME ZONE 'UTC')
            ON CONFLICT (channel_id) DO UPDATE SET write_date = EXCLUDED.write_date
              RETURNING id, (xmax = 0)""", channel=channel.id, uid=self.env.uid), log_exceptions=False)
        chat_id, created = self.env.cr.fetchone()
        chat = self.sudo().browse(chat_id)
        chat.invalidate_recordset()
        if created and (last := chat._last_written_by_person()):
            chat._hold(last.author_id.user_ids.filtered(lambda u: not u.share)[:1], last.date)
        return chat

    def _last_written_by_person(self):
        """ The last message a person wrote in this chat before the bot knew
        it: the copies of the messages of documents, which may be automatic,
        are no answer. """
        self.ensure_one()
        messages = self.env['mail.message'].sudo().search([
            ('model', '=', 'discuss.channel'), ('res_id', '=', self.channel_id.id), ('message_type', '=', 'om_social'),
            ('date', '>=', fields.Datetime.now() - timedelta(days=30)),
            ('notification_ids.notification_type', '=', 'om_social'),
        ], order='id desc', limit=20)
        root = self.env.ref('base.partner_root')
        for message in messages:
            copied = message.om_social_message_id and len(message._om_social_copies()) > 1
            if not copied and message.author_id != root:
                return message
        return None

    def _bots(self):
        """ The bots that answer in this chat. """
        self.ensure_one()
        return self.channel_id.om_social_account_id._om_bot_bots()

    # ------------------------------------------------------------
    # A PERSON, OR THE BOT
    # ------------------------------------------------------------

    def _hold(self, user=None, since=None):
        """ A person has the chat from ``since``: the bot says nothing more,
        not even what it was about to say. """
        self.ensure_one()
        hours = self.conversation_id.bot_id.handover_hours if self.conversation_id else max(
            self._bots().mapped('handover_hours'), default=24)
        self.write({
            'state': 'person',
            'person_id': user.id if user else False,
            'silent_until': (since or fields.Datetime.now()) + timedelta(hours=hours) if hours > 0 else False,
        })
        self._show_state()

    def _person_answers(self, user=None):
        """ ``user`` writes to the customer: at once, before their message
        goes, the bot stops. """
        self.ensure_one()
        self.conversation_id._cancel_unsent()
        if self.conversation_id.state == 'running':
            self.conversation_id.write({
                'state': 'person', 'offered': False,
                'handover_reason': self.env._("%(user)s answered", user=user.name) if user
                else self.env._("answered from the phone")})
        self._hold(user)

    def _give_back(self):
        self.ensure_one()
        self.write({'state': 'bot', 'silent_until': False, 'person_id': False, 'back_date': fields.Datetime.now()})
        self._show_state()

    def _is_silent(self):
        """ Whether a person has the chat now. """
        self.ensure_one()
        return self.state == 'person' and (not self.silent_until or self.silent_until > fields.Datetime.now())

    def _show_state(self):
        """ The open conversations in Discuss show who answers now. """
        channel = self.channel_id
        Store(bus_channel=channel).add(channel, '_store_om_bot_fields')

    def action_take_over(self):
        for chat in self:
            chat.account_id._om_social_check_user()
            chat = self.sudo()._take(chat.channel_id)
            chat._person_answers(self.env.user)
        return True

    def action_give_back(self):
        for chat in self:
            chat.account_id._om_social_check_user()
            self.sudo()._take(chat.channel_id)._give_back()
        return True

    def action_open_channel(self):
        self.ensure_one()
        return self.channel_id.open_chat_window_action()

    # ------------------------------------------------------------
    # WHO THE CUSTOMER IS
    # ------------------------------------------------------------

    def _number_holders(self):
        """ The contacts who have the number of this chat, in any company.
        One whose phone Odoo could not read (no country) counts when its last
        digits are the same: in doubt, the customer is not certain. The
        addresses of a holder with the same number are the same customer. """
        self.ensure_one()
        number = self.channel_id.om_social_address
        Partner = self.env['res.partner'].sudo()
        if not number or self.channel_id.om_social_account_id._om_social_is_user_ref(number):
            return Partner
        holders = Partner.search([('phone_sanitized', '=', number)])
        digits = re.sub(r'\D', '', number)[-8:]
        if len(digits) == 8:
            holders |= Partner.search([('phone_sanitized', '=', False), ('phone_mobile_search', 'ilike', digits)])
        return holders.filtered(
            lambda p: not (p.type in ADDRESS_TYPES and p.parent_id in holders))

    def _certain_partner(self):
        """ The contact of this chat when nobody else can be: the only one
        with the number, in the company of the account. """
        self.ensure_one()
        holders = self._number_holders()
        channel = self.channel_id
        company, linked = channel.om_social_account_id.company_id, channel.om_social_partner_id
        if linked.type in ADDRESS_TYPES and linked.parent_id:
            linked = linked.parent_id
        certain = (
            len(holders) == 1 and holders.phone_sanitized == channel.om_social_address
            and (not holders.company_id or holders.company_id == company)
            # a user linked the chat to somebody else
            and (not linked or linked == holders))
        return holders if certain else holders.browse()

    # ------------------------------------------------------------
    # THE CODE BY EMAIL
    # ------------------------------------------------------------

    def _code_digest(self, code):
        secret = self.env['ir.config_parameter'].sudo().get_str('database.secret') or ''
        return hmac.new(secret.encode(), f'om.whatsapp.bot:{self.id}:{code}'.encode(), hashlib.sha256).hexdigest()

    def _code_allowed(self, sending=False):
        """ Whether codes may still be tried in this hour, and a new one be
        sent if ``sending``: the last code sent may be tried as any other. """
        self.ensure_one()
        now = fields.Datetime.now()
        if not self.code_window_start or self.code_window_start < now - CODE_WINDOW:
            self.write({'code_window_start': now, 'code_sends': 0, 'code_tries': 0})
        return self.code_tries < CODE_TRIES and (not sending or self.code_sends < CODE_SENDS)

    def _code_send(self, partner):
        """ Mail a code of six digits to the address of the contact: the
        answer of the bot does not say whether one went. """
        self.ensure_one()
        self.code_sends += 1
        email = email_normalize(partner.email or '') if partner else False
        if not email:
            self.write({'code_hash': False, 'code_partner_id': False, 'code_expiry': False})
            return
        code = f'{secrets.randbelow(10 ** 6):06d}'
        self.write({
            'code_hash': self._code_digest(code), 'code_partner_id': partner.id,
            'code_expiry': fields.Datetime.now() + timedelta(minutes=CODE_MINUTES),
        })
        template = self.env.ref('om_whatsapp_bot.mail_template_code')
        company = self.channel_id.om_social_account_id.company_id
        template.sudo().with_company(company).with_context(
            om_bot_code=code, om_bot_company=company.name, lang=partner.lang or self.env.lang,
        ).send_mail(
            partner.id, email_layout_xmlid='mail.mail_notification_light',
            # not on the contact: the code stays out of its chatter
            email_values={'model': False, 'res_id': False, 'email_to': email, 'recipient_ids': [], 'auto_delete': True})
        self.env.ref('mail.ir_cron_mail_scheduler_action').sudo()._trigger()

    def _code_check(self, text):
        """ The contact the code ``text`` was mailed to, or none. """
        self.ensure_one()
        self.code_tries += 1
        code = re.sub(r'\D', '', text or '')
        partner = self.code_partner_id
        if not partner or not self.code_hash or self.code_expiry < fields.Datetime.now() \
                or not hmac.compare_digest(self.code_hash, self._code_digest(code)):
            return partner.browse()
        self.write({'code_hash': False, 'code_partner_id': False, 'code_expiry': False})
        return partner if partner in self._number_holders() else partner.browse()

    # ------------------------------------------------------------
    # A MESSAGE OF THE CUSTOMER
    # ------------------------------------------------------------

    def _handle(self, job):
        """ Answer the message of ``job``, or not.

        :return: why the bot said nothing, or False
        """
        self.ensure_one()
        channel = self.channel_id
        account = channel.om_social_account_id
        bots = self._bots()
        if not bots:
            return 'no_bot'
        if job._is_old():
            return 'old'
        text = job.text or ''
        optout = split_words(OPTOUT_WORDS) + account._om_bot_optout_words()
        conversation = self.conversation_id
        if not job.tap and is_whole(text, optout):
            # other modules act on it; the bot says no word more in this conversation
            if conversation.state == 'running':
                conversation.write({'state': 'stopped', 'offered': False})
            return 'optout'
        if self.env['phone.blacklist'].sudo().search_count([('number', '=', channel.om_social_address)], limit=1):
            return 'optout'
        if self._is_silent():
            return 'person'
        if self.state == 'person':
            self._give_back()
        if conversation.state == 'running' and (
                conversation.bot_id not in bots or conversation._is_forgotten()):
            conversation.write({'state': 'left', 'offered': False})
        running = conversation if conversation.state == 'running' else conversation.browse()
        if (running or bots[:1]) and self._said_lately() >= (running.bot_id or bots[0]).hourly_limit:
            conversation = running or conversation._begin(self, bots[0])
            conversation.with_context(lang=conversation._lang())._bot_hand_over(
                self.env._("too many messages of the bot in an hour: another bot may be answering"), silent=True)
            return 'limit'
        return self._answer(job, bots, running)

    def _said_lately(self):
        return self.env['om.whatsapp.bot.message'].sudo().search_count([
            ('conversation_id.chat_id', '=', self.id),
            ('create_date', '>=', fields.Datetime.now() - timedelta(hours=1))])

    def _answer(self, job, bots, running):
        text, Conversation = job.text or '', self.env['om.whatsapp.bot.conversation']
        if not job.tap:
            for bot in bots:
                if is_whole(text, split_words(bot.with_context(lang=self._lang(bot)).start_words)):
                    Conversation._begin(self, bot, job)._in_lang()._bot_start()
                    return False
        option = Conversation._bot_option(job.tap.split(':')[-1], bots) if (job.tap or '').startswith('omb:o:') \
            else self.env['om.whatsapp.bot.option']
        if option and option.step_id.bot_id != running.bot_id:
            # a choice further up in the chat, of a conversation that ended
            conversation = Conversation._begin(self, option.step_id.bot_id, job)
            conversation.step_id = option.step_id
            conversation._in_lang()._bot_tapped(job.tap)
            return False
        if job.tap and not running and not option and self.conversation_id.bot_id in bots:
            # a document further up in the chat
            conversation = Conversation._begin(self, self.conversation_id.bot_id, job)
            conversation._in_lang()._bot_tapped(job.tap)
            return False
        if running:
            running._count_in(job)
            if not job.tap and (job.aside or running._wrote_before(job)) \
                    and not is_whole(text, split_words(running._in_lang().bot_id.handover_words)):
                return 'aside' if job.aside else 'early'
            running._in_lang()._bot_receive(text, job.tap)
            return False
        for bot in bots:
            if is_whole(text, split_words(bot.with_context(lang=self._lang(bot)).handover_words)):
                conversation = Conversation._begin(self, bot, job)
                conversation._in_lang()._bot_hand_over(self.env._("the customer asked for a person"))
                return False
        if job.aside:
            return 'aside'
        for bot in bots:
            if self._starts(bot):
                Conversation._begin(self, bot, job)._in_lang()._bot_start()
                return False
        return 'no_start'

    def _starts(self, bot):
        """ Whether ``bot`` answers a message that is none of its words. What
        was said before a person gave the chat back does not count. """
        if bot.start_mode == 'words':
            return False
        since = bot._today_start() if bot.start_mode == 'day' \
            else fields.Datetime.now() - timedelta(hours=bot.restart_hours)
        field = 'create_date' if bot.start_mode == 'day' else 'last_date'
        return not self.env['om.whatsapp.bot.conversation'].search_count(
            [('chat_id', '=', self.id), (field, '>=', since), *(
                [('create_date', '>', self.back_date)] if self.back_date else [])], limit=1)

    def _lang(self, bot):
        partner = self._certain_partner()
        return partner.lang or bot.company_id.partner_id.lang or self.env.lang or 'en_US'

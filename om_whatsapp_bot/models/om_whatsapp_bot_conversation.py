import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.tools import email_normalize

_logger = logging.getLogger(__name__)


class OmWhatsappBotConversation(models.Model):
    """ One conversation of a customer with a bot, from its first message to
    its end. """
    _name = 'om.whatsapp.bot.conversation'
    _inherit = ['om.whatsapp.bot.engine']
    _description = 'WhatsApp Bot Conversation'
    _order = 'id desc'
    _rec_name = 'channel_id'

    chat_id = fields.Many2one(
        'om.whatsapp.bot.chat', string='Bot Chat', required=True, ondelete='cascade', index=True, readonly=True)
    channel_id = fields.Many2one(related='chat_id.channel_id', string='Chat', store=True, index='btree_not_null')
    account_id = fields.Many2one(
        'om.social.account', string='WhatsApp Account', ondelete='cascade', index=True, readonly=True)
    company_id = fields.Many2one(related='account_id.company_id', store=True)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', ondelete='set null', index='btree_not_null', readonly=True,
        help="The contact, when it is certain.")
    verified_partner_id = fields.Many2one('res.partner', ondelete='set null', readonly=True, copy=False,
                                          help="The contact who typed the code mailed to them.")
    asking = fields.Selection([('email', 'Email'), ('code', 'Code')], readonly=True, copy=False)
    create_date = fields.Datetime('Started On', index=True)
    last_date = fields.Datetime('Last Message', readonly=True, default=fields.Datetime.now)
    in_count = fields.Integer('Messages Received', readonly=True)
    handover_user_ids = fields.Many2many('res.users', string='People Told', readonly=True)
    answer_ids = fields.One2many('om.whatsapp.bot.answer', 'conversation_id', string='Answers')
    message_ids = fields.One2many('om.whatsapp.bot.message', 'conversation_id', string='Messages of the Bot')

    @api.model
    def _begin(self, chat, bot, job=None):
        """ A new conversation in ``chat``; the one that was running is left. """
        if chat.conversation_id.state == 'running':
            chat.conversation_id.write({'state': 'left', 'offered': False})
        conversation = self.create({
            'bot_id': bot.id, 'chat_id': chat.id, 'account_id': chat.channel_id.om_social_account_id.id,
            'step_id': bot._first_step().id,
        })
        conversation.partner_id = conversation._bot_partner()
        chat.conversation_id = conversation
        if job:
            conversation._count_in(job)
        return conversation

    def _lang(self):
        partner = self._bot_partner()
        return partner.lang or self.bot_id.company_id.partner_id.lang or self.env.lang or 'en_US'

    def _in_lang(self):
        """ This conversation in the language of the customer, in the company
        of the bot only. """
        self.ensure_one()
        company = self.bot_id.company_id
        return self.with_context(lang=self._lang(), allowed_company_ids=company.ids).with_company(company)

    def _count_in(self, job):
        self.write({'in_count': self.in_count + 1, 'last_date': fields.Datetime.now()})

    def _is_forgotten(self):
        self.ensure_one()
        return self.last_date < fields.Datetime.now() - timedelta(hours=self.bot_id.restart_hours)

    def _wrote_before(self, job):
        """ Whether the customer wrote the message before the bot said its
        last word: three messages in a row get one answer. """
        self.ensure_one()
        last = self.message_ids.message_id.ids
        return bool(last and job.message_id and job.message_id.id < max(last))

    # ------------------------------------------------------------
    # THE ENGINE, FOR A CUSTOMER
    # ------------------------------------------------------------

    def _bot_partner(self):
        self.ensure_one()
        if self.verified_partner_id:
            return self.verified_partner_id & self.chat_id._number_holders()
        if self.bot_id.identity_check == 'code':
            return self.env['res.partner']
        return self.chat_id._certain_partner()

    def _bot_say(self, text, offered=None, step=None, file=None):
        """ Post the message in the chat, to be sent once this is saved: see
        ``om.whatsapp.bot.message``. """
        self.ensure_one()
        if not text and not file:
            return
        channel, account = self.channel_id, self.account_id
        attachments = [file] if file and account.can_send_files else []
        message = channel.with_context(om_bot_sending=True)._message_om_social(
            account, self._full_text(text, offered), channel._om_social_recipient(),
            partner=channel.om_social_partner_id, status='process', author_id=self.env.ref('base.partner_root').id,
            attachments=attachments)
        self.env['om.whatsapp.bot.message'].create({
            'conversation_id': self.id, 'step_id': step.id if step else False, 'message_id': message.id,
            'text': text, 'offered': offered or False, 'list_button': step.list_button if step else False,
            'as_list': bool(step and step.kind == 'menu' and step.menu_kind == 'list'),
        })

    def _full_text(self, text, offered):
        """ The text with its choices numbered: what the users read in
        Discuss, and the customer where WhatsApp has no buttons. """
        if not offered:
            return text
        lines = [f"{place}. {item['title']}" + (f" - {item['description']}" if item.get('description') else '')
                 for place, item in enumerate(offered, start=1)]
        parts = [text, '\n'.join(lines)]
        if not self.account_id._om_bot_has_buttons():
            parts.append(self.env._("Answer with the number of your choice."))
        return '\n\n'.join(filter(None, parts))

    def _bot_keep_answer(self, step, shown):
        self.env['om.whatsapp.bot.answer'].create({
            'conversation_id': self.id, 'step_id': step.id, 'name': step.name, 'value': shown})

    def _bot_send_template(self, template):
        """ The template goes from the contact, as any other: with its files,
        its buttons, and the opt-outs respected. """
        messages = self._bot_partner().sudo()._message_om_whatsapp_template(template, account=self.account_id)
        self.env['om.whatsapp.bot.message'].create([{
            'conversation_id': self.id, 'step_id': self.step_id.id, 'message_id': message.id, 'state': 'sent',
        } for message in messages])

    def _bot_call_person(self, reason, users):
        """ The chat is for a person: they see why, and what the customer
        answered. """
        self.ensure_one()
        channel, account = self.channel_id, self.account_id
        users = users.filtered(lambda u: u.active and u in account.user_ids) or account.user_ids
        self.chat_id._hold()
        self.handover_user_ids = users
        if not users:
            _logger.warning("WhatsApp bot %s: nobody to hand the chat %s over to", self.bot_id.name, channel.id)
        body = Markup('<p>%s</p>') % self.env._(
            "%(bot)s handed the conversation over: %(reason)s", bot=self.bot_id.name, reason=reason)
        if self.answer_ids:
            body += Markup('<ul>%s</ul>') % Markup().join(
                Markup('<li>%s: %s</li>') % (answer.name, answer.value) for answer in self.answer_ids)
        channel.sudo().message_post(body=body, message_type='notification', subtype_xmlid='mail.mt_note',
                                    author_id=self.env.ref('base.partner_root').id)
        if users:
            link = f'/odoo/action-mail.action_discuss?active_id=discuss.channel_{channel.id}'
            self.env['mail.thread'].sudo().message_notify(
                partner_ids=users.partner_id.ids,
                author_id=self.env.ref('base.partner_root').id,
                subject=self.env._("WhatsApp: %s needs a person", channel.name),
                body=body + Markup('<p><a href="%s">%s</a></p>') % (link, escape(self.env._("Open the conversation"))),
                model=self._name, res_id=self.id,
                model_description=self.env._("WhatsApp conversation"),
            )

    # ------------------------------------------------------------
    # WHO THEY ARE
    # ------------------------------------------------------------

    def _bot_identify(self, step):
        """ Several contacts have the number, or the bot always asks: a code
        mailed to an address only the customer knows and reads. A number of no
        contact cannot be recognised. """
        chat, bot = self.chat_id, self.bot_id
        if bot.identity_check == 'number' or not chat._number_holders().filtered('email'):
            return False
        if not chat._code_allowed(sending=True):
            self._bot_hand_over(self.env._("too many codes sent or tried"))
            return False
        self.asking = 'email'
        self._bot_say(self.env._("To protect your data, please write the email address we have for you."), step=step)
        return True

    def _bot_identity_answer(self, text):
        chat = self.chat_id
        if not self.asking:
            return None
        gives_email = self.asking == 'email' or '@' in (text or '')
        if not chat._code_allowed(sending=gives_email):
            self._bot_hand_over(self.env._("too many codes sent or tried"))
            return None
        if gives_email:
            email = email_normalize((text or '').strip())
            holders = chat._number_holders().filtered(lambda p: email and email_normalize(p.email or '') == email)
            chat._code_send(holders if len(holders) == 1 else holders.browse())
            self.asking = 'code'
            # the same words whether the address is right or not
            self._bot_say(self.env._(
                "If this is the address we have, you get an email with a code of 6 digits now. Please write the code "
                "here."),
                step=self.step_id)
            return False
        partner = chat._code_check(text)
        if partner:
            self.write({'verified_partner_id': partner.id, 'partner_id': partner.id, 'asking': False})
            return True
        if chat._code_allowed():
            self._bot_say(self.env._(
                "This code is not right. Try again, or write your email address to get a new one."), step=self.step_id)
        else:
            self._bot_hand_over(self.env._("too many codes sent or tried"))
        return False

    # ------------------------------------------------------------
    # A PERSON
    # ------------------------------------------------------------

    def _cancel_unsent(self):
        """ What the bot said and WhatsApp does not have yet never goes. """
        messages = self.message_ids.filtered(lambda m: m.create_date >= fields.Datetime.now() - timedelta(days=1))
        unsent = messages.message_id._om_social_notifications().filtered(
            lambda n: n.notification_status in ('ready', 'process'))
        unsent._om_social_set_status('cancel')
        messages.filtered(lambda m: m.state == 'queued').state = 'canceled'

    def action_take_over(self):
        return self.chat_id.action_take_over()

    def action_give_back(self):
        return self.chat_id.action_give_back()

    def action_open_channel(self):
        self.ensure_one()
        return self.channel_id.open_chat_window_action()


class OmWhatsappBotAnswer(models.Model):
    """ What a customer answered to a question. """
    _name = 'om.whatsapp.bot.answer'
    _description = 'WhatsApp Bot Answer'
    _order = 'id'

    conversation_id = fields.Many2one('om.whatsapp.bot.conversation', required=True, ondelete='cascade', index=True)
    step_id = fields.Many2one('om.whatsapp.bot.step', ondelete='set null', index='btree_not_null')
    name = fields.Char('Question', required=True)
    value = fields.Text('Answer')
    bot_id = fields.Many2one(related='conversation_id.bot_id')
    company_id = fields.Many2one(related='conversation_id.company_id')
    account_id = fields.Many2one(related='conversation_id.account_id')

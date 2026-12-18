from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.base.models.res_partner import _tz_get

from ..tools import split_words

# the words of a customer who wants no more messages: other modules act on them, the bot never does
OPTOUT_WORDS = (
    'stop, stop all, unsubscribe, opt out, optout, stop promotions, arret, arreter, desabonner, baja, parar, sair, '
    'abmelden, stopp, afmelden, disiscrivimi, إيقاف, إلغاء الاشتراك')


class OmWhatsappBot(models.Model):
    """ A bot that answers the customers of WhatsApp accounts, step by step,
    as a user drew it. It answers nothing it was not told: no AI. """
    _name = 'om.whatsapp.bot'
    _inherit = ['mail.render.mixin']
    _description = 'WhatsApp Bot'
    _order = 'sequence, id'

    # rendered by the server: who may write a placeholder is checked when it is saved
    _unrestricted_rendering = True

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    enabled = fields.Boolean('Answers Customers', copy=False, readonly=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    account_ids = fields.Many2many(
        'om.social.account', string='WhatsApp Accounts', copy=False,
        domain="[('channel', '=', 'whatsapp'), ('company_id', '=', company_id)]",
        help="The numbers the bot answers on. They must send by themselves: Meta Cloud API or WhatsApp QR.")

    # ---- when it answers
    start_mode = fields.Selection([
        ('new', 'Every new conversation'),
        ('day', 'The first message of the day'),
        ('words', 'The start words only'),
    ], string='Answers To', default='new', required=True)
    start_words = fields.Text(
        default='menu', translate=True,
        help="Between commas. A message that is one of them starts the bot, at any time.")
    restart_hours = fields.Integer(
        'New Conversation After (hours)', default=12,
        help="A customer silent for this long starts again from the first step.")
    calendar_id = fields.Many2one(
        'resource.calendar', string='Opening Hours', help="Empty: always open.")
    tz = fields.Selection(
        _tz_get, string='Timezone', required=True,
        default=lambda self: self.env.company.tz or self.env.user.tz or 'UTC')
    closed_text = fields.Text(
        'Message Outside Opening Hours', translate=True,
        help="Sent first when the bot starts outside the opening hours.")
    closed_continue = fields.Boolean(
        'Then Go On', default=True, help="Outside the opening hours too, the bot goes on with its steps.")

    # ---- when it does not understand
    fallback_text = fields.Text(
        'When Not Understood', translate=True, required=True,
        default=lambda self: self.env._("Sorry, I did not understand."))
    wrong_limit = fields.Integer(
        'Wrong Answers', default=3, help="After this many answers in a row not understood, a person takes over.")

    # ---- a person
    handover_words = fields.Text(
        'Words for a Person', translate=True, default=lambda self: self.env._("person, human, agent"),
        help="Between commas. A customer who writes one of them gets a person.")
    handover_text = fields.Text(
        'Hand Over Message', translate=True,
        default=lambda self: self.env._("Thank you! A colleague will answer you here."))
    handover_user_ids = fields.Many2many(
        'res.users', 'om_whatsapp_bot_users_rel', string='People', domain="[('share', '=', False)]",
        help="Told when the bot hands a conversation over. Empty: all the users of the account.")
    handover_hours = fields.Integer(
        'Silent For (hours)', default=24,
        help="The bot stays silent this long after a person took over or last wrote, unless they give the conversation "
             "back before. 0: until they give it back.")

    identity_check = fields.Selection([
        ('number', "The phone number; a person when several contacts have it"),
        ('number_code', "The phone number; a code by email when several contacts have it"),
        ('code', "Always a code by email"),
    ], string='Customer Recognised By', default='number', required=True,
        help="Before the bot shows the documents of a contact.")
    hourly_limit = fields.Integer(
        'Messages per Hour', default=30, required=True,
        help="At most this many messages of the bot to one customer in an hour, then a person is told: another bot may "
             "be answering.")

    step_ids = fields.One2many('om.whatsapp.bot.step', 'bot_id', string='Steps')
    start_step_id = fields.Many2one(
        'om.whatsapp.bot.step', string='First Step', copy=False, ondelete='set null', index='btree_not_null',
        domain="[('bot_id', '=', id)]", help="Empty: the first of the list.")
    problems = fields.Text(compute='_compute_problems')
    warnings = fields.Text(compute='_compute_problems')
    conversation_count = fields.Integer(compute='_compute_conversation_count')

    _hourly_limit_positive = models.Constraint(
        'CHECK (hourly_limit > 0)', 'The bot needs a limit of messages per hour.')

    def _compute_render_model(self):
        self.render_model = 'res.partner'

    def _compute_conversation_count(self):
        counts = dict(self.env['om.whatsapp.bot.conversation']._read_group(
            [('bot_id', 'in', self.ids)], ['bot_id'], ['__count']))
        for bot in self:
            bot.conversation_count = counts.get(bot, 0)

    @api.constrains('company_id', 'account_ids')
    def _check_accounts(self):
        for bot in self:
            if any(account.company_id != bot.company_id or account.channel != 'whatsapp'
                   for account in bot.account_ids):
                raise ValidationError(self.env._(
                    "%(bot)s answers on the WhatsApp accounts of its own company only.", bot=bot.name))

    @api.constrains('start_words', 'handover_words')
    def _check_words(self):
        optout = set(split_words(OPTOUT_WORDS))
        for bot in self:
            words = split_words(bot.start_words) + split_words(bot.handover_words)
            if taken := optout.intersection(words):
                raise ValidationError(self.env._(
                    "%(words)s: customers write this to get no more messages, the bot does not answer it.",
                    words=', '.join(sorted(taken))))

    @api.constrains('enabled', 'account_ids')
    def _check_enabled(self):
        for bot in self.filtered('enabled'):
            if problems := bot._account_problems():
                raise ValidationError('\n'.join(problems))

    def write(self, vals):
        if vals.get('active') is False:
            vals = dict(vals, enabled=False)
        return super().write(vals)

    def copy(self, default=None):
        """ The copy has its own steps, linked to each other as the ones of
        the original; it answers nobody yet. """
        copies = super().copy(default)
        for bot, new in zip(self, copies, strict=True):
            steps = {step.id: step.copy({'bot_id': new.id}) for step in bot.step_ids}
            for step in bot.step_ids:
                twin = steps[step.id]
                for record, copied in zip((step, *step.option_ids), (twin, *twin.option_ids), strict=True):
                    copied.write({name: steps[record[name].id].id for name in record._link_fields() if record[name]})
            if bot.start_step_id.id in steps:
                new.start_step_id = steps[bot.start_step_id.id]
        return copies

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def action_enable(self):
        for bot in self:
            problems = [bot.problems] if bot.problems else []
            if not bot.account_ids:
                problems.append(self.env._("Choose the WhatsApp accounts the bot answers on."))
            if problems:
                raise UserError('\n'.join(problems))
        self.enabled = True
        return True

    def action_disable(self):
        self.enabled = False
        return True

    def action_try(self):
        self.ensure_one()
        return self.env['om.whatsapp.bot.try'].create({'bot_id': self.id})._action_open()

    def action_view_conversations(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_whatsapp_bot.om_whatsapp_bot_conversation_action')
        action['domain'] = [('bot_id', '=', self.id)]
        return action

    # ------------------------------------------------------------
    # CHECK: what keeps the bot from working
    # ------------------------------------------------------------

    @api.depends('step_ids', 'start_step_id', 'account_ids', 'handover_user_ids', 'identity_check')
    def _compute_problems(self):
        for bot in self:
            problems, warnings = bot._check_steps()
            bot.problems = '\n'.join(problems) or False
            bot.warnings = '\n'.join(warnings) or False

    def _account_problems(self):
        """ Why the bot cannot answer on its accounts: bridges add theirs. """
        self.ensure_one()
        return [self.env._(
            "%(account)s cannot send by itself: the bot needs an account of the Meta Cloud API or WhatsApp QR.",
            account=account.name) for account in self.account_ids if not account.can_send_unattended]

    def _first_step(self):
        self.ensure_one()
        return self.start_step_id or self.step_ids[:1]

    def _check_steps(self):
        """ (what keeps the bot from working, what is worth a look). """
        self.ensure_one()
        first = self._first_step()
        if not first:
            return [self.env._("The bot has no step.")], []
        problems = self._account_problems()
        for step in self.step_ids:
            problems += [f'{step.name}: {problem}' for problem in step._problems()]
        # the steps reached from the first one
        reached, todo = first, first
        while todo:
            todo = todo._next_steps() - reached
            reached |= todo
        warnings = [self.env._("%(step)s: no step leads to it.", step=step.name) for step in self.step_ids - reached]
        for circle in self._endless():
            problems.append(self.env._(
                "%(steps)s: the bot would go round for ever without waiting for the customer.",
                steps=' > '.join(step.name for step in circle)))
        if not reached.filtered(lambda s: s.kind in ('handover', 'end')) and not split_words(self.handover_words):
            warnings.append(self.env._("The customer can never end the conversation nor get a person."))
        people = self.handover_user_ids | self.step_ids.filtered(lambda s: s.kind == 'handover').user_ids
        for account in self.account_ids:
            if outside := people - account.user_ids:
                problems.append(self.env._(
                    "%(users)s cannot answer from %(account)s: add them to the users of the account.",
                    users=', '.join(outside.mapped('name')), account=account.name))
        return problems, warnings

    def _endless(self):
        """ The circles of steps in which nothing waits for the customer. """
        circles, done = [], set()

        def follow(step, path):
            if step in path:
                circles.append(path[path.index(step):])
                return
            if step.id in done or step._always_waits():
                return
            for following in step._next_steps():
                follow(following, [*path, step])
            done.add(step.id)

        for step in self.step_ids:
            follow(step, [])
        return circles

    # ------------------------------------------------------------
    # TIME
    # ------------------------------------------------------------

    def _is_open(self, now=None):
        self.ensure_one()
        if not self.calendar_id:
            return True
        now = (now or fields.Datetime.now()).replace(tzinfo=UTC).astimezone(ZoneInfo(self.tz))
        minute = timedelta(minutes=1)
        intervals = self.calendar_id.sudo()._work_intervals_batch(now - minute, now + minute)
        return any(start <= now < stop for start, stop, _meta in intervals.get(False, []))

    def _today_start(self):
        """ Midnight of the bot, in UTC. """
        self.ensure_one()
        now = fields.Datetime.now().replace(tzinfo=UTC).astimezone(ZoneInfo(self.tz))
        midnight = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
        return midnight.astimezone(UTC).replace(tzinfo=None)

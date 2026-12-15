from ast import literal_eval

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

# what a broadcast sends and to whom: fixed once it is launched
CONTENT_FIELDS = {'account_id', 'template_id', 'contact_language', 'list_ids', 'use_filter', 'domain'}
# kept by the actions, never written by a user: they guard against sending twice
SYSTEM_FIELDS = {'state', 'schedule_date', 'pause_reason', 'launch_user_id', 'prepared_date', 'resume_date',
                 'done_date', 'recipient_ids'}
LOCKED_STATES = ('scheduled', 'running', 'paused')
# this many failures in a row, and the broadcast stops to ask for a look
FAILURES_IN_A_ROW = 20


class OmWhatsappBroadcast(models.Model):
    """ One approved template of Meta sent to many contacts, each number
    once. Launching it makes one recipient per contact; the scheduled action
    sends them one by one, each saved before and after the call to Meta. """
    _name = 'om.whatsapp.broadcast'
    _inherit = ['mail.thread']
    _description = 'WhatsApp Broadcast'
    _order = 'schedule_date desc, id desc'

    name = fields.Char(required=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('scheduled', 'Scheduled'),
        ('running', 'Sending'),
        ('paused', 'Paused'),
        ('done', 'Done'),
        ('canceled', 'Cancelled'),
    ], string='Status', required=True, default='draft', readonly=True, copy=False, tracking=True)
    account_id = fields.Many2one(
        'om.social.account', 'Account', required=True, ondelete='restrict', index=True,
        domain="[('channel', '=', 'whatsapp')]",
        default=lambda self: self.env['om.social.account'].search(
            [('provider', '=', 'meta'), ('user_ids', 'in', self.env.uid)], limit=1),
        help="The WhatsApp number the broadcast is sent from.")
    account_problem = fields.Char(compute='_compute_account_problem')
    company_id = fields.Many2one(related='account_id.company_id', store=True)
    template_id = fields.Many2one(
        'om.whatsapp.template', 'Template', required=True, ondelete='restrict', index=True,
        domain="[('account_id', '=', account_id), ('meta_status', '=', 'APPROVED'), ('model', '=', 'res.partner'), "
               "('report_id', '=', False), ('meta_category', '!=', 'AUTHENTICATION')]",
        help="Only a template approved by Meta can be sent to customers who have not written in the last 24 hours.")
    template_category = fields.Selection(related='template_id.meta_category')
    contact_language = fields.Boolean(
        'In the Language of the Contact', default=True,
        help="When Meta approved the template in several languages (the same name in Meta), each contact gets the one "
             "of their language; the others get the template chosen here.")
    list_ids = fields.Many2many('om.whatsapp.broadcast.list', string='Lists')
    use_filter = fields.Boolean(
        'Add Contacts by a Filter', help="The contacts the filter finds are added to the ones of the lists.")
    domain = fields.Char('Filter on Contacts', default='[]')
    schedule_date = fields.Datetime('Send On', copy=False, readonly=True)
    pause_reason = fields.Text(readonly=True, copy=False)
    waiting_reason = fields.Text(compute='_compute_waiting_reason')
    launch_user_id = fields.Many2one('res.users', 'Launched by', readonly=True, copy=False)
    prepared_date = fields.Datetime('Started On', readonly=True, copy=False)
    resume_date = fields.Datetime('Resumed On', readonly=True, copy=False)
    done_date = fields.Datetime('Finished On', readonly=True, copy=False)
    preview_partner_id = fields.Many2one('res.partner', 'Preview for', compute='_compute_preview_partner_id',
                                         store=True, readonly=False, copy=False, ondelete='set null')
    preview = fields.Html(compute='_compute_preview', sanitize=False)
    contact_count = fields.Integer('Contacts', compute='_compute_contact_count')
    recipient_ids = fields.One2many('om.whatsapp.broadcast.recipient', 'broadcast_id', 'Recipients', copy=False)

    recipient_count = fields.Integer('Recipients Count', compute='_compute_statistics')
    queued_count = fields.Integer('Queued', compute='_compute_statistics')
    sent_count = fields.Integer('Sent', compute='_compute_statistics')
    delivered_count = fields.Integer('Delivered', compute='_compute_statistics')
    read_count = fields.Integer('Read', compute='_compute_statistics',
                                help="Customers may hide from WhatsApp that they read a message.")
    replied_count = fields.Integer('Replied', compute='_compute_statistics')
    optout_count = fields.Integer('Opted Out', compute='_compute_statistics')
    failed_count = fields.Integer('Failed', compute='_compute_statistics')
    uncertain_count = fields.Integer('May Have Gone Out', compute='_compute_statistics')
    skipped_count = fields.Integer('Left Out', compute='_compute_statistics')
    delivered_rate = fields.Float('Delivered %', compute='_compute_statistics')
    read_rate = fields.Float('Read %', compute='_compute_statistics')
    replied_rate = fields.Float('Replied %', compute='_compute_statistics')

    # ------------------------------------------------------------
    # COMPUTE
    # ------------------------------------------------------------

    @api.depends('account_id.provider')
    def _compute_account_problem(self):
        for broadcast in self:
            broadcast.account_problem = broadcast.account_id._om_broadcast_provider_problem() \
                if broadcast.account_id else False

    @api.depends('state', 'account_id.om_broadcast_held', 'account_id.om_broadcast_hold_reason',
                 'account_id.om_broadcast_hold_until')
    def _compute_waiting_reason(self):
        for broadcast in self:
            broadcast.waiting_reason = broadcast.account_id._om_broadcast_hold_message() \
                if broadcast.state in ('scheduled', 'running') else False

    @api.depends('list_ids', 'use_filter', 'domain')
    def _compute_preview_partner_id(self):
        for broadcast in self:
            if not broadcast.preview_partner_id:
                broadcast.preview_partner_id = broadcast.list_ids.partner_ids[:1]._origin \
                    or self.env['res.partner'].search(broadcast._get_filter(), limit=1)

    @api.depends('template_id', 'preview_partner_id', 'contact_language')
    def _compute_preview(self):
        for broadcast in self:
            partner = broadcast.preview_partner_id._origin
            template = broadcast._get_template(partner) if broadcast.template_id else False
            broadcast.preview = template.with_context(
                om_broadcast_preview_partner=partner.id)._om_whatsapp_preview_html() if template else False

    @api.depends('list_ids.partner_ids', 'use_filter', 'domain')
    def _compute_contact_count(self):
        for broadcast in self:
            broadcast.contact_count = self.env['res.partner'].search_count(broadcast._get_contact_domain())

    def _compute_statistics(self):
        Recipient = self.env['om.whatsapp.broadcast.recipient']
        domain = [('broadcast_id', 'in', self.ids)]
        states, replied, optout, uncertain = {}, {}, {}, {}
        for broadcast, state, count in Recipient._read_group(domain, ['broadcast_id', 'state'], ['__count']):
            states.setdefault(broadcast.id, {})[state] = count
        for counts, name in ((replied, 'reply_date'), (optout, 'optout_date'), (uncertain, 'uncertain')):
            groups = Recipient._read_group([*domain, (name, '!=', False)], ['broadcast_id'], ['__count'])
            counts.update({broadcast.id: count for broadcast, count in groups})
        for broadcast in self:
            count = states.get(broadcast._origin.id, {})
            read = count.get('read', 0)
            delivered = read + count.get('delivered', 0)
            sent = delivered + count.get('sent', 0)
            broadcast.recipient_count = sum(count.values())
            broadcast.queued_count = count.get('queued', 0) + count.get('sending', 0)
            broadcast.sent_count = sent
            broadcast.delivered_count = delivered
            broadcast.read_count = read
            broadcast.failed_count = count.get('failed', 0)
            broadcast.skipped_count = count.get('skipped', 0)
            broadcast.replied_count = replied.get(broadcast._origin.id, 0)
            broadcast.optout_count = optout.get(broadcast._origin.id, 0)
            broadcast.uncertain_count = uncertain.get(broadcast._origin.id, 0)
            broadcast.delivered_rate = delivered / sent if sent else 0
            broadcast.read_rate = read / sent if sent else 0
            broadcast.replied_rate = broadcast.replied_count / sent if sent else 0

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    @api.constrains('account_id')
    def _check_account(self):
        for broadcast in self:
            if problem := broadcast.account_id._om_broadcast_provider_problem():
                raise ValidationError(problem)

    @api.constrains('use_filter', 'domain')
    def _check_domain(self):
        for broadcast in self:
            try:
                self.env['res.partner'].search(broadcast._get_filter(), limit=1)
            except Exception as error:
                raise ValidationError(
                    self.env._("The filter on contacts is not valid: %(error)s", error=error)) from error

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_system_fields(vals, defaults={'state': 'draft'})
        return super().create(vals_list)

    def write(self, vals):
        self._check_system_fields(vals)
        if not self.env.su and CONTENT_FIELDS & set(vals) and any(b.state != 'draft' for b in self):
            raise UserError(self.env._("A broadcast that was launched keeps its account, template and recipients: "
                                       "duplicate it to send another one."))
        return super().write(vals)

    def _check_system_fields(self, vals, defaults=None):
        if not self.env.su and any(vals[name] and vals[name] != (defaults or {}).get(name)
                                   or (defaults is None) for name in SYSTEM_FIELDS & set(vals)):
            raise AccessError(self.env._("The progress of a broadcast is changed by its buttons only."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_launched(self):
        if any(broadcast.state not in ('draft', 'canceled') or broadcast.prepared_date for broadcast in self):
            raise UserError(self.env._("A broadcast that was sent is kept, with what each contact got."))

    # ------------------------------------------------------------
    # RECIPIENTS
    # ------------------------------------------------------------

    def _get_filter(self):
        self.ensure_one()
        return Domain(literal_eval(self.domain or '[]')) if self.use_filter else Domain.FALSE

    def _get_contact_domain(self):
        self.ensure_one()
        in_lists = Domain('id', 'in', self.list_ids.partner_ids._origin.ids)
        return in_lists | self._get_filter()

    def _get_recipient_values(self):
        """ The contacts of the broadcast as the current user sees them, each
        with their number, or why they are left out. """
        self.ensure_one()
        partners = self.env['res.partner'].search_fetch(
            self._get_contact_domain(), ['name', 'phone', 'phone_sanitized', 'om_whatsapp_optin_date'], order='id')
        numbers = {partner: self.account_id._om_social_clean_address(partner.phone_sanitized)
                   for partner in partners if partner.phone_sanitized}
        blacklist = self.account_id._om_broadcast_opted_out(list(numbers.values()))
        seen, values = set(), []
        for partner in partners:
            number = numbers.get(partner)
            if not number:
                reason = 'invalid' if (partner.phone or '').strip() else 'no_number'
            elif number in blacklist:
                reason = 'optout'
            elif number in seen:
                reason = 'duplicate'
            else:
                reason = False
                seen.add(number)
            values.append({
                'broadcast_id': self.id,
                'account_id': self.account_id.id,
                'partner_id': partner.id,
                'partner_name': partner.name or partner.display_name,
                'number': number or partner.phone,
                'state': 'skipped' if reason else 'queued',
                'skip_reason': reason,
            })
        return values, partners

    def _get_template(self, partner):
        """ The template in the language of ``partner`` when Meta approved it
        there, else the one of the broadcast. """
        self.ensure_one()
        if not self.contact_language or not partner.lang:
            return self.template_id
        translations = {
            template.meta_language: template for template in self._get_translations()}
        language = partner.lang.partition('@')[0]
        short = language.partition('_')[0]
        if self.template_id.meta_language in (language, short):
            return self.template_id
        return translations.get(language) or translations.get(short) or (
            self.template_id if (self.template_id.meta_language or '').partition('_')[0] == short else None) or next(
            (template for code, template in sorted(translations.items()) if code.partition('_')[0] == short),
            self.template_id)

    def _get_translations(self):
        main = self.template_id
        return self.env['om.whatsapp.template'].search([
            ('account_id', '=', self.account_id.id), ('meta_name', '=', main.meta_name), ('meta_language', '!=', False),
            ('meta_status', '=', 'APPROVED'), ('id', '!=', main.id),
        ]).filtered(lambda template: not template._om_broadcast_problem(self.account_id))

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def _check_launch(self):
        """ Everything a user can still mend before the first message. """
        self.ensure_one()
        account = self.account_id
        if problem := account._om_broadcast_provider_problem():
            raise UserError(problem)
        account._om_social_check_user()
        if account.meta_state == 'draft' or not account.meta_phone_number_id:
            raise UserError(self.env._("%(account)s is not connected to Meta.", account=account.name))
        if problem := self.template_id._om_broadcast_problem(account):
            raise UserError(problem)

    def action_open_launch(self):
        self.ensure_one()
        self._check_launch()
        if not self.contact_count:
            raise UserError(self.env._("Choose the contacts first: a list, or a filter."))
        return self._open_wizard('om.whatsapp.broadcast.launch', self.env._("Send the Broadcast"))

    def action_open_test(self):
        self.ensure_one()
        self._check_launch()
        return self._open_wizard('om.whatsapp.broadcast.test', self.env._("Send a Test"))

    def _open_wizard(self, model, name):
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'views': [(False, 'form')],
            'target': 'new', 'context': {'default_broadcast_id': self.id},
        }

    def _launch(self, date=False):
        """ Hand the broadcast to the scheduled action, now or at ``date``. """
        self.ensure_one()
        self.check_access('write')
        if self.state != 'draft':
            raise UserError(self.env._("This broadcast was launched already."))
        self._check_launch()
        now = fields.Datetime.now()
        date = max(date or now, now)
        self.sudo().write({'state': 'scheduled', 'schedule_date': date, 'launch_user_id': self.env.uid,
                           'pause_reason': False})
        self._trigger_cron(date)

    @api.model
    def _trigger_cron(self, date=None):
        self.env.ref('om_whatsapp_broadcast.ir_cron_send_broadcasts').sudo()._trigger(at=date)

    def action_draft(self):
        """ Back to draft, to change it: nothing has been sent. """
        self.check_access('write')
        if any(b.prepared_date or b.state not in LOCKED_STATES for b in self):
            raise UserError(self.env._("Only a broadcast that has not started goes back to draft."))
        self.sudo().write({'state': 'draft', 'schedule_date': False, 'launch_user_id': False, 'pause_reason': False})

    def action_pause(self):
        self.check_access('write')
        if any(b.state not in ('scheduled', 'running') for b in self):
            raise UserError(self.env._("Only a broadcast being sent, or scheduled, can be paused."))
        self._pause(self.env._("Paused by %(user)s.", user=self.env.user.name))

    def action_resume(self):
        self.check_access('write')
        for broadcast in self:
            if broadcast.state != 'paused':
                raise UserError(self.env._("Only a paused broadcast can be resumed."))
            broadcast._check_launch()
            broadcast.sudo().write({'state': 'running' if broadcast.prepared_date else 'scheduled',
                                    'pause_reason': False, 'resume_date': fields.Datetime.now()})
            self._trigger_cron(None if broadcast.prepared_date else broadcast.schedule_date)

    def action_cancel(self):
        """ The messages not sent yet never go. """
        self.check_access('write')
        if any(b.state not in LOCKED_STATES for b in self):
            raise UserError(self.env._("This broadcast is not being sent."))
        self.sudo().recipient_ids.filtered(lambda r: r.state == 'queued').write({'state': 'canceled'})
        self.sudo().write({'state': 'canceled', 'done_date': fields.Datetime.now(), 'pause_reason': False})

    def action_retry_failed(self):
        self.ensure_one()
        return self.recipient_ids.action_retry()

    def action_resume_account(self):
        self.ensure_one()
        return self.account_id.action_om_broadcast_resume()

    def action_view_recipients(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'om_whatsapp_broadcast.om_whatsapp_broadcast_recipient_action')
        action['domain'] = [('broadcast_id', '=', self.id)]
        kind = self.env.context.get('recipient_filter')
        action['context'] = {f'search_default_{kind}': 1} if kind else {}
        return action

    def _pause(self, reason):
        self.sudo().write({'state': 'paused', 'pause_reason': reason})

    # ------------------------------------------------------------
    # SENDING: the scheduled action
    # ------------------------------------------------------------

    @api.model
    def _cron_send(self):
        """ Start the broadcasts that are due, then send their messages, the
        accounts taking turns, as long as the scheduled action may run. """
        self = self.sudo()  # noqa: PLW0642
        Account = self.env['om.social.account']
        Account._om_broadcast_step(self.env['om.whatsapp.broadcast.recipient']._recover_interrupted)
        for broadcast in self.search([('state', '=', 'scheduled'), ('schedule_date', '<=', fields.Datetime.now())]):
            Account._om_broadcast_step(broadcast._prepare)
        accounts = list(self.search([('state', '=', 'running')]).account_id)
        pace = {}
        while accounts:
            for account in list(accounts):
                more, time_left = account._om_broadcast_send_next(pace)
                if not more:
                    accounts.remove(account)
                if not time_left:
                    # the scheduled action starts again at once
                    return
        Account._om_broadcast_step(self._finish, remaining=0)

    def _prepare(self):
        """ Make the recipients, once: the contacts are the ones of this
        moment, as the user who launched the broadcast sees them. """
        self.ensure_one()
        if not self.try_lock_for_update():
            return
        self.invalidate_recordset()
        if self.state != 'scheduled' or self.prepared_date:
            return
        try:
            with self.env.cr.savepoint():
                broadcast = self.with_user(self.launch_user_id).with_context(
                    allowed_company_ids=self.company_id.ids).with_company(self.company_id)
                broadcast.check_access('write')
                broadcast._check_launch()
                values, _partners = broadcast._get_recipient_values()
                self.env['om.whatsapp.broadcast.recipient'].sudo().create(values)
        except UserError as error:
            self._pause(str(error))
            return
        self.account_id._om_broadcast_refresh_limit()
        self.sudo().write({'state': 'running', 'prepared_date': fields.Datetime.now()})

    @api.model
    def _finish(self):
        for broadcast in self.search([('state', '=', 'running')]):
            if not self.env['om.whatsapp.broadcast.recipient'].search_count(
                    [('broadcast_id', '=', broadcast.id), ('state', 'in', ('queued', 'sending'))], limit=1):
                broadcast.write({'state': 'done', 'done_date': fields.Datetime.now()})

    def _check_failures(self):
        """ Message after message refused: something is wrong with all of
        them, so a person looks before the rest is spent. """
        self.ensure_one()
        last = self.env['om.whatsapp.broadcast.recipient'].search(
            [('broadcast_id', '=', self.id), ('state', '!=', 'sending'),
             ('send_date', '>=', self.resume_date or self.prepared_date)],
            order='send_date desc, id desc', limit=FAILURES_IN_A_ROW)
        if self.state == 'running' and len(last) == FAILURES_IN_A_ROW and set(last.mapped('state')) == {'failed'}:
            self._pause(self.env._("%(count)s messages in a row failed. The last one: %(reason)s",
                                   count=FAILURES_IN_A_ROW, reason=last[0].failure_reason))

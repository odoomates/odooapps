import logging
import random
import time

from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.fields import Domain
from odoo.http import request
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import email_normalize_all

_logger = logging.getLogger(__name__)

ATTEMPTS = 8
# what waits for the end of the transaction
QUEUE = 'om_crm_response'
# what changes the target of a lead, or stops its clock
SYNC_FIELDS = {
    'active', 'stage_id', 'probability', 'team_id', 'user_id', 'company_id', 'partner_id', 'tag_ids', 'source_id',
    'priority',
}


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    om_response_ids = fields.One2many('om.crm.response', 'lead_id', string='Reply Times', copy=False)
    om_response_state = fields.Selection([
        ('waiting', 'To Answer'),
        ('soon', 'Answer Soon'),
        ('late', 'Late'),
        ('paused', 'Paused'),
    ], string='Reply Time', compute='_compute_om_response', search='_search_om_response_state')
    om_response_due = fields.Datetime('Answer Due', compute='_compute_om_response')

    @api.depends('om_response_ids.state', 'om_response_ids.due_date', 'om_response_ids.warn_date',
                 'om_response_ids.late')
    def _compute_om_response(self):
        self._om_response_run()
        now = fields.Datetime.now()
        responses = self.env['om.crm.response'].sudo().search(
            [('lead_id', 'in', self.ids), ('state', 'in', ('waiting', 'paused')), ('rule_id', '!=', False)],
            order='start_date desc, id desc')
        # the oldest of a lead comes last, and stays
        by_lead = {response.lead_id.id: response for response in responses}
        for lead in self:
            response = by_lead.get(lead._origin.id)
            lead.om_response_due = response.due_date if response else False
            if not response:
                lead.om_response_state = False
            elif response.state == 'paused':
                lead.om_response_state = 'paused'
            elif response.late or (response.due_date and response.due_date <= now):
                lead.om_response_state = 'late'
            elif response.warn_date and response.warn_date <= now:
                lead.om_response_state = 'soon'
            else:
                lead.om_response_state = 'waiting'

    def _search_om_response_state(self, operator, value):
        if operator != 'in':
            return NotImplemented
        self._om_response_run()
        now = fields.Datetime.now()
        waiting = Domain('rule_id', '!=', False) & Domain('state', '=', 'waiting')
        late = waiting & (Domain('late', '=', True) | Domain('due_date', '<=', now))
        soon = waiting & ~late & Domain('warn_date', '<=', now)
        domains = {
            'late': late, 'soon': soon, 'waiting': waiting & ~late & ~soon,
            'paused': Domain('rule_id', '!=', False) & Domain('state', '=', 'paused'),
        }
        result = Domain.OR([Domain('om_response_ids', 'any', domains[name]) for name in value if name in domains])
        if False in value:
            result |= ~Domain('om_response_ids', 'any', Domain.OR(domains.values()))
        return result

    # ------------------------------------------------------------
    # WHEN THE CLOCK STARTS, STOPS AND CHANGES
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        if not self.env.context.get('import_file'):
            leads._om_response_start('first', hand_made=not self.env.su)
        return leads

    def write(self, vals):
        result = super().write(vals)
        if SYNC_FIELDS & set(vals) and self.env['om.crm.response.rule']._get_rules():
            self._om_response_later('_om_response_sync')
        return result

    def _om_response_later(self, method, *args):
        """ Call ``method(date, *args)`` on these leads, once for all of
        them, before the transaction is saved or when their reply time is
        read. ``date`` is now. """
        data, date = self.env.cr.precommit.data, fields.Datetime.now()
        queue = data.get(QUEUE)
        if queue is None:
            queue = data[QUEUE] = []
            self.env.cr.precommit.add(self.env['crm.lead'].sudo()._om_response_run)
        if queue and queue[-1][0] == method and queue[-1][2:] == (date, args):
            queue[-1][1].update(self.ids)
        else:
            queue.append((method, set(self.ids), date, args))

    @api.model
    def _om_response_run(self):
        """ Do what waits. Outside a request, which runs again by itself,
        what is being saved (an email received, a scheduled action) is never
        lost because somebody changed the same lead at this moment: the reply
        times follow right after it. """
        queue = self.env.cr.precommit.data.pop(QUEUE, None)
        if not queue:
            return
        Response = self.env['om.crm.response'].sudo()
        if request:
            self.sudo()._om_response_apply(queue)
            return
        Response.flush_model()
        try:
            with self.env.cr.savepoint(flush=False):
                self.sudo()._om_response_apply(queue)
                Response.flush_model()
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            Response.invalidate_model(flush=False)
            registry = self.env.registry

            @self.env.cr.postcommit.add
            def again():
                for attempt in range(1, ATTEMPTS + 1):
                    try:
                        with registry.cursor() as cr:
                            api.Environment(cr, SUPERUSER_ID, {})['crm.lead']._om_response_apply(queue)
                        return
                    except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                        time.sleep(random.uniform(0, attempt / 5))
                _logger.warning("These reply times could not be updated: %s", queue)

    @api.model
    def _om_response_apply(self, queue):
        for method, ids, date, args in queue:
            getattr(self.browse(sorted(ids)), method)(date, *args)

    def _om_response_is_open(self):
        self.ensure_one()
        return self.active and self.won_status not in ('won', 'lost')

    def _om_response_start(self, kind, hand_made=False):
        """ The customers of these leads wait for an answer from now on. Only
        adds lines: an email received at the same moment as another change is
        never refused by the database. """
        rules = self.env['om.crm.response.rule']._get_rules()
        if not rules:
            return
        now, memo, values = fields.Datetime.now(), {}, []
        Response = self.env['om.crm.response'].sudo()
        for lead in self.sudo():
            if not lead._om_response_is_open():
                continue
            rule = rules._find(lead, hand_made=hand_made)
            paused = lead.stage_id in rule.pause_stage_ids
            clock = Response._clock_values(rule, lead, kind, now, memo=memo)
            if kind == 'next' and not clock['rule_id']:
                continue
            if paused:
                clock = dict(clock, due_date=False, warn_date=False)
            values.append({
                'lead_id': lead.id, 'kind': kind, 'hand_made': hand_made, 'start_date': now,
                'clock_start': False if paused else now, 'state': 'paused' if paused else 'waiting',
                'team_id': lead.team_id.id, 'user_id': lead.user_id.id, 'company_id': lead.company_id.id, **clock,
            })
        Response.create(values)

    def _om_response_waiting(self):
        """ The answer each lead waits for, {lead: the oldest}. Two messages
        of a customer at the same moment may have made two: one answer is
        enough. """
        responses = self.env['om.crm.response'].sudo().search(
            [('lead_id', 'in', self.ids), ('state', '!=', 'answered')], order='start_date, id')
        oldest = {}
        for response in responses.sorted(lambda r: not r.rule_id):
            oldest.setdefault(response.lead_id, response)
        (responses - self.env['om.crm.response'].union(oldest.values())).unlink()
        return oldest

    def _om_response_sync(self, now):
        """ The leads changed: another target, a stage that pauses, the end. """
        rules, memo = self.env['om.crm.response.rule']._get_rules(), {}
        waiting = self._om_response_waiting()
        for lead, response in waiting.items():
            rule = rules._find(lead, hand_made=response.hand_made)
            if not lead._om_response_is_open():
                state = 'closed'
            else:
                state = 'paused' if lead.stage_id in rule.pause_stage_ids else 'waiting'
            values = {'state': state, 'team_id': lead.team_id.id, 'user_id': lead.user_id.id,
                      'company_id': lead.company_id.id}
            clock_start, used = response.clock_start, response.used_hours
            if state == 'waiting':
                clock_start = clock_start or now
            elif clock_start:
                used = response._hours_until(now)
                values['late'] = response.late or bool(response.due_date and response.due_date < now)
                clock_start = False
            clock = response._clock_values(rule, lead, response.kind, clock_start or now, used, memo=memo)
            if state != 'waiting':
                clock = dict(clock, due_date=False, warn_date=False)
            else:
                # another target may give more time, or less
                values['late'] = bool(clock['due_date'] and clock['due_date'] <= now)
            values.update(clock, clock_start=clock_start, used_hours=used)
            changed = {
                name: value for name, value in values.items()
                if (response[name].id if isinstance(response[name], models.BaseModel) else response[name]) != value}
            if changed:
                response.write(changed)

    def _om_response_customer_wrote(self):
        """ A message of the customer waits for an answer, unless an earlier
        one does already. """
        self._om_response_run()
        waiting = self.env['om.crm.response'].sudo().search(
            [('lead_id', 'in', self.ids), ('state', 'in', ('waiting', 'paused')),
             ('rule_id', '!=', False)]).lead_id
        (self - waiting)._om_response_start('next')

    def _om_response_answered(self, date, kind, user):
        """ ``user`` answered the customers of these leads by ``kind``. """
        for lead, response in self._om_response_waiting().items():
            if response.state == 'closed' and not lead._om_response_is_open():
                continue
            response._answered(date, kind, user)

    # ------------------------------------------------------------
    # MESSAGES
    # ------------------------------------------------------------

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        lead = super().message_new(msg_dict, custom_values=custom_values)
        # the email that makes a lead is the one the first answer is for
        return lead.with_context(om_response_new_lead=True)

    def _message_post_after_hook(self, message):
        result = super()._message_post_after_hook(message)
        if message.message_type in ('email', 'comment') and not self.env.context.get('om_response_new_lead') \
                and not self.env.context.get('om_response_automatic') \
                and not self._om_response_is_colleague(message.author_id):
            self._om_response_customer_wrote()
        return result

    def _notify_thread(self, message, **kwargs):
        scheduled = self._is_notification_scheduled(kwargs.get('scheduled_date'))
        recipients = super()._notify_thread(message, **kwargs)
        if len(self) == 1 and not scheduled and message.message_type in ('comment', 'email') \
                and not self.env.context.get('om_response_automatic'):
            user = self._om_response_internal_user(message.author_id)
            if user and self._om_response_reaches_customer(message, recipients):
                self._om_response_later('_om_response_answered', 'email', user)
        return recipients

    @api.model
    def _om_response_internal_user(self, partner):
        """ The user ``partner`` is, when they work here; OdooBot does not. """
        return partner.sudo().user_ids.filtered(lambda user: not user.share and user.active)[:1]

    @api.model
    def _om_response_is_colleague(self, partner):
        """ Whether ``partner`` is of the company: OdooBot and the people who
        left too. """
        return any(not user.share for user in partner.sudo().with_context(active_test=False).user_ids)

    def _om_response_reaches_customer(self, message, recipients):
        """ Whether the customer is among the people ``message`` goes to: not
        an internal note, nor a message to colleagues. """
        self.ensure_one()
        lead, message = self.sudo(), message.sudo()
        customer = lead.partner_id
        family = customer.commercial_partner_id
        emails = {email for email in (lead.email_normalized, customer.email_normalized) if email}
        # a user who answers from their own mailbox wrote to the customer directly
        if emails & set(email_normalize_all(f"{message.incoming_email_to or ''}, {message.incoming_email_cc or ''}")):
            return True
        outside = [recipient for recipient in recipients or [] if recipient['share'] and recipient['notif'] == 'email']
        if not emails and not customer:
            return bool(outside)
        partners = self.env['res.partner'].sudo().browse([recipient['id'] for recipient in outside if recipient['id']])
        return any(recipient['email_normalized'] in emails for recipient in outside) \
            or any(partner == customer or (family and partner.commercial_partner_id == family) for partner in partners)

    # ------------------------------------------------------------
    # MERGE
    # ------------------------------------------------------------

    def _merge_dependences(self, opportunities):
        result = super()._merge_dependences(opportunities)
        self.env['om.crm.response'].sudo().search([('lead_id', 'in', opportunities.ids)]).write({'lead_id': self.id})
        return result

    def _merge_opportunity(self, user_id=False, team_id=False, auto_unlink=True, max_length=5):
        lead = super()._merge_opportunity(
            user_id=user_id, team_id=team_id, auto_unlink=auto_unlink, max_length=max_length)
        lead._om_response_later('_om_response_sync')
        return lead

    # ------------------------------------------------------------
    # NOTICES
    # ------------------------------------------------------------

    def _om_response_customer_name(self):
        self.ensure_one()
        return self.partner_id.name or self.contact_name or self.partner_name or self.email_from or self.name

    def _om_response_notify(self, notice, user, title, text):
        self.ensure_one()
        if notice == 'activity':
            self.activity_schedule('mail.mail_activity_data_todo', summary=title, note=text, user_id=user.id)
        else:
            self.message_notify(
                partner_ids=user.partner_id.ids, subject=title, body=Markup('<p>%s</p>') % text,
                author_id=self.env.ref('base.partner_root').id, email_layout_xmlid='mail.mail_notification_light')

    def action_om_response_view(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_crm_response.om_crm_response_action_report')
        action.update(domain=[('lead_id', '=', self.id)], context={}, views=[(False, 'list')], view_mode='list')
        return action

import logging

from odoo import api, fields, models
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import format_datetime

from ..tools import add_hours, count_hours

_logger = logging.getLogger(__name__)

ANSWERS = [('email', 'Email'), ('call', 'Call'), ('meeting', 'Meeting')]


class OmCrmResponse(models.Model):
    """ One answer a customer waits, or waited, for: the first one of a lead,
    or the one to a later message. The working hours used are kept each time
    the clock stops, so that a pause or another target never loses them. """
    _name = 'om.crm.response'
    _description = 'Lead Reply Time'
    _order = 'due_date, id'
    _rec_name = 'lead_id'

    lead_id = fields.Many2one('crm.lead', required=True, ondelete='cascade', index=True, readonly=True)
    kind = fields.Selection(
        [('first', 'First Answer'), ('next', 'Next Answer')], string='Answer', required=True, default='first',
        readonly=True)
    hand_made = fields.Boolean('Entered by Hand', readonly=True)
    rule_id = fields.Many2one(
        'om.crm.response.rule', string='Target', ondelete='set null', index='btree_not_null', readonly=True)
    team_id = fields.Many2one('crm.team', string='Sales Team', ondelete='set null', index=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Salesperson', ondelete='set null', index=True, readonly=True)
    company_id = fields.Many2one('res.company', ondelete='cascade', index=True, readonly=True)
    state = fields.Selection([
        ('waiting', 'Waiting'),
        ('paused', 'Paused'),
        ('closed', 'Closed Without Answer'),
        ('answered', 'Answered'),
    ], required=True, default='waiting', index=True, readonly=True)
    start_date = fields.Datetime('Waiting Since', required=True, readonly=True)
    clock_start = fields.Datetime(readonly=True, help="Since when the clock runs, after the last pause.")
    used_hours = fields.Float(readonly=True, help="Working hours used before the last pause.")
    due_date = fields.Datetime('Answer Due', index=True, readonly=True)
    warn_date = fields.Datetime('Warning On', index=True, readonly=True)
    warned = fields.Boolean('Salesperson Told', readonly=True)
    escalated = fields.Boolean('Team Leader Told', readonly=True)
    late = fields.Boolean(readonly=True, index=True)
    answer_date = fields.Datetime('Answered On', readonly=True, index=True)
    answer_kind = fields.Selection(ANSWERS, string='Answered By', readonly=True)
    answer_user_id = fields.Many2one(
        'res.users', string='Answered by User', ondelete='set null', index='btree_not_null', readonly=True)
    answer_hours = fields.Float(
        'Reply Time (Hours)', aggregator='avg', readonly=True, help="Working hours the customer waited.")
    on_time = fields.Float(
        'On Time (%)', aggregator='avg', readonly=True, help="100 when the answer came in time, 0 when it was late.")

    _waiting_idx = models.Index("(lead_id) WHERE state != 'answered'")

    # ------------------------------------------------------------
    # THE CLOCK
    # ------------------------------------------------------------

    def _target_hours(self, rule):
        self.ensure_one()
        return rule.next_hours if self.kind == 'next' else rule.first_hours

    @api.model
    def _clock_values(self, rule, lead, kind, clock_start, used=0.0, memo=None):
        """ When the answer is due and when to warn, for a clock that runs
        since ``clock_start`` with ``used`` hours behind it. ``memo`` keeps
        them for the many leads of one import or one change. """
        hours = rule.next_hours if kind == 'next' else rule.first_hours
        if not rule or not hours:
            return {'rule_id': False, 'due_date': False, 'warn_date': False}
        calendar, tz = lead.team_id._om_response_calendar(lead.company_id)
        memo = {} if memo is None else memo
        key = (rule.id, kind, calendar.id, tz, clock_start, used)
        if key not in memo:
            left = max(hours - used, 0.0)
            due = add_hours(calendar, tz, clock_start, left)
            warn = False
            if due and rule.warn_hours and rule.warn_notice != 'none' and rule.warn_hours < hours:
                warn = add_hours(calendar, tz, clock_start, max(left - rule.warn_hours, 0.0))
            memo[key] = {'rule_id': rule.id, 'due_date': due, 'warn_date': warn}
        return memo[key]

    def _hours_until(self, date):
        """ The working hours used until ``date``. """
        self.ensure_one()
        if not self.clock_start:
            return self.used_hours
        calendar, tz = self.lead_id.team_id._om_response_calendar(self.lead_id.company_id)
        return self.used_hours + count_hours(calendar, tz, self.clock_start, date)

    def _answered(self, date, kind, user):
        """ The customer got their answer. """
        for response in self:
            late = response.late or bool(response.due_date and date > response.due_date)
            response.write({
                'state': 'answered', 'answer_date': date, 'answer_kind': kind, 'answer_user_id': user.id,
                'answer_hours': response._hours_until(date), 'late': late, 'on_time': 0.0 if late else 100.0,
                'user_id': response.lead_id.user_id.id or user.id, 'clock_start': False, 'warn_date': False,
            })

    # ------------------------------------------------------------
    # WARNINGS
    # ------------------------------------------------------------

    @api.model
    def _cron_notify(self, limit=500):
        """ Tell the salespeople before the limit, and the team leaders after
        it, once each: marked and told in the same transaction. """
        now = fields.Datetime.now()
        domain = [
            ('state', '=', 'waiting'), ('rule_id', '!=', False),
            '|', '&', ('escalated', '=', False), ('due_date', '<=', now),
            '&', '&', ('warned', '=', False), ('warn_date', '<=', now), ('due_date', '>', now),
        ]
        Cron = self.env['ir.cron']
        Cron._commit_progress(remaining=self.search_count(domain))
        responses = self.search(domain, limit=limit)
        for response in responses:
            try:
                with self.env.cr.savepoint():
                    # told meanwhile by another run, or answered
                    if response.try_lock_for_update():
                        response.invalidate_recordset()
                        if response.filtered_domain(domain):
                            response._notify(now)
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                # answered at this very moment: the next run sees it
                _logger.info("The reply time %s changed while telling about it", response.id)
            if not Cron._commit_progress(1):
                break
        if len(responses) == limit:
            self.env.ref('om_crm_response.ir_cron_notify')._trigger()

    def _notify(self, now):
        self.ensure_one()
        lead, rule = self.lead_id, self.rule_id
        leader, late = lead.team_id.user_id, self.due_date <= now
        self.write({'warned': True, **({'escalated': True, 'late': True} if late else {})})
        # refused here when somebody answers now: before anybody is told
        self.env.flush_all()
        user = (leader or lead.user_id) if late else (lead.user_id or leader)
        notice = rule.late_notice if late else rule.warn_notice
        if not user or notice == 'none':
            return
        self = self.with_context(lang=user.lang)
        values = {
            'lead': lead.name, 'customer': lead._om_response_customer_name(),
            'user': lead.user_id.name or self.env._("nobody"),
            'since': self._local_date(self.start_date, user), 'due': self._local_date(self.due_date, user),
        }
        if late:
            title = self.env._("Late answer: %(lead)s", **values)
            text = self.env._(
                "%(customer)s waits for an answer since %(since)s. It was due on %(due)s. Salesperson: %(user)s.",
                **values)
        else:
            title = self.env._("Answer soon: %(lead)s", **values)
            text = self.env._("%(customer)s waits for an answer since %(since)s. It is due on %(due)s.", **values)
        lead._om_response_notify(notice, user, title, text)

    def _local_date(self, date, user):
        """ ``date`` as ``user`` reads it, in their timezone. """
        _calendar, tz = self.lead_id.team_id._om_response_calendar(self.lead_id.company_id)
        return format_datetime(self.with_context(lang=user.lang).env, date, tz=user.tz or tz, dt_format='short')

    def action_open_lead(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'crm.lead', 'res_id': self.lead_id.id,
                'views': [(False, 'form')]}

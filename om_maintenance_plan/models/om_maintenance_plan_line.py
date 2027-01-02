import logging
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta

import psycopg2
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.tools import float_compare, float_round

_logger = logging.getLogger(__name__)

CLOSED_STATES = ('done', 'cancelled')


class OmMaintenancePlanLine(models.Model):
    _name = 'om.maintenance.plan.line'
    _description = 'Preventive Maintenance Schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date, id'

    plan_id = fields.Many2one('om.maintenance.plan', required=True, index=True, ondelete='cascade',
                              readonly=True)
    equipment_id = fields.Many2one('maintenance.equipment', required=True, index=True,
                                   ondelete='cascade', readonly=True)
    category_id = fields.Many2one(related='equipment_id.category_id', store=True)
    company_id = fields.Many2one('res.company', compute='_compute_company_id', store=True)
    user_id = fields.Many2one(related='plan_id.user_id', store=True)
    active = fields.Boolean(default=True, readonly=True)
    paused = fields.Boolean(tracking=True, help="No warning and no request for this equipment.")
    trigger_mode = fields.Selection(related='plan_id.trigger_mode')

    init_date = fields.Date(string="Last Done Before", tracking=True,
                            help="Date of the last maintenance before this plan was used, if any.")
    counter_id = fields.Many2one('om.maintenance.counter', readonly=True, index='btree_not_null',
                                 ondelete='restrict')
    counter_unit = fields.Char(related='counter_id.unit')
    counter_total = fields.Float(related='counter_id.total', string="Total Use")
    init_counter = fields.Float(string="Counted From", digits=(16, 2), tracking=True, aggregator=None,
                                help="Total use at the last maintenance before this plan was used. Set by the first "
                                     "reading, change it if the maintenance was done earlier.")
    init_counter_set = fields.Boolean(readonly=True)
    init_reading_id = fields.Many2one('om.maintenance.counter.reading', string="Counted From Reading", readonly=True,
                                      index='btree_not_null', ondelete='set null',
                                      help="Reading that set Counted From: a correction of it corrects that too.")

    last_date = fields.Date(string="Last Done", readonly=True)
    last_counter = fields.Float(string="Last Done At", digits=(16, 2), readonly=True, aggregator=None)
    next_date = fields.Date(readonly=True)
    next_counter = fields.Float(digits=(16, 2), readonly=True, aggregator=None)
    due_date = fields.Date(readonly=True, index=True)
    due_trigger = fields.Selection([('date', "Date"), ('counter', "Counter")], string="Due By", readonly=True)
    due_is_estimate = fields.Boolean(string="Estimated", readonly=True,
                                     help="The due date is estimated from the average use of the counter.")
    warn_date = fields.Date(string="Warn From", readonly=True)
    create_date_planned = fields.Date(string="Request From", readonly=True)
    warned = fields.Boolean(readonly=True)
    checked_on = fields.Date(readonly=True)
    open_request_id = fields.Many2one('maintenance.request', readonly=True,
                                      ondelete='set null', index='btree_not_null')
    request_ids = fields.One2many('maintenance.request', 'plan_line_id', string="Requests")
    request_count = fields.Integer(compute='_compute_request_count')
    status = fields.Selection([
        ('paused', "Paused"),
        ('unknown', "No Date Yet"),
        ('ok', "On Schedule"),
        ('soon', "Due Soon"),
        ('overdue', "Overdue"),
    ], compute='_compute_status')

    _plan_equipment_unique = models.Constraint(
        'unique(plan_id, equipment_id)',
        'This equipment is already in the plan.',
    )

    @api.depends('plan_id', 'equipment_id')
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.plan_id.name or ''} - {line.equipment_id.display_name or ''}"

    @api.depends('plan_id.company_id', 'equipment_id.company_id')
    def _compute_company_id(self):
        for line in self:
            line.company_id = line.equipment_id.company_id or line.plan_id.company_id

    def _compute_request_count(self):
        counts = dict(self.env['maintenance.request']._read_group(
            [('plan_line_id', 'in', self.ids)], ['plan_line_id'], ['__count']))
        for line in self:
            line.request_count = counts.get(line, 0)

    @api.depends('paused', 'due_date', 'warn_date')
    def _compute_status(self):
        for line in self:
            today = line._today()
            if line.paused:
                line.status = 'paused'
            elif not line.due_date:
                line.status = 'unknown'
            elif line.due_date < today:
                line.status = 'overdue'
            elif line.warn_date and line.warn_date <= today:
                line.status = 'soon'
            else:
                line.status = 'ok'

    def write(self, vals):
        if 'init_counter' in vals and 'init_counter_set' not in vals:
            vals = dict(vals, init_counter_set=True, init_reading_id=False)
        res = super().write(vals)
        if {'init_date', 'init_counter'} & set(vals) and not self.env.context.get('om_maintenance_refresh'):
            self._refresh()
        return res

    # ------------------------------------------------------------------
    # Next due date
    # ------------------------------------------------------------------

    def _with_plan_tz(self):
        """ The days of a plan are those of its responsible, whoever or whatever computes them. """
        self.ensure_one()
        return self.with_context(tz=self.sudo().plan_id.user_id.tz or 'UTC')

    def _today(self):
        self.ensure_one()
        return fields.Date.context_today(self._with_plan_tz())

    def _link_counters(self):
        """ Follow the counter of the plan's type on the equipment, created when there is none. """
        Counter = self.env['om.maintenance.counter'].sudo()
        for line in self:
            counter_type = line.plan_id.counter_type_id if line.plan_id.trigger_mode != 'date' else False
            if not counter_type:
                if line.counter_id:
                    line.write({
                        'counter_id': False, 'init_counter': 0, 'init_counter_set': False, 'init_reading_id': False})
                continue
            if line.counter_id.type_id == counter_type:
                continue
            domain = [('equipment_id', '=', line.equipment_id.id), ('type_id', '=', counter_type.id)]
            counter = Counter.search(domain, limit=1)
            if not counter:
                counter = Counter.with_context(om_maintenance_no_sync=True).create({
                    'equipment_id': line.equipment_id.id, 'type_id': counter_type.id,
                })
            if line.counter_id != counter:
                line.write({
                    'counter_id': counter.id, 'init_counter': 0, 'init_counter_set': False, 'init_reading_id': False})

    def _refresh(self):
        """ Compute what comes next from the closed and open requests, the readings and the plan. Everything is
        derived again each time, so a request that is reopened, cancelled or deleted corrects the schedule. """
        for line in self.sudo().with_context(om_maintenance_refresh=True):
            line = line._with_plan_tz()
            if line.counter_id.last_date and not line.init_counter_set:
                reading = self.env['om.maintenance.counter.reading'].sudo().search(
                    [('counter_id', '=', line.counter_id.id)], limit=1)
                # the automatic reading of a day still grows: only one typed by a person is followed
                line.write({'init_counter': line.counter_id.total, 'init_counter_set': True,
                            'init_reading_id': False if reading.is_auto else reading.id})
            elif line.init_reading_id and line.init_counter != line.init_reading_id.total:
                line.write({'init_counter': line.init_reading_id.total, 'init_counter_set': True})
            values = line._schedule_values()
            changed = {}
            for name, value in values.items():
                field = line._fields[name]
                if field.convert_to_cache(value, line) != field.convert_to_cache(line[name], line):
                    changed[name] = value
            if changed:
                # the daily job looks again at a line that changed today
                line.write({**changed, 'checked_on': False})

    def _schedule_values(self):
        self.ensure_one()
        plan = self.plan_id
        requests = self.request_ids
        open_request = requests.filtered(lambda r: r.state not in CLOSED_STATES)[:1]
        closed = requests.filtered(lambda r: r.state in CLOSED_STATES and r.plan_closed_date)
        last_closed = closed.sorted(lambda r: (r.plan_closed_date, r.id))[-1:]
        last_done = closed.filtered(lambda r: r.state == 'done').sorted(lambda r: (r.plan_closed_date, r.id))[-1:]
        values = {
            'open_request_id': open_request.id,
            'last_date': last_done.plan_closed_date or self.init_date,
            'last_counter': last_done.plan_closed_counter if last_done else self.init_counter,
        }
        if open_request:
            values.update({
                'next_date': open_request.plan_next_date,
                'next_counter': open_request.plan_next_counter,
                'due_date': open_request.plan_due_date,
                'due_trigger': open_request.plan_trigger,
                'due_is_estimate': False,
            })
        else:
            next_date = self._next_date(last_closed) if plan.trigger_mode != 'counter' else False
            next_counter, counter_date = 0.0, False
            if plan.trigger_mode != 'date' and self.counter_id.last_date:
                next_counter = self._next_counter(last_closed)
                counter_date = self.counter_id.with_context(tz=self.env.context['tz'])._date_at(next_counter)
            due_dates = [(day, trigger) for day, trigger in ((next_date, 'date'), (counter_date, 'counter')) if day]
            due_date, due_trigger = min(due_dates, default=(False, False))
            reached = next_counter and float_compare(self.counter_id.total, next_counter, precision_digits=2) >= 0
            values.update({
                'next_date': next_date,
                'next_counter': next_counter,
                'due_date': due_date,
                'due_trigger': due_trigger,
                'due_is_estimate': due_trigger == 'counter' and not reached,
            })
        due_date = values['due_date']
        warn_date = due_date and due_date - timedelta(days=plan.warning_days)
        if plan.warning_counter and values['next_counter'] and self.counter_id.last_date:
            margin_date = self.counter_id.with_context(tz=self.env.context['tz'])._date_at(
                max(values['next_counter'] - plan.warning_counter, 0.01))
            warn_date = min(filter(None, (warn_date, margin_date)), default=False)
        values['warn_date'] = warn_date
        values['create_date_planned'] = due_date and due_date - timedelta(days=plan.lead_days)
        return values

    def _next_date(self, closed):
        """ Next due date after the last closed request, if any. A cancelled request skips its due date. """
        self.ensure_one()
        plan = self.plan_id
        unit, interval = plan.interval_unit, plan.interval
        done_date = closed.plan_closed_date
        if closed and closed.plan_trigger == 'date' and (plan.schedule_mode == 'fixed' or closed.state == 'cancelled'):
            done_date = max(done_date, closed.plan_due_date or done_date)
        if plan.schedule_mode == 'last':
            base = done_date or self.init_date
            return base + relativedelta(**{f'{unit}s': interval}) if base else plan.start_date
        after = done_date or self.init_date or \
            fields.Datetime.context_timestamp(self, self.create_date).date() - timedelta(days=1)
        return self._next_fixed_date(plan.start_date, unit, interval, after)

    @api.model
    def _next_fixed_date(self, start, unit, interval, after):
        """ First date of the series start, start + interval, ... after the given day. Counted from the start,
        so a series on the 31st comes back to the 31st after a short month. """
        if start > after:
            return start
        if unit in ('day', 'week'):
            step = interval * (7 if unit == 'week' else 1)
            return start + timedelta(days=((after - start).days // step + 1) * step)
        step = interval * (12 if unit == 'year' else 1)
        count = ((after.year - start.year) * 12 + after.month - start.month) // step
        while start + relativedelta(months=count * step) <= after:
            count += 1
        return start + relativedelta(months=count * step)

    def _next_counter(self, closed):
        self.ensure_one()
        plan = self.plan_id
        base = closed.plan_closed_counter if closed else self.init_counter
        if closed and closed.plan_trigger == 'counter' \
                and (plan.schedule_mode == 'fixed' or closed.state == 'cancelled'):
            base = max(base, closed.plan_next_counter)
        if plan.schedule_mode == 'last':
            return base + plan.counter_interval
        # the small margin keeps 500.00 from being counted as just below 500
        count = int(float_round(base / plan.counter_interval, precision_digits=6, rounding_method='DOWN'))
        while float_compare(count * plan.counter_interval, base, precision_digits=2) <= 0:
            count += 1
        return count * plan.counter_interval

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------

    def _can_create_request(self):
        self.ensure_one()
        equipment = self.equipment_id
        today = self._today()
        return self.active and self.plan_id.active and not self.paused and equipment.active \
            and not (equipment.scrap_date and equipment.scrap_date <= today)

    def _request_values(self):
        self.ensure_one()
        line = self._with_plan_tz()
        plan = line.plan_id
        day = max(line.due_date or line._today(), line._today())
        hours, minutes = divmod(round(plan.start_hour * 60), 60)
        start = datetime.combine(day, time(min(hours, 23), minutes), tzinfo=line.env.tz)
        start = start.astimezone(UTC).replace(tzinfo=None)
        company = line.company_id or self.env.company
        trigger = line.due_trigger or ('counter' if plan.trigger_mode == 'counter' else 'date')
        values = {
            'name': plan.name,
            'company_id': company.id,
            'equipment_id': line.equipment_id.id,
            'maintenance_type': 'preventive',
            'recurring_maintenance': False,
            'owner_user_id': plan.user_id.id,
            'schedule_date': start,
            'schedule_end': start + timedelta(minutes=round(plan.duration * 60)),
            'priority': plan.priority,
            'instruction_text': plan.instructions,
            'plan_line_id': line.id,
            'plan_due_date': line.due_date or line._today(),
            'plan_next_date': line.next_date,
            'plan_next_counter': line.next_counter,
            'plan_trigger': trigger,
            'check_ids': [Command.create(vals) for vals in plan.check_ids._request_values()],
            'part_ids': [Command.create(vals) for vals in plan.part_ids._request_values()],
        }
        if plan.maintenance_team_id:
            values['maintenance_team_id'] = plan.maintenance_team_id.id
        if plan.technician_ids:
            values['user_ids'] = [Command.set(plan.technician_ids.ids)]
        return values

    def _create_requests(self):
        """ Create the request of each line that has no open one. The line is locked and then written, so a second
        worker either skips it or fails to lock a line that changed after its transaction started; the unique
        index on the open requests is the last guard. """
        requests = self.env['maintenance.request']
        for line in self.try_lock_for_update(allow_referencing=True):
            line.invalidate_recordset()
            if requests.search_count([('plan_line_id', '=', line.id), ('state', 'not in', CLOSED_STATES)], limit=1):
                continue
            company = line.company_id or self.env.company
            request = requests.with_company(company).create(line._request_values())
            line._refresh()
            line.activity_unlink(['om_maintenance_plan.mail_act_maintenance_due'])
            requests |= request.with_env(self.env)
        return requests

    def _create_due_requests(self):
        return self.filtered(
            lambda line: not line.open_request_id and line.create_date_planned
            and line.create_date_planned <= line._today() and line._can_create_request()
        )._create_requests()

    def _warn_responsible(self):
        """ One activity for the responsible per maintenance, when it comes close and has no request yet. """
        for line in self:
            if line.warned or line.open_request_id or not line.warn_date or line.warn_date > line._today() \
                    or not line._can_create_request():
                continue
            line.warned = True
            line.activity_schedule(
                'om_maintenance_plan.mail_act_maintenance_due',
                date_deadline=line.due_date or line._today(),
                user_id=line.user_id.id,
                summary=self.env._("%(plan)s due on %(equipment)s", plan=line.plan_id.name,
                                   equipment=line.equipment_id.display_name),
            )

    def action_create_request(self):
        self.ensure_one()
        self.check_access('write')
        line = self.sudo()
        if line.open_request_id:
            return line.open_request_id.sudo(False)._action_open()
        line.counter_id._refresh_feed()
        line._refresh()
        if not line._can_create_request():
            raise UserError(self.env._("%s is paused, archived or scrapped: no request is created.", line.display_name))
        request = line._create_requests()
        if not request:
            raise UserError(self.env._("The request of %s is being created by someone else. Refresh the screen.",
                                       line.display_name))
        return request.sudo(False)._action_open()

    def action_view_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Maintenance History"),
            'res_model': 'maintenance.request',
            'view_mode': 'list,kanban,form,calendar,pivot,graph',
            'domain': [('plan_line_id', '=', self.id)],
            'context': {'create': False},
        }

    # ------------------------------------------------------------------
    # Daily job
    # ------------------------------------------------------------------

    @api.model
    def _cron_daily(self):
        self.env['om.maintenance.plan'].search([])._sync_lines()  # pylint: disable=no-search-all
        self.env['ir.cron']._commit_progress()
        counters = self.env['om.maintenance.counter'].search([])  # pylint: disable=no-search-all
        for counter in counters:
            with self._guard(counter):
                counter._refresh_feed()
                counter._refresh_average()
            self.env['ir.cron']._commit_progress()
        self.env.invalidate_all()
        pending = self.search(self._pending_domain())
        self.env['ir.cron']._commit_progress(remaining=len(pending))
        for line in pending:
            with self._guard(line):
                # a line locked by someone else is left to them
                line = line.try_lock_for_update(allow_referencing=True)
                line._refresh()
                line._create_due_requests()
                line._warn_responsible()
                for locked in line:
                    locked.checked_on = locked._today()
            if not self.env['ir.cron']._commit_progress(1):
                break
            # the next line is read again: someone may have changed it since the job started
            self.env.invalidate_all()

    @api.model
    def _pending_domain(self):
        # tomorrow covers the responsible whose day already started
        tomorrow = fields.Date.today() + timedelta(days=1)
        return Domain('paused', '=', False) & (
            Domain('checked_on', '=', False)
            | Domain('checked_on', '<', fields.Date.today())
            | (Domain('open_request_id', '=', False) & Domain('create_date_planned', '<=', tomorrow))
        )

    @contextmanager
    def _guard(self, record):
        """ Savepoint around one record of the daily job: what another worker is changing is left to it, and an
        error on one record does not stop the others. """
        try:
            with self.env.cr.savepoint():
                yield
                self.env.flush_all()
        except (psycopg2.errors.SerializationFailure, psycopg2.errors.LockNotAvailable,
                psycopg2.errors.UniqueViolation):
            _logger.info("%s is handled by another worker, skipped", record)
        except Exception:
            _logger.exception("Preventive maintenance: %s failed", record)

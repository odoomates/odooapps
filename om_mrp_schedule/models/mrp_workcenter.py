from collections import defaultdict
from datetime import UTC, datetime, timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.date_utils import localized
from odoo.tools.misc import format_date, get_lang

from .schedule_tools import WorkClock, wall_seconds

# work orders longer than this around the period are cut when their hours are spread
LOAD_MARGIN = timedelta(days=60)


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    # ------------------------------------------------------------------
    # Working hours
    # ------------------------------------------------------------------

    def _schedule_is_flexible(self):
        self.ensure_one()
        return not self.resource_calendar_id or self.resource_calendar_id._is_flexible()

    def _schedule_plan_hours(self, hours, start):
        """ The time reached after some working hours. """
        self.ensure_one()
        if self._schedule_is_flexible():
            return start + timedelta(hours=hours)
        result = self.resource_calendar_id.plan_hours(hours, start, compute_leaves=True, resource=self.resource_id)
        if not result:
            raise UserError(self.env._("%s has no working hours to plan in.", self.name))
        return result

    def _schedule_next_open(self, start):
        """ The time itself, or the next opening when the work center is closed. """
        self.ensure_one()
        opening = self._schedule_plan_hours(0, start)
        if opening > start:
            return opening
        # the end of a working period is not a start: the first minute of work tells the next opening
        one_minute = timedelta(minutes=1)
        first_minute_end = self._schedule_plan_hours(1 / 60, start)
        return start if first_minute_end <= start + one_minute else first_minute_end - one_minute

    def _schedule_work_hours(self, start, stop):
        """ Working hours between two times. """
        self.ensure_one()
        if self._schedule_is_flexible():
            return (stop - start).total_seconds() / 3600
        return self._get_work_days_data_batch(start, stop)[self.id]['hours']

    # ------------------------------------------------------------------
    # Load
    # ------------------------------------------------------------------

    def _schedule_load(self, periods):
        """ Planned and available hours of the work centers.

        The expected duration of a work order is spread over the working time it occupies, finished work
        orders included: the available hours are those of the whole period as well.

        :param list periods: following ``(start, stop)`` naive UTC datetimes
        :return: ``({workcenter_id: [hours]}, {workcenter_id: [hours]})``, one value per period
        """
        start, stop = periods[0][0], periods[-1][1]
        planned = {workcenter.id: [0.0] * len(periods) for workcenter in self}
        available = {workcenter.id: [0.0] * len(periods) for workcenter in self}
        if not self:
            return planned, available
        workorders = self.env['mrp.workorder'].search_fetch([
            ('workcenter_id', 'in', self.ids),
            ('state', '!=', 'cancel'),
            ('date_start', '<', stop),
            ('date_finished', '>', start),
        ], ['workcenter_id', 'date_start', 'date_finished', 'duration_expected'])
        first = max(min(workorders.mapped('date_start'), default=start), start - LOAD_MARGIN)
        last = min(max(workorders.mapped('date_finished'), default=stop), stop + LOAD_MARGIN)
        work, _calendars = self.resource_id._get_valid_work_intervals(
            localized(min(first, start)), localized(max(last, stop)))
        clocks = {}
        for workcenter in self:
            clock = clocks[workcenter.id] = WorkClock(work.get(workcenter.resource_id.id, []))
            available[workcenter.id] = [clock.seconds(s, e) / 3600 for s, e in periods]
        for workorder in workorders:
            clock = clocks[workorder.workcenter_id.id]
            begin, end = workorder.date_start, workorder.date_finished
            total = clock.seconds(begin, end)
            if not total:
                # planned while the work center is closed
                total, measure = (end - begin).total_seconds(), wall_seconds
            else:
                measure = clock.seconds
            hours = planned[workorder.workcenter_id.id]
            for index, (s, e) in enumerate(periods):
                if begin < e and end > s:
                    share = measure(max(begin, s), min(end, e)) / total
                    hours[index] += workorder.duration_expected / 60 * share
        return planned, available

    def _schedule_blocked_periods(self, start, stop):
        """ Periods when the work centers were blocked; a running block goes on until now.

        :return: ``{workcenter_id: [(start, stop)]}``
        """
        now = fields.Datetime.now()
        result = defaultdict(list)
        for log in self.env['mrp.workcenter.productivity'].search([
            ('workcenter_id', 'in', self.ids),
            ('loss_type', 'not in', ('productive', 'performance')),
            ('date_start', '<', stop),
            '|', ('date_end', '=', False), ('date_end', '>', start),
        ]):
            log_stop = log.date_end or now
            if log_stop > start and log_stop > log.date_start:
                result[log.workcenter_id.id].append((max(log.date_start, start), min(log_stop, stop)))
        return result

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    @api.model
    def _schedule_dashboard_periods(self, date_from, scale):
        """ 14 days or 8 weeks from a date, in the timezone of the user. """
        day = fields.Date.to_date(date_from) or fields.Date.context_today(self)
        tz = self.env.tz
        if scale == 'week':
            week_start = int(get_lang(self.env).week_start) - 1
            day -= timedelta(days=(day.weekday() - week_start) % 7)
        step, count = (7, 8) if scale == 'week' else (1, 14)

        def to_utc(date):
            return datetime.combine(date, datetime.min.time(), tzinfo=tz).astimezone(UTC).replace(tzinfo=None)

        days = [day + timedelta(days=step * index) for index in range(count + 1)]
        return [{
            'date': fields.Date.to_string(current),
            'label': format_date(self.env, current, date_format='d MMM' if scale == 'week' else 'EEE d'),
            'start': to_utc(current),
            'stop': to_utc(following),
        } for current, following in zip(days, days[1:], strict=False)]

    @api.model
    def schedule_dashboard(self, date_from=None, scale='day'):
        """ Load of the work centers per day or week, and their effectiveness over the last month. """
        workcenters = self.search([('company_id', 'in', self.env.companies.ids + [False])])
        periods = self._schedule_dashboard_periods(date_from, scale)
        planned, available = workcenters._schedule_load([(p['start'], p['stop']) for p in periods])
        Workorder = self.env['mrp.workorder']
        late = dict(Workorder._read_group(
            Workorder._schedule_late_domain() & Domain('workcenter_id', 'in', workcenters.ids),
            ['workcenter_id'], ['__count']))
        reasons = defaultdict(list)
        for workcenter, loss, minutes in self.env['mrp.workcenter.productivity']._read_group([
            ('workcenter_id', 'in', workcenters.ids),
            ('date_start', '>=', fields.Datetime.now() - relativedelta(months=1)),
            ('date_end', '!=', False),
            ('loss_type', '!=', 'productive'),
        ], ['workcenter_id', 'loss_id'], ['duration:sum'], order='duration:sum desc'):
            if minutes:
                reasons[workcenter].append({'id': loss.id, 'name': loss.name, 'hours': round(minutes / 60, 2)})
        return {
            'date_from': periods[0]['date'],
            'periods': [{'date': p['date'], 'label': p['label']} for p in periods],
            'workcenters': [{
                'id': workcenter.id,
                'name': workcenter.name,
                'working_state': workcenter.working_state,
                'cells': [
                    {'planned': round(hours, 2), 'available': round(capacity, 2),
                     'over': hours > capacity + 0.01}
                    for hours, capacity in zip(planned[workcenter.id], available[workcenter.id], strict=True)
                ],
                'planned': round(sum(planned[workcenter.id]), 2),
                'available': round(sum(available[workcenter.id]), 2),
                'late': late.get(workcenter, 0),
                'oee': workcenter.oee,
                'oee_target': workcenter.oee_target,
                'losses': reasons.get(workcenter, []),
            } for workcenter in workcenters],
        }

    def action_schedule_late_workorders(self):
        action = self.env['ir.actions.act_window']._for_xml_id('mrp.mrp_workorder_todo')
        action['name'] = self.env._("Late Work Orders")
        action['domain'] = list(
            self.env['mrp.workorder']._schedule_late_domain() & Domain('workcenter_id', 'in', self.ids))
        action['context'] = {}
        return action

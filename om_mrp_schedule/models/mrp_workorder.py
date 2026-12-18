from datetime import UTC, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL

from .schedule_tools import lock_records

MOVABLE_STATES = ('blocked', 'ready')
OPEN_STATES = ('blocked', 'ready', 'progress')
STATE_COLORS = {'blocked': 11, 'ready': 4, 'progress': 3, 'done': 10, 'cancel': 0}


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    schedule_locked = fields.Boolean(compute='_compute_schedule_locked', string="Cannot Be Moved")
    schedule_color = fields.Integer(compute='_compute_schedule_color')
    schedule_stamp = fields.Char(
        compute='_compute_schedule_stamp',
        help="Place of the work order in the schedule: a planner only moves what is still where they see it.")
    schedule_is_late = fields.Boolean(
        compute='_compute_schedule_is_late', search='_search_schedule_is_late', string="Order Late")
    schedule_has_conflict = fields.Boolean(
        compute='_compute_schedule_has_conflict', search='_search_schedule_has_conflict', string="Schedule Conflict",
        help="Another work order is planned on the work center at the same time.")
    schedule_broken_dependency = fields.Boolean(
        compute='_compute_schedule_broken_dependency', search='_search_schedule_broken_dependency',
        string="Broken Dependency", help="Planned before the end of a work order it waits for.")
    schedule_missing_components = fields.Boolean(
        compute='_compute_schedule_components', search='_search_schedule_missing_components',
        string="Missing Components", help="Components not available at the planned start of the work order.")
    schedule_component_info = fields.Char(compute='_compute_schedule_components', string="Components to Expect")
    schedule_alerts = fields.Json(compute='_compute_schedule_alerts')
    schedule_alert_level = fields.Selection([
        ('warning', 'Warning'),
        ('danger', 'Problem'),
    ], compute='_compute_schedule_alerts', string="Alert Level")
    schedule_alert_text = fields.Text(compute='_compute_schedule_alerts', string="Alerts")

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends('state', 'production_state')
    def _compute_schedule_locked(self):
        for workorder in self:
            workorder.schedule_locked = not workorder._schedule_is_movable()

    @api.depends('state')
    def _compute_schedule_color(self):
        for workorder in self:
            workorder.schedule_color = STATE_COLORS.get(workorder.state, 0)

    @api.depends('date_start', 'date_finished', 'workcenter_id')
    def _compute_schedule_stamp(self):
        for workorder in self:
            workorder.schedule_stamp = '|'.join((
                fields.Datetime.to_string(workorder.date_start) or '',
                fields.Datetime.to_string(workorder.date_finished) or '',
                str(workorder.workcenter_id.id),
            ))

    @api.depends('state', 'production_id.schedule_is_late')
    def _compute_schedule_is_late(self):
        for workorder in self:
            workorder.schedule_is_late = workorder.state in OPEN_STATES and workorder.production_id.schedule_is_late

    def _search_schedule_is_late(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return [('state', 'in', OPEN_STATES), ('production_id.schedule_is_late', '=', True)]

    @api.depends('has_conflicts')
    def _compute_schedule_has_conflict(self):
        for workorder in self:
            workorder.schedule_has_conflict = workorder.has_conflicts

    def _search_schedule_has_conflict(self, operator, value):
        if operator != 'in':
            return NotImplemented
        self.flush_model(['state', 'date_start', 'date_finished', 'workcenter_id'])
        return [('id', 'in', SQL("""(
            SELECT wo1.id
              FROM mrp_workorder wo1
              JOIN mrp_workorder wo2 ON wo2.workcenter_id = wo1.workcenter_id AND wo2.id != wo1.id
             WHERE wo1.state IN ('blocked', 'ready')
               AND wo2.state IN ('blocked', 'ready', 'progress')
               AND (DATE_TRUNC('second', wo2.date_start), DATE_TRUNC('second', wo2.date_finished))
                   OVERLAPS
                   (DATE_TRUNC('second', wo1.date_start), DATE_TRUNC('second', wo1.date_finished))
        )"""))]

    @api.depends('has_planning_issues')
    def _compute_schedule_broken_dependency(self):
        for workorder in self:
            workorder.schedule_broken_dependency = workorder.has_planning_issues

    def _search_schedule_broken_dependency(self, operator, value):
        if operator != 'in':
            return NotImplemented
        self.flush_model(['state', 'date_start', 'date_finished', 'blocked_by_workorder_ids'])
        return [('id', 'in', SQL("""(
            SELECT wo1.id
              FROM mrp_workorder wo1
              JOIN mrp_workorder_dependencies_rel rel ON rel.workorder_id = wo1.id
              JOIN mrp_workorder wo2 ON wo2.id = rel.blocked_by_id
             WHERE wo1.state IN ('blocked', 'ready')
               AND (wo2.date_start > wo1.date_start OR wo2.date_finished > wo1.date_start)
        )"""))]

    @api.depends('state', 'date_start', 'blocked_by_workorder_ids', 'move_raw_ids.forecast_availability',
                 'production_id.reservation_state', 'production_id.move_raw_ids.workorder_id')
    def _compute_schedule_components(self):
        self.schedule_missing_components = False
        self.schedule_component_info = False
        moves_per_workorder = {
            workorder: workorder._schedule_component_moves()
            for workorder in self
            if workorder.date_start and workorder.state in MOVABLE_STATES
            and workorder.production_id.reservation_state != 'assigned'
        }
        all_moves = self.env['stock.move'].union(moves_per_workorder.values())
        if not all_moves:
            return
        # one batch for all the moves instead of one per prefetch
        all_moves._fields['forecast_availability'].compute_value(all_moves)
        for workorder, moves in moves_per_workorder.items():
            missing, expected = [], []
            for move in moves:
                needed = 0 if move.state == 'draft' else move.product_qty
                if move.product_id.uom_id.compare(move.forecast_availability, needed) < 0:
                    missing.append(move.product_id.display_name)
                elif move.forecast_expected_date and move.forecast_expected_date > workorder.date_start:
                    expected.append(move.product_id.display_name)
            workorder.schedule_missing_components = bool(missing or expected)
            parts = []
            if missing:
                parts.append(self.env._("Not available: %s", ', '.join(missing[:5])))
            if expected:
                parts.append(self.env._("Received after the planned start: %s", ', '.join(expected[:5])))
            workorder.schedule_component_info = '. '.join(parts) or False

    def _schedule_component_moves(self):
        """ Components the work order needs at its start. The components of the order without operation
        are needed by its first work orders. """
        self.ensure_one()
        moves = self.move_raw_ids
        if not self.blocked_by_workorder_ids:
            moves |= self.production_id.move_raw_ids.filtered(lambda move: not move.workorder_id)
        return moves.filtered(lambda move: move.product_id and move.state not in ('done', 'cancel'))

    def _search_schedule_missing_components(self, operator, value):
        if operator != 'in':
            return NotImplemented
        workorders = self.search([
            ('state', 'in', MOVABLE_STATES),
            ('date_start', '!=', False),
            ('production_availability', '!=', 'assigned'),
        ])
        return [('id', 'in', workorders.filtered('schedule_missing_components').ids)]

    @api.depends('has_conflicts', 'has_planning_issues', 'schedule_is_late', 'schedule_missing_components')
    def _compute_schedule_alerts(self):
        alerts = self._schedule_get_alerts()
        for workorder in self:
            workorder_alerts = alerts.get(workorder._origin.id) or []
            levels = {alert['level'] for alert in workorder_alerts}
            workorder.schedule_alerts = workorder_alerts or False
            workorder.schedule_alert_level = 'danger' if 'danger' in levels else 'warning' if levels else False
            workorder.schedule_alert_text = '\n'.join(alert['label'] for alert in workorder_alerts) or False

    def _schedule_get_alerts(self):
        """ What is wrong with the place of the work orders in the schedule.

        :return: ``{id: [{'code', 'icon', 'level' (warning or danger), 'label'}]}``, the icons are drawn on
            the bars of the Gantt
        """
        alerts = {workorder.id: [] for workorder in self._origin}
        planned = self._origin.filtered(lambda wo: wo.date_start and wo.date_finished and wo.state in MOVABLE_STATES)
        conflicts = planned._get_conflicted_workorder_ids() if planned else {}
        for workorder in planned:
            if conflicts.get(workorder.id):
                others = self.browse(conflicts[workorder.id][:3])
                alerts[workorder.id].append({
                    'code': 'conflict', 'icon': 'swap_horiz', 'level': 'danger',
                    'label': self.env._("Same time on this work center: %s", ', '.join(
                        f'{other.production_id.name} - {other.name}' for other in others)),
                })
            if workorder.has_planning_issues:
                late_blockers = workorder.blocked_by_workorder_ids.filtered(
                    lambda wo: wo.date_finished and wo.date_finished > workorder.date_start)
                alerts[workorder.id].append({
                    'code': 'dependency', 'icon': 'link_off', 'level': 'danger',
                    'label': self.env._("Starts before the end of: %s", ', '.join(late_blockers.mapped('name'))),
                })
            if workorder.schedule_missing_components:
                alerts[workorder.id].append({
                    'code': 'components', 'icon': 'deployed_code', 'level': 'warning',
                    'label': workorder.schedule_component_info,
                })
        for workorder in self._origin.filtered('schedule_is_late'):
            alerts[workorder.id].append({
                'code': 'late', 'icon': 'schedule', 'level': 'warning',
                'label': workorder.production_id._schedule_late_label(),
            })
        return alerts

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _schedule_label(self):
        self.ensure_one()
        return f'{self.production_id.name} - {self.name}'

    def _schedule_is_movable(self):
        self.ensure_one()
        return self.state in MOVABLE_STATES and self.production_state not in ('done', 'cancel')

    def _schedule_check_movable(self):
        for workorder in self:
            if not workorder._schedule_is_movable():
                raise UserError(self.env._(
                    "%s is started or finished: it cannot be moved anymore.", workorder._schedule_label()))

    def _schedule_allowed_workcenters(self):
        """ The work center of the operation and its alternatives. """
        self.ensure_one()
        current = self.workcenter_id
        if self.operation_id:
            base = self.operation_id.workcenter_id
            allowed = base | base.alternative_workcenter_ids
            if current not in allowed:
                allowed |= current | current.alternative_workcenter_ids
        else:
            allowed = current | current.alternative_workcenter_ids | self.env['mrp.workcenter'].search(
                [('alternative_workcenter_ids', 'in', current.ids)])
        return allowed.filtered('active')

    def _schedule_check_workcenter(self, workcenter):
        self.ensure_one()
        allowed = self._schedule_allowed_workcenters()
        if workcenter not in allowed:
            raise UserError(self.env._(
                "%(workorder)s cannot be done on %(workcenter)s. Possible work centers: %(allowed)s.\n"
                "Add %(workcenter)s to the alternative work centers of %(current)s to allow it.",
                workorder=self._schedule_label(), workcenter=workcenter.name,
                allowed=', '.join(allowed.mapped('name')),
                current=(self.operation_id.workcenter_id or self.workcenter_id).name))

    def _schedule_lock(self, expected=None):
        lock_records(self, expected)

    # ------------------------------------------------------------------
    # Times
    # ------------------------------------------------------------------

    def _schedule_check_start(self, workcenter, start):
        """ Nothing is planned in the past, nor starts while the work center is closed. """
        return workcenter._schedule_next_open(max(start, fields.Datetime.now()))

    def _schedule_place(self, start, workcenter=None):
        """ Put one work order at a time, on its work center or another one. The expected duration is kept
        (computed again for another work center) and the end follows the working hours. """
        self.ensure_one()
        workcenter = workcenter or self.workcenter_id
        values = {'date_start': start}
        if workcenter != self.workcenter_id:
            values['workcenter_id'] = workcenter.id
        values['date_finished'] = self._calculate_date_finished(date_start=start, new_workcenter=workcenter)
        if not values['date_finished']:
            raise UserError(self.env._("%s has no working hours to plan in.", workcenter.name))
        self.write(values)

    def _schedule_followers(self):
        """ Planned work orders that come after these ones, in the order of production. """
        followers = self.browse()
        current = self
        while current:
            current = current.needed_by_workorder_ids.filtered(
                lambda wo: wo.date_start and wo.date_finished and wo._schedule_is_movable()) - self
            # a work order reached again goes after the last one it waits for
            followers = (followers - current) + current
        return followers

    def _schedule_move_followers(self, followers, old_finished):
        """ Move the following work orders with the ones before them: the working time between them is kept,
        each takes the first free time of its work center from there.

        :param dict old_finished: end of the work orders before the move
        """
        pending = followers
        for workorder in followers:
            blockers = workorder.blocked_by_workorder_ids.filtered('date_finished')
            old_end = max(old_finished.get(wo.id, wo.date_finished) for wo in blockers)
            new_end = max(blockers.mapped('date_finished'))
            if new_end != old_end:
                workcenter = workorder.workcenter_id
                gap = workcenter._schedule_work_hours(old_end, workorder.date_start) \
                    if workorder.date_start > old_end else 0.0
                start = max(workcenter._schedule_plan_hours(gap, new_end), fields.Datetime.now())
                # the ones that still have to move leave their place
                start, _stop = workcenter._get_first_available_slot(
                    start, workorder.duration_expected, leaves_to_ignore=pending.leave_id)
                if not start:
                    raise UserError(self.env._(
                        "There is no free time on %(workcenter)s for %(workorder)s.",
                        workcenter=workcenter.name, workorder=workorder._schedule_label()))
                workorder._schedule_place(start)
            pending -= workorder

    def _schedule_place_backward(self, latest):
        """ Put one work order as late as possible before a time, on its work center or an alternative. """
        self.ensure_one()
        now = fields.Datetime.now()
        earliest = max(self.blocked_by_workorder_ids.filtered('date_finished').mapped('date_finished') + [now])
        best_start, best_workcenter = None, None
        for workcenter in self.workcenter_id | self.workcenter_id.alternative_workcenter_ids:
            duration = self.duration_expected if workcenter == self.workcenter_id \
                else self._get_duration_expected(alternative_workcenter=workcenter)
            start, _stop = workcenter._get_first_available_slot(latest, duration, forward=False)
            if start and start >= earliest and (best_start is None or start > best_start):
                best_start, best_workcenter = start, workcenter
        if best_start is None:
            raise UserError(self.env._(
                "there is not enough free time for %(workorder)s before %(date)s",
                workorder=self.name, date=fields.Datetime.context_timestamp(self, latest).strftime('%Y-%m-%d %H:%M')))
        self._schedule_place(best_start, best_workcenter)

    # ------------------------------------------------------------------
    # Calls of the Gantt
    # ------------------------------------------------------------------

    def schedule_followers(self, workcenter_id=None):
        """ The work orders that can move together with this one, with their stamps. Raises when this one
        cannot move, before the planner is asked about the others. """
        self.ensure_one()
        self._schedule_check_movable()
        if workcenter_id:
            self._schedule_check_workcenter(self.env['mrp.workcenter'].browse(workcenter_id))
        return {wo.id: wo.schedule_stamp for wo in self._schedule_followers()}

    def schedule_move(self, start=None, workcenter_id=None, expected=None, follow=False):
        """ Move a work order in time and / or to another work center, or plan it there.

        :param start: new start (UTC), or nothing to keep it
        :param int workcenter_id: new work center, or nothing to keep it
        :param dict expected: ``{id: schedule_stamp}`` of the moved work orders on the screen of the planner
        :param bool follow: move the following work orders too
        """
        self.ensure_one()
        followers = self._schedule_followers() if follow else self.browse()
        (self | followers)._schedule_lock(expected)
        self._schedule_check_movable()
        workcenter = self.env['mrp.workcenter'].browse(workcenter_id) if workcenter_id else self.workcenter_id
        if workcenter != self.workcenter_id:
            self._schedule_check_workcenter(workcenter)
        if start:
            start = self._schedule_check_start(workcenter, fields.Datetime.to_datetime(start))
        elif self.date_start:
            start = workcenter._schedule_next_open(self.date_start)
        else:
            raise UserError(self.env._("%s is not planned yet.", self._schedule_label()))
        old_finished = {self.id: self.date_finished, **{wo.id: wo.date_finished for wo in followers}}
        self._schedule_place(start, workcenter)
        if followers:
            self._schedule_move_followers(followers, old_finished)
        return True

    def schedule_resize(self, start=None, stop=None, expected=None, follow=False):
        """ Change the start or the end of a work order: the expected duration becomes the working time
        between them. """
        self.ensure_one()
        followers = self._schedule_followers() if follow else self.browse()
        (self | followers)._schedule_lock(expected)
        self._schedule_check_movable()
        workcenter = self.workcenter_id
        start = self._schedule_check_start(workcenter, fields.Datetime.to_datetime(start)) if start \
            else self.date_start
        stop = fields.Datetime.to_datetime(stop) if stop else self.date_finished
        hours = workcenter._schedule_work_hours(start, stop) if stop > start else 0.0
        if not hours:
            raise UserError(self.env._("%s is closed during this period.", workcenter.name))
        old_finished = {self.id: self.date_finished, **{wo.id: wo.date_finished for wo in followers}}
        self.duration_expected = hours * 60
        self._schedule_place(start)
        if followers:
            self._schedule_move_followers(followers, old_finished)
        return True

    def schedule_replan(self, expected=None):
        """ Plan the work orders again as soon as possible, on the same work centers. """
        self._schedule_lock(expected)
        self._schedule_check_movable()
        self.action_replan()
        return True

    def schedule_unplan(self, expected=None):
        self._schedule_lock(expected)
        self._schedule_check_movable()
        self.action_unplan()
        return True

    def action_schedule_replan(self):
        return self.schedule_replan()

    def action_schedule_unplan(self):
        return self.schedule_unplan()

    def action_schedule_open_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.production',
            'res_id': self.production_id.id,
            'views': [(False, 'form')],
        }

    # ------------------------------------------------------------------
    # Gantt hooks
    # ------------------------------------------------------------------

    @api.model
    def gantt_unavailability(self, start_date, end_date, scale, group_bys=None, rows=None):
        """ Closed hours, time off and blocked periods of the work centers. """
        rows = super().gantt_unavailability(start_date, end_date, scale, group_bys=group_bys, rows=rows)
        per_workcenter = {}

        def visit(row_list, workcenter_id=False, collect=False):
            for row in row_list or []:
                row_workcenter = row['resId'] if (row.get('groupedBy') or [''])[-1] == 'workcenter_id' \
                    else workcenter_id
                if row_workcenter and collect:
                    per_workcenter[row_workcenter] = []
                elif row_workcenter:
                    row['unavailabilities'] = per_workcenter[row_workcenter]
                visit(row.get('rows'), row_workcenter, collect)

        visit(rows, collect=True)
        if per_workcenter:
            workcenters = self.env['mrp.workcenter'].browse(per_workcenter)
            closed = workcenters._get_unavailability_intervals(start_date, end_date)
            blocked = workcenters._schedule_blocked_periods(start_date, end_date)
            for workcenter in workcenters:
                per_workcenter[workcenter.id] = [
                    {'start': interval[0].astimezone(UTC).replace(tzinfo=None),
                     'stop': interval[1].astimezone(UTC).replace(tzinfo=None)}
                    for interval in closed.get(workcenter.id, [])
                ] + [{'start': start, 'stop': stop} for start, stop in blocked.get(workcenter.id, [])]
            visit(rows)
        return rows

    @api.model
    def _gantt_progress_bar(self, field, res_ids, start, stop):
        """ Load of the work centers in the visible period. """
        if field != 'workcenter_id':
            return super()._gantt_progress_bar(field, res_ids, start, stop)
        workcenters = self.env['mrp.workcenter'].browse(res_ids)
        planned, available = workcenters._schedule_load([(start, stop)])
        result = {}
        for workcenter in workcenters:
            hours, capacity = planned[workcenter.id][0], available[workcenter.id][0]
            result[workcenter.id] = {
                'value': round(hours, 2),
                'max': round(capacity, 2),
                'label': self.env._("%(planned)s h planned / %(available)s h available",
                                    planned=round(hours, 1), available=round(capacity, 1)),
            }
        return result

    @api.model
    def _schedule_late_domain(self):
        """ Work orders behind their plan: not started at their start, or not finished at their end. """
        now = fields.Datetime.now()
        return Domain([('production_state', 'not in', ('draft', 'done', 'cancel'))]) & (
            Domain([('state', 'in', MOVABLE_STATES), ('date_start', '<', now - timedelta(minutes=1))])
            | Domain([('state', '=', 'progress'), ('date_finished', '<', now)])
        )

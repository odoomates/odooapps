import hashlib

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL, format_datetime

from .mrp_workorder import MOVABLE_STATES
from .schedule_tools import lock_records

ACTIVE_STATES = ('confirmed', 'progress', 'to_close')
STATE_COLORS = {'draft': 8, 'confirmed': 4, 'progress': 3, 'to_close': 2, 'done': 10, 'cancel': 0}


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    schedule_locked = fields.Boolean(compute='_compute_schedule_locked', string="Cannot Be Moved")
    schedule_color = fields.Integer(compute='_compute_schedule_color')
    schedule_stamp = fields.Char(compute='_compute_schedule_stamp')
    schedule_progress = fields.Float(compute='_compute_schedule_progress', string="Progress (%)")
    schedule_is_late = fields.Boolean(
        compute='_compute_schedule_is_late', search='_search_schedule_is_late', string="Order Late",
        help="The planned end is after the deadline, or the deadline is over.")
    schedule_to_plan = fields.Boolean(
        compute='_compute_schedule_to_plan', search='_search_schedule_to_plan', string="Work Orders to Plan")
    schedule_component_order_ids = fields.Many2many(
        'mrp.production', compute='_compute_schedule_component_order_ids', string="Component Orders",
        help="Manufacturing orders that produce components of this one.")
    schedule_alerts = fields.Json(compute='_compute_schedule_alerts')
    schedule_alert_level = fields.Selection([
        ('warning', 'Warning'),
        ('danger', 'Problem'),
    ], compute='_compute_schedule_alerts', string="Alert Level")
    schedule_alert_text = fields.Text(compute='_compute_schedule_alerts', string="Alerts")

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends('state', 'workorder_ids.state')
    def _compute_schedule_locked(self):
        for order in self:
            order.schedule_locked = not order._schedule_is_movable()

    @api.depends('state')
    def _compute_schedule_color(self):
        for order in self:
            order.schedule_color = STATE_COLORS.get(order.state, 0)

    @api.depends('date_start', 'date_finished', 'workorder_ids.schedule_stamp')
    def _compute_schedule_stamp(self):
        for order in self:
            parts = [str(order.date_start), str(order.date_finished)]
            parts += [f'{wo.id}:{wo.schedule_stamp}' for wo in order.workorder_ids.sorted('id')]
            order.schedule_stamp = hashlib.sha256(' '.join(parts).encode()).hexdigest()[:16]

    @api.depends('state', 'qty_produced', 'product_qty', 'workorder_ids.state', 'workorder_ids.duration',
                 'workorder_ids.duration_expected')
    def _compute_schedule_progress(self):
        for order in self:
            workorders = order.workorder_ids.filtered(lambda wo: wo.state != 'cancel')
            expected = sum(workorders.mapped('duration_expected'))
            if order.state == 'done':
                order.schedule_progress = 100
            elif expected:
                done = sum(
                    wo.duration_expected if wo.state == 'done' else min(wo.duration, wo.duration_expected)
                    for wo in workorders)
                order.schedule_progress = done * 100 / expected
            else:
                order.schedule_progress = order.qty_produced * 100 / order.product_qty if order.product_qty else 0

    @api.depends('state', 'date_deadline', 'date_finished')
    def _compute_schedule_is_late(self):
        now = fields.Datetime.now()
        for order in self:
            deadline = order.date_deadline
            order.schedule_is_late = bool(
                deadline and order.state in ACTIVE_STATES
                and (deadline < now or (order.date_finished and deadline < order.date_finished)))

    def _search_schedule_is_late(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return Domain([('state', 'in', ACTIVE_STATES), ('date_deadline', '!=', False)]) & (
            Domain('date_deadline', '<', fields.Datetime.now())
            | Domain.custom(to_sql=lambda table: SQL("%s < %s", table.date_deadline, table.date_finished)))

    @api.depends('state', 'workorder_ids.state', 'workorder_ids.date_start')
    def _compute_schedule_to_plan(self):
        for order in self:
            order.schedule_to_plan = order.state in ACTIVE_STATES and any(
                wo.state in MOVABLE_STATES and not wo.date_start for wo in order.workorder_ids)

    def _search_schedule_to_plan(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return [('state', 'in', ACTIVE_STATES), ('workorder_ids', 'any', [
            ('state', 'in', MOVABLE_STATES), ('date_start', '=', False)])]

    @api.depends('production_group_id.child_ids.production_ids.state')
    def _compute_schedule_component_order_ids(self):
        for order in self:
            order.schedule_component_order_ids = order._get_children().filtered(
                lambda child: child.state not in ('done', 'cancel'))

    @api.depends('workorder_ids.schedule_alerts', 'schedule_is_late', 'components_availability_state',
                 'schedule_to_plan', 'production_group_id.child_ids.production_ids.date_finished')
    def _compute_schedule_alerts(self):
        alerts = self._schedule_get_alerts()
        for order in self:
            order_alerts = alerts.get(order._origin.id) or []
            levels = {alert['level'] for alert in order_alerts}
            order.schedule_alerts = order_alerts or False
            order.schedule_alert_level = 'danger' if 'danger' in levels else 'warning' if 'warning' in levels else False
            order.schedule_alert_text = '\n'.join(alert['label'] for alert in order_alerts) or False

    def _schedule_get_alerts(self):
        """ Same as on the work orders: their conflicts and broken dependencies, and the state of the order. """
        alerts = {order.id: [] for order in self._origin}
        workorders = self._origin.workorder_ids
        workorder_alerts = workorders._schedule_get_alerts()
        for order in self._origin:
            for workorder in order.workorder_ids:
                alerts[order.id] += [
                    {**alert, 'label': f"{workorder.name}: {alert['label']}"}
                    for alert in workorder_alerts[workorder.id] if alert['level'] == 'danger'
                ]
            if order.state not in ACTIVE_STATES:
                continue
            blockers = order.schedule_component_order_ids.filtered(
                lambda child: child.date_finished and order.date_start and child.date_finished > order.date_start)
            if blockers:
                alerts[order.id].append({
                    'code': 'dependency', 'icon': 'link_off', 'level': 'danger',
                    'label': self.env._("Starts before the end of: %s", ', '.join(blockers.mapped('name'))),
                })
            if order.components_availability_state in ('unavailable', 'late'):
                alerts[order.id].append({
                    'code': 'components', 'icon': 'deployed_code', 'level': 'warning',
                    'label': self.env._("Components: %s", order.components_availability),
                })
            if order.schedule_is_late:
                alerts[order.id].append({
                    'code': 'late', 'icon': 'schedule', 'level': 'warning', 'label': order._schedule_late_label(),
                })
        return alerts

    def _schedule_late_label(self):
        self.ensure_one()
        return self.env._(
            "The order is late: deadline %(deadline)s, planned end %(end)s",
            deadline=format_datetime(self.env, self.date_deadline, dt_format='short'),
            end=format_datetime(self.env, self.date_finished, dt_format='short'))

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _schedule_label(self):
        self.ensure_one()
        return self.name

    def _schedule_is_movable(self):
        self.ensure_one()
        return self.state in ('draft', 'confirmed', 'progress', 'to_close') and all(
            wo.state in (*MOVABLE_STATES, 'cancel') for wo in self.workorder_ids)

    def _schedule_check_movable(self):
        for order in self:
            if not order._schedule_is_movable():
                raise UserError(self.env._(
                    "%s is started or finished: it cannot be moved anymore. Its other work orders can be moved in "
                    "the schedule of the work orders.", order.name))

    def _schedule_lock(self, expected=None):
        lock_records(self, expected)

    # ------------------------------------------------------------------
    # Planning
    # ------------------------------------------------------------------

    def _schedule_plan_forward(self, start=None):
        """ Plan the work orders of the order that are not planned, from a time or as soon as possible. """
        self.ensure_one()
        if start:
            self.date_start = max(start, fields.Datetime.now())
        self.button_plan(as_soon_as_possible=not start)

    def _schedule_plan_backward(self):
        """ Plan the work orders of the order that are not planned, the last one first, as late as possible
        to be ready at the deadline. """
        self.ensure_one()
        if not self.date_deadline:
            raise UserError(self.env._("the order has no deadline"))
        if self.date_deadline <= fields.Datetime.now():
            raise UserError(self.env._("the deadline is over"))
        self._link_workorders_and_moves()
        todo = self.workorder_ids.filtered(lambda wo: wo.state in MOVABLE_STATES and not wo.is_planned)
        while todo:
            for workorder in todo.filtered(lambda wo: not wo.needed_by_workorder_ids & todo):
                latest = min(workorder.needed_by_workorder_ids.filtered('date_start').mapped('date_start')
                             + [self.date_deadline])
                workorder._schedule_place_backward(latest)
                todo -= workorder
        self.message_post(
            body=self.env._("The manufacturing order has been planned backwards from its deadline."),
            subtype_id=self.env.ref('mrp.mt_mo_state').id)

    def schedule_plan(self, start=None, backward=False, expected=None):
        """ Plan orders. The ones that cannot be planned are left as they were.

        :param start: plan from this time (UTC) instead of as soon as possible
        :param bool backward: plan backwards from the deadline of each order
        :return: ``{'planned': number, 'errors': [messages]}``
        """
        self._schedule_lock(expected)
        start = fields.Datetime.to_datetime(start)
        planned, errors = 0, []
        for order in self:
            try:
                if not order.schedule_to_plan:
                    raise UserError(self.env._("there is no work order to plan"))
                with self.env.cr.savepoint():
                    if backward:
                        order._schedule_plan_backward()
                    else:
                        order._schedule_plan_forward(start)
                planned += 1
            except UserError as error:
                errors.append(self.env._("%(order)s: %(reason)s", order=order.name, reason=error.args[0]))
        return {'planned': planned, 'errors': errors}

    def schedule_move(self, start, expected=None):
        """ Move an order: its work orders are planned again from the new start, on their work centers. """
        self.ensure_one()
        self.workorder_ids._schedule_lock()
        self._schedule_lock(expected)
        self._schedule_check_movable()
        start = max(fields.Datetime.to_datetime(start), fields.Datetime.now())
        workorders = self.workorder_ids.filtered(lambda wo: wo.state in MOVABLE_STATES)
        planned = workorders.filtered('date_start')
        planned.action_unplan()
        self.date_start = start
        planned._action_plan(from_date=start, alternative=False)
        return True

    def schedule_replan(self, expected=None):
        """ Plan the work orders that are not started again, as soon as possible. """
        self._schedule_lock(expected)
        workorders = self.workorder_ids.filtered(lambda wo: wo._schedule_is_movable())
        if not workorders:
            raise UserError(self.env._("There is no work order to plan again."))
        workorders.schedule_replan()
        return {'planned': len(workorders.production_id), 'errors': []}

    def schedule_replan_backward(self, expected=None):
        """ Plan the orders again, backwards from their deadline. """
        self._schedule_lock(expected)
        self._schedule_check_movable()
        planned, errors = 0, []
        for order in self:
            try:
                with self.env.cr.savepoint():
                    order.workorder_ids.filtered('date_start').action_unplan()
                    order._schedule_plan_backward()
                planned += 1
            except UserError as error:
                errors.append(self.env._("%(order)s: %(reason)s", order=order.name, reason=error.args[0]))
        return {'planned': planned, 'errors': errors}

    def schedule_unplan(self, expected=None):
        self._schedule_lock(expected)
        self._schedule_check_movable()
        planned = self.workorder_ids.filtered(lambda wo: wo.date_start and wo.state in MOVABLE_STATES)
        planned.action_unplan()
        for order in planned.production_id:
            order.message_post(body=self.env._("The manufacturing order has been unplanned."))
        return {'planned': len(planned.production_id), 'errors': []}

    @api.model
    def schedule_unplanned(self, search='', limit=60):
        """ Orders with work orders to plan, for the side panel of the Gantt. """
        domain = Domain('schedule_to_plan', '=', True) & Domain('company_id', 'in', self.env.companies.ids)
        if search:
            domain &= Domain('name', 'ilike', search) | Domain('product_id', 'ilike', search) \
                | Domain('origin', 'ilike', search)
        orders = self.search(domain, order='priority desc, date_deadline, date_start, id', limit=limit)
        return {
            'length': self.search_count(domain) if len(orders) == limit else len(orders),
            'orders': [{
                'id': order.id,
                'name': order.name,
                'product': order.product_id.display_name,
                'quantity': order.product_qty,
                'uom': order.uom_id.name,
                'priority': order.priority == '1',
                'deadline': fields.Datetime.to_string(order.date_deadline) or False,
                'is_late': order.schedule_is_late,
                'stamp': order.schedule_stamp,
                'workorders': [{
                    'id': workorder.id,
                    'name': workorder.name,
                    'workcenter': workorder.workcenter_id.name,
                    'duration': workorder.duration_expected,
                    'stamp': workorder.schedule_stamp,
                } for workorder in order.workorder_ids
                    if workorder.state in MOVABLE_STATES and not workorder.date_start],
            } for order in orders],
        }

    # ------------------------------------------------------------------
    # Actions on a selection of orders
    # ------------------------------------------------------------------

    def _schedule_notify(self, result):
        """ Tell what was planned, and why the other orders were not. """
        lines = []
        if result['planned']:
            lines.append(self.env._("%s orders planned.", result['planned']))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': '\n'.join(lines + result['errors']),
                'type': 'warning' if result['errors'] else 'success',
                'sticky': bool(result['errors']),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_schedule_replan(self):
        return self._schedule_notify(self.schedule_replan())

    def action_schedule_backward(self):
        return self._schedule_notify(self.schedule_replan_backward())

    def action_schedule_unplan(self):
        self.schedule_unplan()
        return True

from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_maintenance_mrp import uninstall_hook


@tagged('post_install', '-at_install')
class TestMaintenanceMrp(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context={**cls.env.context, 'tracking_disable': True, 'tz': 'UTC'})
        calendar = cls.env['resource.calendar'].create({
            'name': 'Every day 8-16',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': 8, 'hour_to': 16}) for day in range(7)],
        })
        cls.env.company.tz = 'UTC'
        cls.drill = cls.env['mrp.workcenter'].create({'name': 'Drill', 'resource_calendar_id': calendar.id})
        cls.lathe = cls.env['mrp.workcenter'].create({'name': 'Lathe', 'resource_calendar_id': calendar.id})
        (cls.drill | cls.lathe).resource_id.tz = 'UTC'
        cls.machine = cls.env['maintenance.equipment'].create({'name': 'Machine', 'workcenter_id': cls.drill.id})
        cls.counter = cls.env['om.maintenance.counter'].create({
            'equipment_id': cls.machine.id, 'type_id': cls.env.ref('om_maintenance_plan.counter_type_hours').id})
        cls.productive = cls.env['mrp.workcenter.productivity.loss'].search([('loss_type', '=', 'productive')], limit=1)
        Loss = cls.env['mrp.workcenter.productivity.loss']
        cls.performance = Loss.search([('loss_type', '=', 'performance')], limit=1)
        cls.breakdown = Loss.search([('loss_type', '=', 'availability')], limit=1)
        cls.product = cls.env['product.product'].create({'name': 'Part', 'is_storable': True})
        cls.bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.product.product_tmpl_id.id,
            'operation_ids': [Command.create({
                'name': 'Drill', 'workcenter_id': cls.drill.id, 'time_mode': 'manual', 'time_cycle_manual': 60})],
        })
        cls.now = fields.Datetime.now().replace(microsecond=0)

    def _start_counter(self, feed='time', value=100, days_ago=10, **values):
        self.env['om.maintenance.counter.reading'].create({
            'counter_id': self.counter.id, 'value': value, 'date': self.now - timedelta(days=days_ago)})
        self.counter.write({'feed': feed, **values})
        # the start made now is moved back, to count what the test logs in the past
        start = self.counter.reading_ids.sorted('id')[-1]
        start.date = self.now - timedelta(days=days_ago)
        return start

    def _log(self, days_ago, hours, loss=None, workorder=None, offset=0):
        start = self.now - timedelta(days=days_ago) + timedelta(hours=offset)
        return self.env['mrp.workcenter.productivity'].create({
            'workcenter_id': self.drill.id, 'loss_id': (loss or self.productive).id,
            'workorder_id': workorder.id if workorder else False,
            'date_start': start, 'date_end': start + timedelta(hours=hours)})

    def _order(self, quantity=1):
        order = self.env['mrp.production'].create({
            'product_id': self.product.id, 'product_qty': quantity, 'bom_id': self.bom.id})
        order.action_confirm()
        return order

    def test_running_time_and_corrections(self):
        self._start_counter()
        log = self._log(5, 4)
        self._log(4, 1, self.performance)
        self._log(4, 3, self.breakdown, offset=2)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 105)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 105, msg="read again, not added again")
        self.assertEqual(len(self.counter.reading_ids.filtered('is_auto')), 2)
        log.date_end = log.date_start + timedelta(hours=2)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 103)
        log.unlink()
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 101)
        self.assertEqual(len(self.counter.reading_ids.filtered('is_auto')), 1)

    def test_operators_together_count_once(self):
        self._start_counter()
        workorder = self._order().workorder_ids
        self._log(3, 4, workorder=workorder)
        self._log(3, 4, workorder=workorder, offset=2)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 106)

    def test_typed_reading_is_right(self):
        self._start_counter()
        self._log(5, 4)
        self._log(2, 3)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 107)
        self.env['om.maintenance.counter.reading'].create({
            'counter_id': self.counter.id, 'value': 150, 'date': self.now - timedelta(days=3)})
        self.assertAlmostEqual(self.counter.total, 153)

    def test_only_from_the_start(self):
        self._log(20, 8)
        self.counter.feed = 'time'
        self.counter._refresh_feed()
        self.assertEqual(self.counter.total, 0, "work before the link is not counted")

    def test_quantity_made(self):
        self._start_counter(feed='quantity', value=0, feed_factor=0.5)
        order = self._order(8)
        order.workorder_ids.button_finish()
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 4)
        order.workorder_ids.with_context(allow_qty_change=True).qty_produced = 6
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 3)

    def test_other_workcenter(self):
        self._start_counter()
        self._log(5, 4)
        self.machine.workcenter_id = self.lathe
        self.assertAlmostEqual(self.counter.total, 104)
        self._log(1, 9)
        self.counter._refresh_feed()
        self.assertAlmostEqual(self.counter.total, 104, msg="the old work center no longer counts")

    def test_plan_by_running_time(self):
        self._start_counter(value=0)
        plan = self.env['om.maintenance.plan'].create({
            'name': 'Every 10 h', 'equipment_id': self.machine.id, 'trigger_mode': 'counter',
            'counter_type_id': self.counter.type_id.id, 'counter_interval': 10, 'lead_days': 0})
        self.assertFalse(plan.line_ids._create_due_requests())
        self._log(2, 11)
        plan.action_create_due_requests()
        request = plan.line_ids.open_request_id
        self.assertEqual(request.workcenter_id, self.drill)
        self._log(0.2, 1)
        request.state = 'done'
        self.assertAlmostEqual(request.plan_closed_counter, 12)
        self.assertAlmostEqual(plan.line_ids.next_counter, 22)

    def _request(self, start='2026-06-01 08:00:00', end='2026-06-01 12:00:00', **values):
        return self.env['maintenance.request'].create({
            'name': 'Service', 'equipment_id': self.machine.id, 'maintenance_type': 'preventive',
            'schedule_date': start, 'schedule_end': end, **values})

    @freeze_time('2026-06-01 07:00:00')
    def test_orders_planned_after_maintenance(self):
        request = self._request()
        workorder = self._order().workorder_ids
        workorder.production_id.button_plan()
        self.assertEqual(workorder.date_start, datetime(2026, 6, 1, 12))
        # moved: the time follows
        request.write({'schedule_date': '2026-06-02 08:00:00', 'schedule_end': '2026-06-02 12:00:00'})
        workorder.action_replan()
        workorder.production_id.button_unplan()
        workorder.production_id.button_plan()
        self.assertEqual(workorder.date_start, datetime(2026, 6, 1, 8))
        request.write({'schedule_date': '2026-06-01 08:00:00', 'schedule_end': '2026-06-01 12:00:00'})
        self.assertEqual(request.workcenter_conflict_count, 1)
        self.assertEqual(workorder.date_start, datetime(2026, 6, 1, 8), "a planned order is shown, not moved")

    def test_time_released(self):
        with freeze_time('2026-06-01 07:00:00'):
            request = self._request()
            leave = request.workcenter_leave_id
            self.assertEqual((leave.resource_id, leave.count_as), (self.drill.resource_id, 'absence'))
            request.cancel_equipment_request()
            self.assertFalse(leave.exists())
            request.reset_equipment_request()
            self.assertEqual(request.workcenter_leave_id.date_to, datetime(2026, 6, 1, 12))
        with freeze_time('2026-06-01 09:00:00'):
            request.state = 'done'
            self.assertEqual(request.workcenter_leave_id.date_to, datetime(2026, 6, 1, 9))
        with freeze_time('2026-06-01 07:00:00'):
            early = self._request()
            leave = early.workcenter_leave_id
            early.state = 'done'
            self.assertFalse(leave.exists())
            deleted = self._request()
            leave = deleted.workcenter_leave_id
            deleted.unlink()
            self.assertFalse(leave.exists())

    def test_what_takes_time(self):
        self.assertFalse(self._request(maintenance_type='corrective').workcenter_leave_id)
        request = self._request(block_workcenter=False)
        self.assertFalse(request.workcenter_leave_id)
        request.block_workcenter = True
        self.assertTrue(request.workcenter_leave_id)
        self.machine.workcenter_id = self.lathe
        self.assertEqual(request.workcenter_leave_id.resource_id, self.lathe.resource_id)
        self.machine.workcenter_id = False
        self.assertFalse(request.workcenter_leave_id)
        free = self.env['maintenance.equipment'].create({'name': 'Laptop'})
        self.assertFalse(self._request(equipment_id=free.id).workcenter_leave_id)

    @freeze_time('2026-06-01 07:00:00')
    def test_uninstall_releases_time(self):
        leave = self._request().workcenter_leave_id
        self.assertTrue(leave)
        uninstall_hook(self.env)
        self.assertFalse(leave.exists())

    def test_request_from_blocked_workcenter(self):
        operator = new_test_user(self.env, 'mrp_operator', groups='mrp.group_mrp_user')
        if 'hr.employee' in self.env:
            # with Maintenance - HR a request belongs to the employee of the user
            self.env['hr.employee'].create({'name': operator.name, 'user_id': operator.id})
        log = self.env['mrp.workcenter.productivity'].with_user(operator).create({
            'workcenter_id': self.drill.id, 'loss_id': self.breakdown.id, 'description': 'Smoke'})
        action = log.button_block_and_request()
        self.assertEqual(self.drill.working_state, 'blocked')
        request = self.env['maintenance.request'].with_user(operator).with_context(**action['context']).create({})
        self.assertEqual((request.workcenter_id, request.equipment_id), (self.drill, self.machine))
        self.assertIn('Smoke', request.description)
        self.assertEqual(request.maintenance_type, 'corrective')
        request.action_unblock_workcenter()
        self.assertEqual(self.drill.working_state, 'normal')
        with self.assertRaises(UserError):
            request.action_unblock_workcenter()

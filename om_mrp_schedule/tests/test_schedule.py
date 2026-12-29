from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import ScheduleCommon


@tagged('post_install', '-at_install')
class TestSchedule(ScheduleCommon):

    def _leaves(self, workcenters):
        return self.env['resource.calendar.leaves'].search([('resource_id', 'in', workcenters.resource_id.ids)])

    # ------------------------------------------------------------------
    # Move
    # ------------------------------------------------------------------

    def test_plan_from_date(self):
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        self.assertPlace(cutting, self.at(0, 8), self.at(0, 9))
        self.assertPlace(assembly, self.at(0, 9), self.at(0, 11))
        self.assertEqual((order.date_start, order.date_finished), (self.at(0, 8), self.at(0, 11)))
        self.assertFalse(order.schedule_to_plan)

    def test_move_keeps_duration(self):
        """ The end follows the working hours, the expected duration does not change. """
        order = self._planned_order(self.at(0, 8))
        assembly = order.workorder_ids[1]
        assembly.schedule_move(start=self.at(0, 11), expected={assembly.id: assembly.schedule_stamp})
        self.assertPlace(assembly, self.at(0, 11), self.at(0, 14))
        self.assertEqual(assembly.duration_expected, 120)
        self.assertEqual(order.date_finished, self.at(0, 14))

    def test_move_to_closed_time(self):
        """ Dropped while the work center is closed, at its closing time or on its time off: next opening. """
        order = self._planned_order(self.at(0, 8))
        assembly = order.workorder_ids[1]
        for start in (self.at(0, 17), self.at(0, 20), self.at(1, 5)):
            assembly.schedule_move(start=start)
            self.assertPlace(assembly, self.at(1, 8), self.at(1, 10))
        assembly.schedule_move(start=self.at(5, 9))
        self.assertPlace(assembly, self.at(7, 8), self.at(7, 10))
        self.env['resource.calendar.leaves'].create({
            'name': 'Repair', 'resource_id': self.bench.resource_id.id, 'calendar_id': self.calendar.id,
            'date_from': self.at(2, 0), 'date_to': self.at(3, 0)})
        assembly.schedule_move(start=self.at(2, 9))
        self.assertPlace(assembly, self.at(3, 8), self.at(3, 10))

    def test_move_to_the_past(self):
        order = self._planned_order(self.at(0, 8))
        cutting = order.workorder_ids[0]
        cutting.schedule_move(start=self.at(-30, 8))
        self.assertGreaterEqual(cutting.date_start, fields.Datetime.now() - timedelta(minutes=1))

    def test_move_to_alternative(self):
        """ Half the speed: twice the time, and the calendar of the first work center is free again. """
        order = self._planned_order(self.at(0, 8))
        cutting = order.workorder_ids[0]
        cutting.schedule_move(workcenter_id=self.saw_2.id)
        self.assertEqual(cutting.duration_expected, 120)
        self.assertPlace(cutting, self.at(0, 8), self.at(0, 10), self.saw_2)
        self.assertFalse(self._leaves(self.saw))
        self.assertEqual(len(self._leaves(self.saw_2)), 1)
        # and back, although the alternative does not list the first one
        cutting.schedule_move(start=self.at(1, 8), workcenter_id=self.saw.id)
        self.assertEqual(cutting.duration_expected, 60)
        self.assertPlace(cutting, self.at(1, 8), self.at(1, 9), self.saw)

    def test_move_to_wrong_workcenter(self):
        order = self._planned_order(self.at(0, 8))
        with self.assertRaisesRegex(UserError, 'Possible work centers: Saw, Saw 2'):
            order.workorder_ids[0].schedule_move(workcenter_id=self.bench.id)
        with self.assertRaisesRegex(UserError, 'Possible work centers: Saw, Saw 2'):
            order.workorder_ids[0].schedule_followers(workcenter_id=self.bench.id)

    def test_started_or_done_cannot_move(self):
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        cutting.button_start()
        self.assertTrue(cutting.schedule_locked)
        place = cutting.date_start, cutting.date_finished
        for method, kwargs in (
            ('schedule_move', {'start': self.at(1, 8)}), ('schedule_resize', {'stop': self.at(1, 8)}),
            ('schedule_replan', {}), ('schedule_unplan', {}),
        ):
            with self.assertRaisesRegex(UserError, 'started or finished'):
                getattr(cutting, method)(**kwargs)
        with self.assertRaisesRegex(UserError, 'started or finished'):
            order.schedule_move(self.at(1, 8))
        self.assertEqual((cutting.date_start, cutting.date_finished), place)
        # the next operation still can
        assembly.schedule_move(start=self.at(1, 8))
        self.assertPlace(assembly, self.at(1, 8), self.at(1, 10))
        cutting.button_finish()
        with self.assertRaisesRegex(UserError, 'started or finished'):
            cutting.schedule_move(start=self.at(1, 8))

    def test_resize(self):
        order = self._planned_order(self.at(0, 8))
        assembly = order.workorder_ids[1]
        assembly.schedule_resize(stop=self.at(0, 14))
        self.assertEqual(assembly.duration_expected, 240)
        self.assertPlace(assembly, self.at(0, 9), self.at(0, 14))
        assembly.schedule_resize(start=self.at(0, 10))
        self.assertEqual(assembly.duration_expected, 180)
        self.assertPlace(assembly, self.at(0, 10), self.at(0, 14))
        with self.assertRaisesRegex(UserError, 'closed'):
            assembly.schedule_resize(start=self.at(0, 12), stop=self.at(0, 13))

    # ------------------------------------------------------------------
    # Following work orders
    # ------------------------------------------------------------------

    def test_move_alone(self):
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        cutting.schedule_move(start=self.at(0, 14))
        self.assertPlace(assembly, self.at(0, 9), self.at(0, 11))
        self.assertTrue(assembly.schedule_broken_dependency)
        self.assertEqual([alert['code'] for alert in assembly.schedule_alerts if alert['level'] == 'danger'],
                         ['dependency'])

    def test_move_with_followers(self):
        """ The working time between the two operations is kept: one hour, also over a night. """
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        assembly.schedule_move(start=self.at(0, 10))
        self.assertEqual(cutting.schedule_followers(), {assembly.id: assembly.schedule_stamp})
        cutting.schedule_move(start=self.at(0, 15), follow=True)
        self.assertPlace(cutting, self.at(0, 15), self.at(0, 16))
        # one hour later is the closing time: the next morning
        self.assertPlace(assembly, self.at(1, 8), self.at(1, 10))
        self.assertFalse(assembly.schedule_broken_dependency)
        cutting.schedule_move(start=self.at(0, 8), follow=True)
        self.assertPlace(assembly, self.at(0, 10), self.at(0, 12))

    def test_followers_take_free_time(self):
        order, other = self._planned_order(self.at(0, 8)), self._planned_order(self.at(1, 8))
        self.assertPlace(other.workorder_ids[1], self.at(1, 9), self.at(1, 11))
        order.workorder_ids[0].schedule_move(start=self.at(1, 9), follow=True)
        self.assertPlace(order.workorder_ids[1], self.at(1, 11), self.at(1, 14))
        self.assertFalse(order.workorder_ids[1].schedule_has_conflict)

    # ------------------------------------------------------------------
    # Two planners
    # ------------------------------------------------------------------

    def test_changed_in_the_meantime(self):
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        seen = {cutting.id: cutting.schedule_stamp, assembly.id: assembly.schedule_stamp}
        order_seen = {str(order.id): order.schedule_stamp}
        assembly.schedule_move(start=self.at(1, 8))
        for method, records, args, kwargs in (
            ('schedule_move', assembly, [self.at(2, 8)], {'expected': seen}),
            ('schedule_resize', assembly, [], {'stop': self.at(2, 8), 'expected': seen}),
            ('schedule_replan', assembly, [], {'expected': seen}),
            ('schedule_unplan', assembly, [], {'expected': seen}),
            ('schedule_move', cutting, [self.at(2, 8)], {'expected': seen, 'follow': True}),
            ('schedule_move', order, [self.at(2, 8)], {'expected': order_seen}),
            ('schedule_replan', order, [], {'expected': order_seen}),
            ('schedule_replan_backward', order, [], {'expected': order_seen}),
            ('schedule_unplan', order, [], {'expected': order_seen}),
        ):
            with self.assertRaisesRegex(UserError, 'in the meantime'):
                getattr(records, method)(*args, **kwargs)
        self.assertPlace(assembly, self.at(1, 8), self.at(1, 10))
        # the cutting did not change: it moves without its follower
        cutting.schedule_move(start=self.at(0, 10), expected=seen)
        self.assertPlace(cutting, self.at(0, 10), self.at(0, 11))

    # ------------------------------------------------------------------
    # Plan, unplan, replan, backwards
    # ------------------------------------------------------------------

    def test_plan_one_workorder(self):
        """ One operation of an order that is not planned goes exactly where it is dropped. """
        order = self._order()
        cutting, assembly = order.workorder_ids
        cutting.schedule_move(start=self.at(0, 10), workcenter_id=self.saw_2.id, expected={
            cutting.id: cutting.schedule_stamp})
        self.assertPlace(cutting, self.at(0, 10), self.at(0, 12), self.saw_2)
        self.assertTrue(order.schedule_to_plan)
        self.assertIn(order, self.env['mrp.production'].search([('schedule_to_plan', '=', True)]))
        panel = self.env['mrp.production'].schedule_unplanned(search=order.name)
        self.assertEqual([wo['id'] for wo in panel['orders'][0]['workorders']], assembly.ids)

    def test_unplan(self):
        order = self._planned_order(self.at(0, 8))
        order.schedule_unplan()
        self.assertFalse(order.workorder_ids.filtered('date_start'))
        self.assertFalse(self._leaves(self.saw | self.bench))
        self.assertTrue(order.schedule_to_plan)

    def test_replan(self):
        """ Two work orders at the same time are separated. """
        order, other = self._planned_order(self.at(0, 8)), self._planned_order(self.at(1, 8))
        other.workorder_ids[0].schedule_move(start=self.at(0, 8))
        conflicts = self.env['mrp.workorder'].search([('schedule_has_conflict', '=', True)])
        self.assertLessEqual(order.workorder_ids[0] | other.workorder_ids[0], conflicts)
        self.assertEqual(other.workorder_ids[0].schedule_alert_level, 'danger')
        other.workorder_ids[0].schedule_replan()
        self.assertPlace(other.workorder_ids[0], self.at(0, 9), self.at(0, 10))
        self.assertFalse(other.workorder_ids[0].schedule_has_conflict)
        self.assertNotIn(
            other.workorder_ids[0], self.env['mrp.workorder'].search([('schedule_has_conflict', '=', True)]))

    def test_move_order(self):
        order = self._planned_order(self.at(0, 8))
        cutting, assembly = order.workorder_ids
        cutting.schedule_move(workcenter_id=self.saw_2.id, follow=True)
        order.schedule_move(self.at(2, 8), expected={order.id: order.schedule_stamp})
        self.assertPlace(cutting, self.at(2, 8), self.at(2, 10), self.saw_2)
        self.assertPlace(assembly, self.at(2, 10), self.at(2, 12))
        self.assertEqual((order.date_start, order.date_finished), (self.at(2, 8), self.at(2, 12)))

    def test_backward(self):
        order = self._order(date_deadline=self.at(1, 9))
        result = order.schedule_plan(backward=True)
        self.assertEqual(result, {'planned': 1, 'errors': []})
        cutting, assembly = order.workorder_ids
        self.assertPlace(assembly, self.at(0, 16), self.at(1, 9))
        self.assertPlace(cutting, self.at(0, 15), self.at(0, 16))
        self.assertFalse(order.schedule_is_late)
        # the time is taken: the next one ends before it
        other = self._order(date_deadline=self.at(1, 9))
        other.schedule_plan(backward=True)
        self.assertPlace(other.workorder_ids[1], self.at(0, 14), self.at(0, 16))
        self.assertPlace(other.workorder_ids[0], self.at(0, 13), self.at(0, 14), self.saw)
        self.assertFalse((order | other).workorder_ids.filtered('schedule_alert_level').filtered(
            lambda wo: wo.schedule_alert_level == 'danger'))

    def test_backward_impossible(self):
        """ The orders that cannot be planned stay as they were, the others are planned. """
        no_deadline, over = self._order(), self._order(date_deadline=self.at(-30, 9))
        good = self._planned_order(self.at(0, 8), date_deadline=self.at(4, 17))
        short = self._planned_order(self.at(0, 8), date_deadline=fields.Datetime.now() + timedelta(minutes=30))
        places = short.workorder_ids.mapped('schedule_stamp')
        result = (no_deadline | over | good | short).schedule_replan_backward()
        self.assertEqual(result['planned'], 1)
        self.assertEqual(len(result['errors']), 3)
        self.assertPlace(good.workorder_ids[1], self.at(4, 15), self.at(4, 17))
        self.assertEqual(short.workorder_ids.mapped('schedule_stamp'), places)
        self.assertEqual(len(short.workorder_ids.leave_id), 2)

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def test_late_order(self):
        order = self._planned_order(self.at(0, 8), date_deadline=self.at(0, 12))
        self.assertFalse(order.schedule_is_late)
        order.workorder_ids[1].schedule_move(start=self.at(1, 8))
        self.assertTrue(order.schedule_is_late)
        self.assertIn('late', [alert['code'] for alert in order.workorder_ids[1].schedule_alerts])
        self.assertIn(order, self.env['mrp.production'].search([('schedule_is_late', '=', True)]))
        self.assertLessEqual(
            order.workorder_ids, self.env['mrp.workorder'].search([('schedule_is_late', '=', True)]))

    def test_missing_components(self):
        order = self._planned_order(self.at(2, 8))
        cutting = order.workorder_ids[0]
        self.assertTrue(cutting.schedule_missing_components)
        receipt = self.env['stock.move'].create({
            'product_id': self.component.id, 'uom_id': self.component.uom_id.id, 'product_uom_qty': 1,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': order.location_src_id.id,
            'picking_type_id': order.picking_type_id.warehouse_id.in_type_id.id, 'date': self.at(1, 8)})
        receipt._action_confirm()
        self.env.invalidate_all()
        self.assertFalse(cutting.schedule_missing_components, "Received the day before")
        cutting.schedule_move(start=self.at(0, 8))
        self.env.invalidate_all()
        self.assertTrue(cutting.schedule_missing_components, "Received the day after")
        self.assertIn(cutting, self.env['mrp.workorder'].search([('schedule_missing_components', '=', True)]))

    # ------------------------------------------------------------------
    # Load
    # ------------------------------------------------------------------

    def test_load(self):
        """ The hours of a work order are split between the days; the time off is not available. """
        self.bom.operation_ids[1].time_cycle_manual = 600
        self._planned_order(self.at(0, 16))
        self.env['resource.calendar.leaves'].create({
            'name': 'Repair', 'resource_id': self.bench.resource_id.id, 'calendar_id': self.calendar.id,
            'date_from': self.at(3, 0), 'date_to': self.at(4, 0)})
        days = [(self.at(day, 0), self.at(day + 1, 0)) for day in range(6)]
        planned, available = self.bench._schedule_load(days)
        self.assertEqual(planned[self.bench.id], [0, 8, 2, 0, 0, 0])
        self.assertEqual(available[self.bench.id], [8, 8, 8, 0, 8, 0])
        # the same hours when only a part of the work order is visible
        self.assertEqual(self.bench._schedule_load(days[2:3])[0][self.bench.id], [2])
        bar = self.env['mrp.workorder']._gantt_progress_bar(
            'workcenter_id', self.bench.ids, self.at(0, 0), self.at(7, 0))[self.bench.id]
        self.assertEqual((bar['value'], bar['max']), (10, 32))

    def test_dashboard(self):
        now = fields.Datetime.now().replace(microsecond=0)
        reason = self.env.ref('mrp.block_reason0')
        self.env['mrp.workcenter.productivity'].create([{
            'workcenter_id': self.saw.id, 'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': now - timedelta(days=3, hours=3), 'date_end': now - timedelta(days=3)}])
        order = self._planned_order(self.at(0, 8))
        order.workorder_ids[0].with_context(bypass_duration_calculation=True).write({
            'date_start': now - timedelta(days=2), 'date_finished': now - timedelta(days=1)})
        for _index in range(2):
            self.env['mrp.workcenter.productivity'].create({
                'workcenter_id': self.saw.id, 'loss_id': reason.id,
                'date_start': self.at(-21, 8), 'date_end': self.at(-21, 9)})
        data = self.env['mrp.workcenter'].schedule_dashboard(fields.Date.to_string(self.monday))
        self.assertEqual(len(data['periods']), 14)
        saw = next(wc for wc in data['workcenters'] if wc['id'] == self.saw.id)
        bench = next(wc for wc in data['workcenters'] if wc['id'] == self.bench.id)
        self.assertEqual(bench['cells'][0], {'planned': 2, 'available': 8, 'over': False})
        self.assertEqual(saw['late'], 1)
        self.assertEqual(saw['losses'], [{'id': reason.id, 'name': reason.name, 'hours': 2.0}])
        self.assertEqual(saw['oee'], self.saw.oee)
        weeks = self.env['mrp.workcenter'].schedule_dashboard(fields.Date.to_string(self.monday), 'week')
        self.assertEqual(len(weeks['periods']), 8)

    def test_gantt_data(self):
        order = self._planned_order(self.at(0, 8))
        self.env['mrp.workcenter.productivity'].create({
            'workcenter_id': self.bench.id, 'loss_id': self.env.ref('mrp.block_reason0').id,
            'date_start': self.at(1, 8), 'date_end': self.at(1, 10)})
        data = self.env['mrp.workorder'].get_gantt_data(
            [('production_id', '=', order.id)], ['workcenter_id', 'production_id'],
            {'display_name': {}, 'schedule_alerts': {}, 'schedule_stamp': {}},
            gantt_range={'start': fields.Datetime.to_string(self.at(0, 0)),
                         'stop': fields.Datetime.to_string(self.at(7, 0)), 'scale': 'week'},
            unavailability=True, progress_bar_fields=['workcenter_id'])
        self.assertEqual(data['length'], 2)
        self.assertIn(str(self.bench.id), data['progress_bars']['workcenter_id'])
        periods = {tuple(row['path']): row['unavailabilities'] for row in data['unavailabilities']}
        blocked = {'start': fields.Datetime.to_string(self.at(1, 8)), 'stop': fields.Datetime.to_string(self.at(1, 10))}
        self.assertIn(blocked, periods[(self.bench.id, order.id)])
        self.assertNotIn(blocked, periods[(self.saw.id, order.id)])

    def test_manufacturing_user(self):
        """ The rights of a manufacturing user are enough to plan. """
        user = self.env['res.users'].create({
            'name': 'Planner', 'login': 'schedule_planner', 'group_ids': [Command.set([
                self.env.ref('mrp.group_mrp_user').id, self.env.ref('mrp.group_mrp_routings').id])]})
        order = self._order(date_deadline=self.at(4, 17)).with_user(user)
        self.env.invalidate_all()
        order.schedule_plan(start=self.at(0, 8))
        order.workorder_ids[0].schedule_move(workcenter_id=self.saw_2.id, follow=True)
        order.schedule_replan_backward()
        order.schedule_unplan()
        self.assertTrue(order.env['mrp.workcenter'].schedule_dashboard()['workcenters'])
        self.assertTrue(order.env['mrp.production'].schedule_unplanned()['orders'])

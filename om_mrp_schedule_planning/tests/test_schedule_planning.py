from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.om_mrp_schedule.tests.common import ScheduleCommon


@tagged('post_install', '-at_install')
class TestSchedulePlanning(ScheduleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ann, cls.bob = cls.env['resource.resource'].create([
            {'name': name, 'resource_type': 'user', 'calendar_id': cls.calendar.id, 'tz': 'UTC'}
            for name in ('Ann', 'Bob')])

    def _with_operators(self, start, operators):
        order = self._planned_order(start)
        order.workorder_ids[1].planning_operator_ids = operators
        return order.workorder_ids[1]

    def assertSlot(self, workorder, operators):
        """ One slot, at the time of the work order, for its operators and its hours of work. """
        slot = self.env['om.planning.slot'].search([('workorder_id', '=', workorder.id)])
        self.assertEqual(len(slot), 1)
        self.assertEqual((slot.start_datetime, slot.end_datetime), (workorder.date_start, workorder.date_finished))
        self.assertEqual(slot.resource_ids, operators)
        self.assertEqual(workorder.planning_operator_ids, operators)
        self.assertEqual(slot.source_ref, workorder)
        self.assertEqual(slot.state, 'published')
        self.assertAlmostEqual(slot.allocated_hours, workorder.duration_expected / 60)
        return slot

    def test_operators_before_planning(self):
        order = self._order()
        assembly = order.workorder_ids[1]
        assembly.planning_operator_ids = self.ann
        self.assertFalse(assembly.planning_slot_ids)
        order.schedule_plan(start=self.at(0, 8))
        self.assertSlot(assembly, self.ann)
        self.assertFalse(order.workorder_ids[0].planning_slot_ids)
        order.schedule_unplan()
        self.assertFalse(assembly.planning_slot_ids)
        self.assertEqual(assembly.planning_operator_ids, self.ann)

    def test_workorder_moves_slot(self):
        assembly = self._with_operators(self.at(0, 8), self.ann)
        slot = self.assertSlot(assembly, self.ann)
        assembly.schedule_move(start=self.at(0, 16))
        self.assertPlace(assembly, self.at(0, 16), self.at(1, 9))
        self.assertEqual(self.assertSlot(assembly, self.ann), slot)
        assembly.planning_operator_ids = self.ann | self.bob
        assembly.production_id.schedule_move(self.at(2, 8))
        self.assertEqual(self.assertSlot(assembly, self.ann | self.bob), slot)

    def test_slot_moves_workorder(self):
        assembly = self._with_operators(self.at(0, 8), self.ann)
        slot = assembly.planning_slot_ids
        slot.write({'start_datetime': self.at(1, 11), 'end_datetime': self.at(1, 13)})
        self.assertPlace(assembly, self.at(1, 11), self.at(1, 14))
        self.assertSlot(assembly, self.ann)
        # on another row of the planning
        slot.write({'start_datetime': self.at(2, 8), 'end_datetime': self.at(2, 11),
                    'resource_ids': [Command.set(self.bob.ids)]})
        self.assertPlace(assembly, self.at(2, 8), self.at(2, 10))
        self.assertSlot(assembly, self.bob)
        # resized
        slot.end_datetime = self.at(2, 12)
        self.assertEqual(assembly.duration_expected, 240)
        self.assertPlace(assembly, self.at(2, 8), self.at(2, 12))
        self.assertSlot(assembly, self.bob)

    def test_started_workorder(self):
        assembly = self._with_operators(self.at(0, 8), self.ann)
        cutting = assembly.production_id.workorder_ids[0]
        cutting.planning_operator_ids = self.bob
        cutting.button_start()
        slot = self.assertSlot(cutting, self.bob)
        with self.assertRaisesRegex(UserError, 'started or finished'):
            slot.write({'start_datetime': self.at(1, 8), 'end_datetime': self.at(1, 9)})
        self.env.invalidate_all()
        # somebody else can take over
        slot.resource_ids = self.ann
        self.assertSlot(cutting, self.ann)

    def test_workorder_done_early(self):
        """ The operators are free again when the work order is done. """
        assembly = self._with_operators(self.at(0, 8), self.ann)
        now = fields.Datetime.now()
        assembly.with_context(bypass_duration_calculation=True).write({
            'state': 'progress', 'date_start': now - timedelta(hours=1), 'date_finished': now + timedelta(hours=5)})
        slot = assembly.planning_slot_ids
        self.assertEqual(slot.end_datetime, now + timedelta(hours=5))
        assembly.button_finish()
        self.assertLess(slot.end_datetime, now + timedelta(minutes=5))
        with self.assertRaisesRegex(UserError, 'cannot be deleted'):
            slot.unlink()

    def test_cancel_and_delete(self):
        assembly = self._with_operators(self.at(0, 8), self.ann)
        other = self._with_operators(self.at(1, 8), self.bob)
        assembly.production_id.action_cancel()
        self.assertFalse(assembly.planning_slot_ids)
        other.planning_slot_ids.unlink()
        self.assertFalse(other.planning_operator_ids)
        self.assertTrue(other.date_start)

    def test_one_slot(self):
        """ Neither a copy of the slot nor the one of the previous week follows the work order. """
        assembly = self._with_operators(self.at(0, 8), self.ann)
        copy = assembly.planning_slot_ids.copy()
        self.assertFalse(copy.workorder_id)
        copy.unlink()
        self.assertSlot(assembly, self.ann)
        Slot = self.env['om.planning.slot'].with_context(active_test=False)
        mine = [('resource_ids', 'in', self.ann.ids)]
        self.assertEqual(Slot.action_copy_previous(self.at(7, 0), self.at(14, 0), domain=mine), 0)

    def test_operator_conflict(self):
        assembly = self._with_operators(self.at(0, 8), self.ann)
        self.assertFalse(assembly.planning_has_conflict)
        self.env['om.planning.slot'].create({
            'name': 'Training', 'resource_ids': [Command.set(self.ann.ids)],
            'start_datetime': self.at(0, 10), 'end_datetime': self.at(0, 12)})
        self.env.invalidate_all()
        self.assertIn('operators', [alert['code'] for alert in assembly.schedule_alerts])
        self.assertIn('Ann is already planned', assembly.schedule_alert_text)
        self.assertIn(assembly, self.env['mrp.workorder'].search([('planning_has_conflict', '=', True)]))
        assembly.planning_operator_ids = self.bob
        self.env.invalidate_all()
        self.assertFalse(assembly.planning_has_conflict)
        # a work order over a night is not work at night
        assembly.schedule_move(start=self.at(1, 16))
        self.assertFalse(assembly.planning_has_conflict)

    def test_rights(self):
        """ A planner of one side does not need the rights of the other one. """
        groups = {'production': 'mrp.group_mrp_user', 'planning': 'om_planning.group_planning_manager'}
        users = {name: self.env['res.users'].create({
            'name': name, 'login': f'schedule_{name}',
            'group_ids': [Command.set([self.env.ref(group).id, self.env.ref('base.group_user').id])],
        }) for name, group in groups.items()}
        order = self._planned_order(self.at(0, 8))
        self.env.invalidate_all()
        assembly = order.workorder_ids[1].with_user(users['production'])
        assembly.planning_operator_ids = self.ann
        assembly.schedule_move(start=self.at(1, 8))
        self.assertFalse(assembly.schedule_alerts and assembly.planning_has_conflict)
        slot = self.assertSlot(order.workorder_ids[1], self.ann)
        self.env.invalidate_all()
        slot.with_user(users['planning']).write({'start_datetime': self.at(2, 8), 'end_datetime': self.at(2, 10)})
        self.assertPlace(order.workorder_ids[1], self.at(2, 8), self.at(2, 10))

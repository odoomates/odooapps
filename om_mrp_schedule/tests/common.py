from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase


class ScheduleCommon(TransactionCase):
    """ Orders with two operations, cutting (1 h) then assembly (2 h), on work centers open from 8 to 12 and
    from 13 to 17 (UTC), Monday to Friday. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('mrp.group_mrp_routings')
        cls.env.user.tz = 'UTC'
        cls.env.company.tz = 'UTC'
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Workshop',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': hour_from, 'hour_to': hour_to})
                for day in range(5) for hour_from, hour_to in ((8, 12), (13, 17))
            ],
        })
        values = {'resource_calendar_id': cls.calendar.id, 'time_efficiency': 100, 'tz': 'UTC'}
        cls.saw, cls.saw_2, cls.bench = cls.env['mrp.workcenter'].create([
            {'name': 'Saw', **values}, {'name': 'Saw 2', **values}, {'name': 'Bench', **values}])
        cls.saw_2.time_efficiency = 50
        cls.saw.alternative_workcenter_ids = cls.saw_2
        cls.product, cls.component = cls.env['product.product'].create([
            {'name': 'Shelf', 'is_storable': True}, {'name': 'Plank', 'is_storable': True}])
        cls.bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.product.product_tmpl_id.id,
            'product_qty': 1,
            'bom_line_ids': [Command.create({'product_id': cls.component.id, 'product_qty': 1})],
            'operation_ids': [
                Command.create({'name': 'Cutting', 'workcenter_id': cls.saw.id, 'time_mode': 'manual',
                                'time_cycle_manual': 60, 'sequence': 1}),
                Command.create({'name': 'Assembly', 'workcenter_id': cls.bench.id, 'time_mode': 'manual',
                                'time_cycle_manual': 120, 'sequence': 2}),
            ],
        })
        today = fields.Date.today()
        cls.monday = datetime.combine(today + timedelta(days=14 - today.weekday()), datetime.min.time())

    @classmethod
    def at(cls, day, hour, minute=0):
        """ A time of the week in two weeks, day 0 is its Monday. """
        return cls.monday + timedelta(days=day, hours=hour, minutes=minute)

    @classmethod
    def _order(cls, **values):
        order = cls.env['mrp.production'].create({
            'product_id': cls.product.id, 'bom_id': cls.bom.id, 'product_qty': 1, **values})
        order.action_confirm()
        return order

    @classmethod
    def _planned_order(cls, start, **values):
        order = cls._order(**values)
        order.schedule_plan(start=start)
        return order

    def assertPlace(self, workorder, start, stop, workcenter=None):
        """ The dates of the work order and those of its time on the calendar of the work center. """
        self.assertEqual((workorder.date_start, workorder.date_finished), (start, stop))
        leave = workorder.leave_id
        self.assertEqual((leave.date_from, leave.date_to), (start, stop))
        workcenter = workcenter or workorder.workcenter_id
        self.assertEqual(workorder.workcenter_id, workcenter)
        self.assertEqual(leave.resource_id, workcenter.resource_id)
        self.assertEqual(leave.calendar_id, workcenter.resource_calendar_id)
        self.assertEqual(leave.count_as, 'working_time')

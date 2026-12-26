import io
from datetime import date, timedelta

from freezegun import freeze_time
from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes


@tagged('post_install', '-at_install')
class TestMaintenancePlan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context={**cls.env.context, 'tracking_disable': True})
        cls.manager = new_test_user(cls.env, 'plan_manager', groups='maintenance.group_equipment_manager', tz='UTC')
        cls.technician = new_test_user(cls.env, 'plan_technician', groups='base.group_user', tz='UTC')
        cls.category = cls.env['maintenance.equipment.category'].create({'name': 'Presses'})
        cls.press = cls.env['maintenance.equipment'].create({
            'name': 'Press 1', 'category_id': cls.category.id, 'technician_user_id': cls.technician.id})
        cls.hours = cls.env.ref('om_maintenance_plan.counter_type_hours')

    def _plan(self, **values):
        return self.env['om.maintenance.plan'].create({
            'name': 'Lubrication',
            'apply_on': 'equipment',
            'equipment_id': self.press.id,
            'user_id': self.manager.id,
            'start_date': '2026-03-31',
            'interval': 1,
            'interval_unit': 'month',
            'lead_days': 0,
            **values,
        })

    def _read(self, counter, value, days_ago=0, **values):
        return self.env['om.maintenance.counter.reading'].create({
            'counter_id': counter.id, 'value': value,
            'date': fields.Datetime.now() - timedelta(days=days_ago), **values})

    def _run_job(self):
        self.env['om.maintenance.plan'].search([])._sync_lines()
        lines = self.env['om.maintenance.plan.line'].search([])
        lines._refresh()
        requests = lines._create_due_requests()
        lines._warn_responsible()
        return requests

    # dates

    @freeze_time('2026-03-31 10:00:00')
    def test_from_last_maintenance(self):
        plan = self._plan()
        line = plan.line_ids
        self.assertEqual(line.due_date, date(2026, 3, 31))
        request = self._run_job().filtered(lambda r: r.plan_id == plan)
        self.assertEqual(request.equipment_id, self.press)
        self.assertEqual(request.maintenance_type, 'preventive')
        self.assertFalse(request.recurring_maintenance)
        self.assertEqual(request.user_ids, self.technician)
        with freeze_time('2026-04-10 10:00:00'):
            request.state = 'done'
            self.assertEqual(line.last_date, date(2026, 4, 10))
            self.assertEqual(line.due_date, date(2026, 5, 10))
            self.assertFalse(line.open_request_id)

    @freeze_time('2026-03-31 10:00:00')
    def test_fixed_schedule(self):
        plan = self._plan(schedule_mode='fixed')
        line = plan.line_ids
        line.init_date = '2026-03-30'
        self.assertEqual(line.due_date, date(2026, 3, 31))
        line._create_requests().state = 'done'
        # the 31st comes back after a short month
        self.assertEqual(line.due_date, date(2026, 4, 30))
        request = line._create_requests()
        with freeze_time('2026-07-02 10:00:00'):
            request.state = 'done'
            self.assertEqual(line.due_date, date(2026, 7, 31), "missed dates are skipped")

    @freeze_time('2026-03-20 10:00:00')
    def test_cancelled_before_due_date(self):
        """ A request cancelled early skips its own due date, not the one after it. """
        line = self._plan(schedule_mode='last').line_ids
        line._create_requests().state = 'cancelled'
        self.assertEqual(line.due_date, date(2026, 4, 30))
        self.assertFalse(line.last_date, "a cancelled maintenance was not done")
        fixed = self._plan(name='Inspection', schedule_mode='fixed').line_ids
        fixed.init_date = '2026-03-20'
        self.assertEqual(fixed.due_date, date(2026, 3, 31))
        fixed._create_requests().state = 'cancelled'
        self.assertEqual(fixed.due_date, date(2026, 4, 30))

    def test_next_fixed_date(self):
        next_date = self.env['om.maintenance.plan.line']._next_fixed_date
        self.assertEqual(next_date(date(2026, 1, 31), 'month', 1, date(2026, 2, 28)), date(2026, 3, 31))
        self.assertEqual(next_date(date(2026, 1, 1), 'week', 2, date(2026, 1, 15)), date(2026, 1, 29))
        self.assertEqual(next_date(date(2026, 1, 1), 'day', 10, date(2026, 1, 10)), date(2026, 1, 11))
        self.assertEqual(next_date(date(2024, 2, 29), 'year', 1, date(2027, 3, 1)), date(2028, 2, 29))
        self.assertEqual(next_date(date(2026, 5, 1), 'month', 3, date(2026, 4, 1)), date(2026, 5, 1))

    # counters

    def test_counter_due_and_estimate(self):
        plan = self._plan(trigger_mode='counter', counter_type_id=self.hours.id, counter_interval=500)
        line = plan.line_ids
        counter = line.counter_id
        self.assertEqual(counter.equipment_id, self.press)
        self.assertEqual(line.status, 'unknown')
        self._read(counter, 10000, days_ago=20)
        self.assertEqual(line.next_counter, 10500, "the first reading is the start, not a use")
        self._read(counter, 10200)
        self.assertAlmostEqual(counter.average_daily, 10)
        self.assertEqual(line.due_date, fields.Date.today() + timedelta(days=30))
        self.assertTrue(line.due_is_estimate)
        self.assertFalse(line._create_due_requests())
        self._read(counter, 10510)
        self.assertEqual(line.due_date, fields.Date.today())
        request = line._create_due_requests()
        self.assertEqual(request.plan_trigger, 'counter')
        self._read(counter, 10530)
        request.state = 'done'
        self.assertEqual(request.plan_closed_counter, 10530)
        self.assertEqual(line.next_counter, 11030)

    def test_first_reading_corrected(self):
        """ Correcting the first reading is not a use of the machine. """
        plan = self._plan(trigger_mode='counter', counter_type_id=self.hours.id, counter_interval=500)
        line = plan.line_ids
        self._read(line.counter_id, 0)
        self.assertEqual(line.next_counter, 500)
        line.counter_id.reading_ids.value = 10000
        self.assertEqual(line.next_counter, 10500)
        line.init_counter = 9800
        line.counter_id.reading_ids.value = 10010
        self.assertEqual(line.next_counter, 10300, "typed by a person: kept")

    def test_counter_fixed(self):
        plan = self._plan(trigger_mode='counter', counter_type_id=self.hours.id, counter_interval=500,
                          schedule_mode='fixed')
        line = plan.line_ids
        self._read(line.counter_id, 730)
        self.assertEqual(line.next_counter, 1000)
        self._read(line.counter_id, 990)
        line._create_requests().state = 'done'
        self.assertEqual(line.next_counter, 1500, "done a little early still counts for 1000")

    def test_counter_expected_use(self):
        plan = self._plan(trigger_mode='counter', counter_type_id=self.hours.id, counter_interval=100)
        line = plan.line_ids
        line.counter_id.expected_daily = 10
        self._read(line.counter_id, 5)
        self.assertEqual(line.due_date, fields.Date.today() + timedelta(days=10))

    def test_whichever_first(self):
        today = fields.Date.today()
        plan = self._plan(trigger_mode='first', counter_type_id=self.hours.id, counter_interval=100,
                          start_date=today + timedelta(days=5))
        line = plan.line_ids
        self.assertEqual((line.due_date, line.due_trigger), (today + timedelta(days=5), 'date'))
        self._read(line.counter_id, 0, days_ago=10)
        self._read(line.counter_id, 90)
        self.assertEqual((line.due_date, line.due_trigger), (today + timedelta(days=2), 'counter'))

    def test_replaced_counter(self):
        counter = self.env['om.maintenance.counter'].create({'equipment_id': self.press.id, 'type_id': self.hours.id})
        self._read(counter, 900, days_ago=3)
        with self.assertRaisesRegex(ValidationError, "replaced or reset"):
            self._read(counter, 10, days_ago=1)
        self._read(counter, 950, days_ago=2, kind='replacement', new_value=5)
        self.assertEqual((counter.value, counter.total), (5, 950))
        self._read(counter, 55)
        self.assertEqual((counter.value, counter.total), (55, 1000))
        with self.assertRaises(ValidationError):
            self._read(counter, 2000, days_ago=2.5)
        with self.assertRaisesRegex(ValidationError, "future"):
            self._read(counter, 60, days_ago=-1)

    def test_reading_corrected(self):
        plan = self._plan(trigger_mode='counter', counter_type_id=self.hours.id, counter_interval=100)
        line = plan.line_ids
        self._read(line.counter_id, 0, days_ago=10)
        wrong = self._read(line.counter_id, 900)
        self.assertEqual(line.due_date, fields.Date.today())
        wrong.value = 50
        self.assertEqual(line.due_date, fields.Date.today() + timedelta(days=10))
        wrong.unlink()
        self.assertEqual(line.counter_id.total, 0)

    # requests

    def test_one_open_request(self):
        plan = self._plan(start_date=fields.Date.today())
        line = plan.line_ids
        request = line._create_due_requests()
        self.assertTrue(request)
        self.assertFalse(line._create_due_requests())
        self.assertFalse(line._create_requests())
        self.assertFalse(request.copy().plan_line_id, "a duplicate by hand is a normal request")
        self.assertEqual(line.open_request_id, request)

    def test_cancel_skips_and_reopen(self):
        today = fields.Date.today()
        plan = self._plan(start_date=today)
        line = plan.line_ids
        first = line._create_due_requests()
        first.cancel_equipment_request()
        self.assertFalse(line._create_due_requests())
        self.assertFalse(line.last_date, "cancelled is not done")
        self.assertGreater(line.due_date, today)
        first.reset_equipment_request()
        self.assertEqual((line.open_request_id, line.due_date), (first, today))
        first.state = 'done'
        second = line._create_requests()
        with self.assertRaisesRegex(UserError, "already open"):
            first.state = 'normal'
        second.unlink()
        first.state = 'normal'
        self.assertEqual(line.open_request_id, first)
        self.assertFalse(first.plan_closed_date)

    def test_plan_request_guards(self):
        request = self._plan(start_date=fields.Date.today()).line_ids._create_due_requests()
        other = self.env['maintenance.equipment'].create({'name': 'Other'})
        with self.assertRaises(ValidationError):
            request.equipment_id = other
        with self.assertRaises(ValidationError):
            request.recurring_maintenance = True
        with self.assertRaises(UserError):
            request.plan_id.unlink()

    def test_warning_once(self):
        plan = self._plan(start_date=fields.Date.today() + timedelta(days=5), warning_days=7, lead_days=1)
        line = plan.line_ids
        self.assertEqual(line.status, 'soon')
        self._run_job()
        self._run_job()
        self.assertEqual(len(line.activity_ids), 1)
        self.assertEqual(line.activity_ids.user_id, self.manager)
        line._create_requests()
        self.assertFalse(line.activity_ids)

    def test_paused_archived_scrapped(self):
        plan = self._plan(start_date=fields.Date.today())
        line = plan.line_ids
        line.paused = True
        self.assertFalse(line._create_due_requests())
        line.paused = False
        self.press.scrap_date = fields.Date.today()
        self.assertFalse(line._create_due_requests())
        self.press.scrap_date = False
        self.press.active = False
        self.assertFalse(line.active)
        self.press.active = True
        self.assertTrue(line.active)
        plan.active = False
        self.assertFalse(line.active)

    def test_category_follows_equipment(self):
        plan = self._plan(apply_on='category', equipment_id=False, category_id=self.category.id)
        self.assertEqual(plan.line_ids.equipment_id, self.press)
        second = self.env['maintenance.equipment'].create({'name': 'Press 2', 'category_id': self.category.id})
        plan.invalidate_recordset()
        self.assertEqual(plan.line_ids.equipment_id, self.press | second)
        second.category_id = False
        plan.invalidate_recordset()
        self.assertEqual(plan.line_ids.equipment_id, self.press)

    def test_daily_job(self):
        plan = self._plan(start_date=fields.Date.today())
        cron = self.env.ref('om_maintenance_plan.ir_cron_preventive_maintenance')
        with self.enter_registry_test_mode():
            cron.method_direct_trigger()
            cron.method_direct_trigger()
        plan.line_ids.invalidate_recordset()
        self.assertEqual(len(plan.line_ids.request_ids), 1)
        self.assertEqual(plan.line_ids.checked_on, fields.Date.today())

    # checklist

    def test_required_steps(self):
        plan = self._plan(start_date=fields.Date.today(), check_ids=[
            Command.create({'name': 'Oil', 'required': True}),
            Command.create({'name': 'Pressure', 'kind': 'value', 'required': True, 'value_min': 2, 'value_max': 4}),
            Command.create({'name': 'Picture', 'kind': 'photo', 'required': True}),
            Command.create({'name': 'Dust'}),
        ])
        request = plan.line_ids._create_due_requests().with_user(self.technician)
        oil, pressure, picture, dust = request.check_ids
        with self.assertRaisesRegex(UserError, "(?s)Oil.*Pressure.*Picture"):
            request.state = 'done'
        oil.is_done = True
        self.assertEqual(oil.done_user_id, self.technician)
        pressure.value = 5
        self.assertEqual((pressure.is_done, pressure.result), (True, 'out'))
        picture.is_done = True
        with self.assertRaisesRegex(UserError, "Picture"):
            request.state = 'done'
        buffer = io.BytesIO()
        Image.new('RGB', (10, 10)).save(buffer, 'PNG')
        picture.photo = BinaryBytes(buffer.getvalue())
        request.state = 'done'
        self.assertEqual(request.state, 'done')
        self.assertEqual(dust.result, 'todo')
        with self.assertRaisesRegex(UserError, "Reopen"):
            dust.is_done = True

    def test_rights(self):
        plan = self._plan(start_date=fields.Date.today())
        with self.assertRaises(AccessError):
            plan.with_user(self.technician).interval = 2
        with self.assertRaises(AccessError):
            plan.line_ids.with_user(self.technician).action_create_request()
        request = plan.line_ids._create_due_requests()
        request.with_user(self.technician).state = 'done'
        self.assertEqual(plan.line_ids.last_date, fields.Date.today())
        other = new_test_user(self.env, 'plan_other', groups='base.group_user')
        self.env['om.maintenance.request.check'].create({'request_id': request.id, 'name': 'Secret'})
        Check = self.env['om.maintenance.request.check']
        self.assertFalse(Check.with_user(other).search([('request_id', '=', request.id)]))

    def test_community_requests_unchanged(self):
        request = self.env['maintenance.request'].create({
            'name': 'Weekly', 'equipment_id': self.press.id, 'maintenance_type': 'preventive',
            'recurring_maintenance': True, 'repeat_interval': 2, 'repeat_unit': 'week',
            'schedule_date': '2026-01-05 08:00:00', 'schedule_end': '2026-01-05 10:00:00'})
        request.state = 'done'
        following = self.env['maintenance.request'].search([('name', '=', 'Weekly'), ('id', '!=', request.id)])
        self.assertEqual(len(following), 1)
        self.assertEqual(str(following.schedule_date), '2026-01-19 08:00:00')
        self.assertEqual(following.duration, 2)
        self.assertFalse(request.plan_closed_date)

    def test_work_sheet(self):
        plan = self._plan(start_date=fields.Date.today(), instructions='<p>Lock the machine</p>',
                          check_ids=[Command.create({'name': 'Oil level'})],
                          part_ids=[Command.create({'name': 'Filter'})])
        request = plan.line_ids._create_due_requests()
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_maintenance_plan.report_maintenance_work_sheet', request.ids)[0].decode()
        for text in ('Press 1', 'Oil level', 'Filter', 'Lock the machine'):
            self.assertIn(text, html)

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.om_appointment.tests.common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentHr(AppointmentCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calendar = cls.env['resource.calendar'].create(
            {
                'name': "Tuesday Afternoon",
                'company_id': cls.company.id,
                'attendance_ids': [
                    Command.clear(),
                    Command.create({'name': "Tuesday", 'dayofweek': '1', 'hour_from': 14, 'hour_to': 17}),
                ],
            }
        )
        cls.employee = cls.env['hr.employee'].create(
            {
                'name': "Anna",
                'user_id': cls.anna.id,
                'company_id': cls.company.id,
                'job_title': "Garden Architect",
                'resource_calendar_id': cls.calendar.id,
                'tz': 'Europe/Brussels',
                'date_version': '2026-01-01',
                'contract_date_start': '2026-01-01',
            }
        )

    def test_schedule_of_the_employee(self):
        # a resource of the same user that is not the employee
        self.env['resource.resource'].create(
            {'name': "Old", 'user_id': self.anna.id, 'company_id': self.company.id, 'tz': 'Europe/Brussels'}
        )
        self.type.availability = 'schedule'
        self.assertEqual(self._slots('2026-03-03'), ['13:00', '14:00', '15:00'])
        self.assertEqual(self._slots('2026-03-04'), [])

    def test_new_schedule(self):
        """A change of schedule planned for a date counts from that date."""
        self.type.availability = 'schedule'
        morning = self.calendar.copy(
            {
                'name': "Tuesday Morning",
                'attendance_ids': [
                    Command.clear(),
                    Command.create({'name': "Tuesday", 'dayofweek': '1', 'hour_from': 9, 'hour_to': 11}),
                ],
            }
        )
        self.employee.create_version({'date_version': '2026-03-09', 'resource_calendar_id': morning.id})
        self.employee.contract_date_end = '2026-03-20'
        self.assertEqual(self._slots('2026-03-03'), ['13:00', '14:00', '15:00'])
        self.assertEqual(self._slots('2026-03-10'), ['08:00', '09:00'])
        self.assertEqual(self._slots('2026-03-24'), [], "after the end of the contract")

    def test_time_off(self):
        self.env['resource.calendar.leaves'].create(
            {
                'name': "Off",
                'resource_id': self.employee.resource_id.id,
                'calendar_id': self.calendar.id,
                'date_from': '2026-03-02 23:00:00',
                'date_to': '2026-03-03 22:59:59',
            }
        )
        self.assertEqual(self._slots('2026-03-03'), [])
        self.assertEqual(self._slots('2026-03-04'), ['08:00', '09:00', '10:00'])

    def test_job_on_the_page(self):
        self.type.user_ids = [Command.link(self.ben.id)]
        url = f'/appointment/{self.type.slug}'
        self.assertIn("Garden Architect", self.url_open(url).text)
        self.type.show_job = False
        self.assertNotIn("Garden Architect", self.url_open(url).text)

    def test_bookings_of_the_employee(self):
        self._book('2026-03-03 08:00:00')
        self.assertEqual(self.employee.with_user(self.env.ref('base.user_admin')).om_appointment_booking_count, 1)

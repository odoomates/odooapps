from datetime import datetime, timedelta

from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user

# a Monday; Brussels is one hour ahead of UTC until 29 March
NOW = '2026-03-02 07:00:00'


class AppointmentCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.resource_calendar_id.leave_ids.unlink()
        cls.env['resource.calendar.leaves'].search([('resource_id', '=', False)]).unlink()
        cls.anna = new_test_user(
            cls.env,
            'appt_anna',
            groups='om_appointment.group_appointment_user',
            tz='Europe/Brussels',
            name="Anna",
            email='anna@staff.example.com',
        )
        cls.ben = new_test_user(
            cls.env,
            'appt_ben',
            groups='om_appointment.group_appointment_user',
            tz='Europe/Brussels',
            name="Ben",
            email='ben@staff.example.com',
        )
        cls.type = cls.env['om.appointment.type'].create(
            {
                'name': "Test Consultation",
                'user_ids': [Command.set(cls.anna.ids)],
                'user_id': cls.anna.id,
                'tz': 'Europe/Brussels',
                'duration': 1,
                'slot_step': 60,
                'min_notice': 0,
                'max_days': 60,
                'hour_ids': [Command.create({'weekday': str(day), 'hour_from': 9, 'hour_to': 12}) for day in range(5)],
                'is_published': True,
            }
        )
        cls.room = cls.env['om.appointment.resource'].create(
            {'name': "Test Room", 'capacity': 4, 'tz': 'Europe/Brussels'}
        )

    def _slots(self, day, appointment_type=None, **kwargs):
        """The free times that start on a day, in UTC, as hours."""
        start = datetime.fromisoformat(day)
        slots = (appointment_type or self.type)._get_slots(start, start + timedelta(days=1), **kwargs)
        return [slot.strftime('%H:%M') for slot in slots]

    def _book(self, start, appointment_type=None, email='customer@example.com', **kwargs):
        return self.env['om.appointment.booking']._book_online(
            appointment_type or self.type,
            datetime.fromisoformat(start),
            {
                'contact_name': "Carl Customer",
                'email': email,
                'phone': '+32 470 00 00 00',
                'tz': 'Europe/Brussels',
                'lang': 'en_US',
            },
            **kwargs,
        )

    def _room_type(self, **values):
        return self.env['om.appointment.type'].create(
            {
                'name': "Test Room Booking",
                'book_with': 'resource',
                'resource_ids': [Command.set(self.room.ids)],
                'user_id': self.ben.id,
                'tz': 'Europe/Brussels',
                'duration': 1,
                'slot_step': 60,
                'min_notice': 0,
                'hour_ids': [Command.create({'weekday': '1', 'hour_from': 9, 'hour_to': 12})],
                'is_published': True,
                **values,
            }
        )

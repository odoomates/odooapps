from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.om_appointment.models.om_appointment_type import SlotTaken

from .common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentSlots(AppointmentCommon):
    def _event(self, start, stop, user=None, **values):
        return self.env['calendar.event'].create(
            {
                'name': "Busy",
                'start': start,
                'stop': stop,
                'user_id': (user or self.anna).id,
                'partner_ids': [Command.set((user or self.anna).partner_id.ids)],
                **values,
            }
        )

    def test_opening_hours(self):
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])
        self.assertEqual(self._slots('2026-03-07'), [], "closed on Saturday")
        self.type.slot_step = 30
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '08:30', '09:00', '09:30', '10:00'])

    def test_notice_and_horizon(self):
        self.type.min_notice = 2.5
        self.assertEqual(self._slots('2026-03-02'), ['10:00'])
        self.type.max_days = 1
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])
        self.assertEqual(self._slots('2026-03-04'), [])
        self.assertEqual(self._slots('2026-02-27'), [], "nothing in the past")

    def test_calendar_is_busy(self):
        event = self._event('2026-03-03 09:30:00', '2026-03-03 10:00:00')
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '10:00'])
        event.show_as = 'free'
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])
        event.show_as = 'busy'
        event.attendee_ids.state = 'declined'
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])

    def test_private_event_is_busy(self):
        self._event('2026-03-03 09:00:00', '2026-03-03 10:00:00', privacy='private')
        self.assertEqual(
            [
                slot.hour
                for slot in self.type.with_user(self.ben)._get_slots(datetime(2026, 3, 3), datetime(2026, 3, 4))
            ],
            [8, 10],
        )

    def test_whole_day_is_the_day_of_the_person(self):
        self.anna.tz = 'Pacific/Auckland'  # 13 hours ahead: their 3 March ends on 3 March 11:00 UTC
        self._event(
            '2026-03-03 08:00:00', '2026-03-03 18:00:00', allday=True, start_date='2026-03-03', stop_date='2026-03-03'
        )
        self.assertEqual(self._slots('2026-03-03'), [])
        self.assertEqual(self._slots('2026-03-04'), ['08:00', '09:00', '10:00'])

    def test_free_time_around(self):
        self.type.slot_step = 15
        self.type.hour_ids.hour_to = 14
        self._event('2026-03-03 10:00:00', '2026-03-03 10:30:00')
        self.type.buffer_before, self.type.buffer_after = 15, 30
        slots = self._slots('2026-03-03')
        self.assertEqual(slots, ['08:00', '08:15', '08:30', '10:45', '11:00', '11:15', '11:30', '11:45', '12:00'])
        # a booking keeps the free time of its own type from the other types
        other = self.type.copy({'buffer_before': 0, 'buffer_after': 0, 'is_published': True})
        self._book('2026-03-04 10:00:00')
        self.assertIn('08:45', self._slots('2026-03-04', other))
        self.assertNotIn('09:00', self._slots('2026-03-04', other))
        self.assertNotIn('11:15', self._slots('2026-03-04', other))
        self.assertIn('11:30', self._slots('2026-03-04', other))

    def test_days_off_and_holidays(self):
        resource = self.env['resource.resource'].create(
            {'name': "Anna", 'user_id': self.anna.id, 'company_id': self.company.id}
        )
        Leave = self.env['resource.calendar.leaves']
        Leave.create(
            {
                'name': "Off",
                'resource_id': resource.id,
                'calendar_id': resource.calendar_id.id,
                'date_from': '2026-03-03 09:00:00',
                'date_to': '2026-03-03 22:59:59',
            }
        )
        self.assertEqual(self._slots('2026-03-03'), ['08:00'])
        Leave.create(
            {
                'name': "Holiday",
                'calendar_id': self.company.resource_calendar_id.id,
                'company_id': self.company.id,
                'date_from': '2026-03-03 23:00:00',
                'date_to': '2026-03-04 22:59:59',
            }
        )
        self.assertEqual(self._slots('2026-03-04'), [])
        self.type.closed_on_holidays = False
        self.assertEqual(self._slots('2026-03-04'), ['08:00', '09:00', '10:00'])
        self.assertEqual(self._slots('2026-03-03'), ['08:00'], "the day off of the person always counts")

    def test_working_schedule_in_its_own_time_zone(self):
        calendar = self.env['resource.calendar'].create(
            {
                'name': "New York",
                'company_id': self.company.id,
                'attendance_ids': [
                    Command.clear(),
                    Command.create({'name': "Tuesday", 'dayofweek': '1', 'hour_from': 9, 'hour_to': 12}),
                ],
            }
        )
        self.env['resource.resource'].create(
            {
                'name': "Anna",
                'user_id': self.anna.id,
                'company_id': self.company.id,
                'calendar_id': calendar.id,
                'tz': 'America/New_York',
            }
        )
        self.type.availability = 'schedule'
        self.assertEqual(self._slots('2026-03-03'), ['14:00', '15:00', '16:00'])
        self.assertEqual(self._slots('2026-03-04'), [])
        # New York changes its clocks on 8 March
        self.assertEqual(self._slots('2026-03-10'), ['13:00', '14:00', '15:00'])
        self.type.availability = 'both'
        self.assertEqual(self._slots('2026-03-03'), [])
        self.type.hour_ids.hour_to = 17  # 16:00 UTC
        self.assertEqual(self._slots('2026-03-03'), ['14:00', '15:00'])

    def test_clocks_change(self):
        """The opening hours are those of the wall clock, before and after 29 March."""
        self.assertEqual(self._slots('2026-03-27'), ['08:00', '09:00', '10:00'])
        self.assertEqual(self._slots('2026-03-30'), ['07:00', '08:00', '09:00'])
        self.type.write(
            {
                'slot_step': 30,
                'duration': 0.5,
                'hour_ids': [Command.clear(), Command.create({'weekday': '6', 'hour_from': 1, 'hour_to': 4})],
            }
        )
        # the hour from 2:00 to 3:00 does not exist that night
        self.assertEqual(self._slots('2026-03-29'), ['00:00', '00:30', '01:00', '01:30'])
        self.assertEqual(self._slots('2026-03-22'), ['00:00', '00:30', '01:00', '01:30', '02:00', '02:30'])

    def test_over_midnight(self):
        self.type.hour_ids = [Command.clear(), Command.create({'weekday': '1', 'hour_from': 22, 'hour_to': 2})]
        self.assertEqual(self._slots('2026-03-03'), ['21:00', '22:00', '23:00'])
        self.assertEqual(self._slots('2026-03-04'), ['00:00'])
        # two days that touch are one opening
        self.type.hour_ids = [
            Command.clear(),
            Command.create({'weekday': '1', 'hour_from': 22.5, 'hour_to': 24}),
            Command.create({'weekday': '2', 'hour_from': 0, 'hour_to': 1}),
        ]
        self.assertEqual(self._slots('2026-03-03'), ['21:30', '22:30'])

    def test_most_bookings_per_day(self):
        self.type.max_per_day = 1
        booking = self._book('2026-03-03 08:00:00')
        self.assertEqual(self._slots('2026-03-03'), [])
        self.assertEqual(self._slots('2026-03-04'), ['08:00', '09:00', '10:00'])
        self.assertEqual(
            self._slots('2026-03-03', ignore=booking), ['08:00', '09:00', '10:00'], "it can move on the same day"
        )

    def test_only_offered_times(self):
        for start in (
            '2026-03-03 08:30:00',
            '2026-03-03 12:00:00',
            '2026-03-07 08:00:00',
            '2026-02-24 08:00:00',
            '2026-12-01 08:00:00',
            '2026-03-02 06:00:00',
        ):
            with self.assertRaises(SlotTaken, msg=start):
                self._book(start)
        self._book('2026-03-03 08:00:00')
        with self.assertRaises(SlotTaken):
            self._book('2026-03-03 08:00:00')
        with self.assertRaises(SlotTaken, msg="somebody who is not in the type"):
            self._book('2026-03-03 09:00:00', bookable=self.ben)

    def test_least_busy(self):
        self.type.write({'user_ids': [Command.link(self.ben.id)], 'assign_method': 'auto'})
        given = [self._book(f'2026-03-0{day} 0{hour}:00:00').user_id for day, hour in ((3, 8), (3, 9), (4, 8), (4, 9))]
        self.assertEqual(sorted(given.count(user) for user in (self.anna, self.ben)), [2, 2])
        self._event('2026-03-05 08:00:00', '2026-03-05 09:00:00')
        self.assertEqual(self._book('2026-03-05 08:00:00').user_id, self.ben)
        with self.assertRaises(SlotTaken):
            self._book('2026-03-05 08:00:00')

    def test_one_booking_takes_the_room(self):
        appointment_type = self._room_type(ask_seats=True)
        self._book('2026-03-03 08:00:00', appointment_type, seats=2)
        self.assertEqual(self._slots('2026-03-03', appointment_type), ['09:00', '10:00'])
        self.assertEqual(self._slots('2026-03-03', appointment_type, seats=5), [], "too small")

    def test_shared_seats(self):
        appointment_type = self._room_type(ask_seats=True, share_slots=True, slot_step=30, buffer_after=30)
        self._book('2026-03-03 09:00:00', appointment_type, seats=3)
        self.assertEqual(
            self._slots('2026-03-03', appointment_type),
            ['08:30', '09:00', '09:30'],
            "one seat left while they overlap, then the free time after",
        )
        self.assertEqual(self._slots('2026-03-03', appointment_type, seats=2), [])
        self._book('2026-03-03 09:00:00', appointment_type, seats=1)
        with self.assertRaises(SlotTaken):
            self._book('2026-03-03 09:30:00', appointment_type, seats=1)
        # the same room in an appointment that takes it whole
        whole = self._room_type()
        self.assertEqual(self._slots('2026-03-03', whole), ['08:00'])

    def test_most_seats_at_once(self):
        appointment_type = self._room_type(ask_seats=True, share_slots=True, slot_step=30, duration=1)
        self._book('2026-03-03 08:00:00', appointment_type, seats=2)
        self._book('2026-03-03 09:00:00', appointment_type, seats=2)
        # 8:30 to 9:30 meets both, one after the other: two seats are taken, not four
        self.assertIn('08:30', self._slots('2026-03-03', appointment_type, seats=2))
        self.assertNotIn('08:30', self._slots('2026-03-03', appointment_type, seats=3))

    def test_speed(self):
        """20 people, 60 days ahead, full calendars: a fixed number of queries."""
        users = self.env['res.users'].create(
            [{'name': f"Person {number}", 'login': f'appt_{number}', 'tz': 'Europe/Brussels'} for number in range(20)]
        )
        self.type.user_ids = [Command.set(users.ids)]
        self.env['calendar.event'].with_context(no_mail_to_attendees=True, dont_notify=True).create(
            [
                {
                    'name': "Busy",
                    'start': datetime(2026, 3, 3, 9) + timedelta(days=day),
                    'stop': datetime(2026, 3, 3, 10) + timedelta(days=day),
                    'user_id': user.id,
                    'partner_ids': [Command.set(user.partner_id.ids)],
                    'alarm_ids': False,
                }
                for user in users
                for day in range(0, 60, 3)
            ]
        )
        self.env.invalidate_all()
        with self.assertQueryCount(40):
            slots = self.type._get_slots(datetime(2026, 3, 2), datetime(2026, 5, 2))
        self.assertEqual(len(slots[datetime(2026, 3, 3, 8)]), 20)
        self.assertNotIn(datetime(2026, 3, 3, 9), slots)

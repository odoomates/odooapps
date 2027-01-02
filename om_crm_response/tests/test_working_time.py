from datetime import datetime

from odoo import Command
from odoo.tests import TransactionCase, tagged

from ..tools import add_hours, count_hours


@tagged('post_install', '-at_install')
class TestWorkingTime(TransactionCase):
    """ Every expected time was worked out by hand. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.make([(day, start, stop) for day in range(5) for start, stop in ((8, 12), (13, 17))])
        cls.night = cls.make([(5, 22, 24), (6, 0, 6)])

    @classmethod
    def make(cls, hours):
        return cls.env['resource.calendar'].create({
            'name': 'Hours', 'company_id': False,
            'attendance_ids': [Command.clear()] + [
                Command.create({'dayofweek': str(day), 'hour_from': start, 'hour_to': stop})
                for day, start, stop in hours]})

    def check(self, calendar, tz, start, hours, expected):
        self.assertEqual(add_hours(calendar, tz, start, hours), expected)
        self.assertAlmostEqual(count_hours(calendar, tz, start, expected), hours, places=3)

    def test_office_hours(self):
        tz = 'Europe/Brussels'
        # Monday 9:00, 4 hours: 12:00 is 3 of them, then 13:00 to 14:00
        self.check(self.office, tz, datetime(2026, 3, 2, 8), 4, datetime(2026, 3, 2, 13))
        # Friday 16:00, 4 hours: 1 on Friday, 3 on Monday from 8:00
        self.check(self.office, tz, datetime(2026, 3, 6, 15), 4, datetime(2026, 3, 9, 10))
        # Saturday night counts from Monday 8:00
        self.check(self.office, tz, datetime(2026, 3, 7, 22), 1, datetime(2026, 3, 9, 8))
        # 100 hours: 2 weeks and 20 hours, over the limit of one search
        self.check(self.office, tz, datetime(2026, 3, 2, 7), 100, datetime(2026, 3, 18, 11))

    def test_far_timezones(self):
        # Monday 8:00 in New York is 13:00 UTC in the winter
        self.check(self.office, 'America/New_York', datetime(2026, 3, 2, 1), 1, datetime(2026, 3, 2, 14))
        # Monday 8:00 in Auckland (UTC+13) is Sunday 19:00 UTC
        self.check(self.office, 'Pacific/Auckland', datetime(2026, 3, 1, 12), 1, datetime(2026, 3, 1, 20))
        # India, half an hour: Monday 8:00 is 2:30 UTC
        self.check(self.office, 'Asia/Kolkata', datetime(2026, 3, 2, 0), 2, datetime(2026, 3, 2, 4, 30))

    def test_summer_time(self):
        tz = 'Europe/Brussels'
        # over the weekend of 29 March: Friday 16:00 is 15:00 UTC, Monday 9:00 is 7:00 UTC
        self.check(self.office, tz, datetime(2026, 3, 27, 15), 2, datetime(2026, 3, 30, 7))
        # over the weekend of 25 October: Friday 16:00 is 14:00 UTC, Monday 9:00 is 8:00 UTC
        self.check(self.office, tz, datetime(2026, 10, 23, 14), 2, datetime(2026, 10, 26, 8))
        # a night shift from 22:00 to 6:00 lasts 7 hours in March: the 5th ends at 4:00 summer time
        self.check(self.night, tz, datetime(2026, 3, 28, 21), 5, datetime(2026, 3, 29, 2))
        self.assertAlmostEqual(count_hours(self.night, tz, datetime(2026, 3, 28, 12), datetime(2026, 3, 29, 12)), 7)
        # and 9 in October
        self.assertAlmostEqual(count_hours(self.night, tz, datetime(2026, 10, 24, 12), datetime(2026, 10, 25, 12)), 9)

    def test_holidays(self):
        # the whole Tuesday 3 March, in Brussels
        self.env['resource.calendar.leaves'].create({
            'name': 'Holiday', 'calendar_id': self.office.id, 'company_id': self.env.company.id,
            'date_from': '2026-03-02 23:00:00', 'date_to': '2026-03-03 22:59:59'})
        # Monday 16:00, 2 hours: Wednesday 9:00
        self.check(self.office, 'Europe/Brussels', datetime(2026, 3, 2, 15), 2, datetime(2026, 3, 4, 8))

    def test_no_working_hours(self):
        self.assertEqual(
            add_hours(self.env['resource.calendar'], 'UTC', datetime(2026, 3, 7, 22), 3), datetime(2026, 3, 8, 1))
        self.assertFalse(add_hours(self.make([]), 'UTC', datetime(2026, 3, 2), 1))

from datetime import date

from odoo.tests import BaseCase

from odoo.addons.om_mrp_mps.models.mps_tools import Timeline, period_start, period_stop, round_up, spread


class TestMpsTools(BaseCase):

    def test_periods(self):
        friday = date(2027, 1, 1)
        self.assertEqual(period_start(friday, 'day'), friday)
        self.assertEqual(period_start(friday, 'week'), date(2026, 12, 28))
        self.assertEqual(period_start(friday, 'week', week_start=7), date(2026, 12, 27))
        self.assertEqual(period_start(friday, 'week', week_start=6), date(2026, 12, 26))
        self.assertEqual(period_start(date(2027, 1, 31), 'month'), friday)
        self.assertEqual(period_stop(friday, 'day'), friday)
        self.assertEqual(period_stop(date(2026, 12, 28), 'week'), date(2027, 1, 3))
        self.assertEqual(period_stop(date(2028, 2, 1), 'month'), date(2028, 2, 29))

    def test_spread_gives_the_whole_quantity(self):
        start, stop = date(2027, 1, 1), date(2027, 1, 31)
        for quantity in (100, 7, 1, 33.33):
            days = [spread(quantity, start, stop, date(2027, 1, day), date(2027, 1, day), 2) for day in range(1, 32)]
            self.assertAlmostEqual(sum(days), quantity, 6)
        self.assertEqual(spread(10, start, stop, date(2026, 12, 1), date(2026, 12, 31), 2), 0)
        self.assertEqual(spread(10, start, stop, date(2026, 12, 1), date(2027, 2, 28), 2), 10)

    def test_round_up(self):
        self.assertEqual(round_up(12, 12), 12)
        self.assertEqual(round_up(12.5, 12), 24)
        self.assertAlmostEqual(round_up(0.1 + 0.2, 0.1), 0.3)

    def test_timeline(self):
        stock = Timeline(10)
        stock.add(1, -15)
        stock.add(3, 20)
        stock.add(5, -20)
        self.assertEqual([stock.at(day) for day in range(7)], [10, -5, -5, 15, 15, -5, -5])
        self.assertEqual(stock.highest(1, 4), 15)
        self.assertEqual(stock.highest(1, 2), -5)
        # the shortage of day 1 is over on day 3: what is missing in the end is missing since day 5
        self.assertEqual(stock.short_since(0, 6, 0), 5)
        self.assertEqual(stock.short_since(1, 2, 0), 1)
        self.assertEqual(stock.short_since(2, 2, 0), 2)

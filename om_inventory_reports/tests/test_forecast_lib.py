from odoo.tests import BaseCase, tagged

from ..lib import forecast as fc


@tagged('post_install', '-at_install')
class TestForecastLib(BaseCase):
    """The figures expected here are worked out by hand, in the comments."""

    def test_methods(self):
        known = [(0, 10), (1, 20), (2, 30), (3, 60)]
        self.assertEqual(fc.forecast('average', known, 4, 4, 12, 12), 30)
        # (1x10 + 2x20 + 3x30 + 4x60) / 10
        self.assertEqual(fc.forecast('weighted', known, 4, 4, 12, 12), 38)
        # mean x 1.5, mean y 30; slope = (-1.5x-20 + -0.5x-10 + 0.5x0 + 1.5x30) / 5 = 80 / 5 = 16
        self.assertAlmostEqual(fc.forecast('trend', known, 4, 4, 12, 12), 30 + 16 * 2.5)
        self.assertAlmostEqual(fc.forecast('trend', known, 4, 6, 12, 12), 30 + 16 * 4.5)
        # the last two only
        self.assertEqual(fc.forecast('average', known, 4, 4, 2, 12), 45)
        self.assertEqual(fc.forecast('weighted', known, 4, 4, 2, 12), 50)
        # a year of 3 periods: period 4 is period 1 a year later; 6 and 7 look two years back, as 3 is
        # the last one over
        self.assertEqual([fc.forecast('last_year', known, 4, i, 12, 3) for i in (4, 5, 6, 7)], [20, 30, 60, 20])

    def test_methods_short_history(self):
        for method in fc.METHODS:
            self.assertIs(fc.forecast(method, [], 0, 0, 12, 12), False)
        self.assertIs(fc.forecast('trend', [(0, 1), (1, 2)], 2, 2, 12, 12), False)
        self.assertIs(fc.forecast('last_year', [(0, 1), (1, 2)], 2, 2, 12, 12), False)
        # a falling line stops at zero
        self.assertEqual(fc.forecast('trend', [(0, 20), (1, 10), (2, 0)], 3, 5, 12, 12), 0)

    def test_compare_methods(self):
        # 7 periods, 4 tested (3, 4, 5, 6), each from those before it
        tests = fc.compare_methods([10, 20, 30, 40, 50, 60, 70], 12, 12)
        # the line is exact; averages 20, 25, 30, 35 against 40, 50, 60, 70
        self.assertAlmostEqual(tests['trend']['error'], 0)
        self.assertAlmostEqual(tests['average']['error'], 20 + 25 + 30 + 35)
        self.assertEqual(tests['average']['actual'], 220)
        self.assertEqual(tests['average']['count'], 4)
        # nothing a year before: not tested at all
        self.assertNotIn('last_year', tests)
        self.assertEqual(fc.best_method(tests), 'trend')

    def test_best_is_tested_on_unseen_periods(self):
        """What happens in a period tested changes the error of its forecast, never the forecast."""
        history = [10, 12, 8, 10, 11, 9, 10]
        base = fc.compare_methods(history, 12, 12, outliers=True)['average']
        # the last period with 5 more: the averages of the tests before it do not move
        self.assertAlmostEqual(fc.forecast('average', fc.known_periods(history[:6]), 6, 6, 12, 12), 10)
        # tests: 10 from 10, 11 from 10, 9 from 10.2, 10 from 10
        self.assertAlmostEqual(base['error'], 0 + 1 + 1.2 + 0)
        shifted = fc.compare_methods(history[:6] + [15], 12, 12)['average']
        self.assertAlmostEqual(shifted['error'], 0 + 1 + 1.2 + 5)

    def test_compare_ties_and_short(self):
        self.assertEqual(fc.best_method(fc.compare_methods([5] * 8, 12, 12)), 'average')
        self.assertEqual(fc.compare_methods([5] * 4, 12, 12), {})
        self.assertIs(fc.best_method({}), False)
        # zeros are periods like the others
        tests = fc.compare_methods([0, 6, 0, 6, 0], 12, 12)
        # 6 from (0, 6, 0) = 2, 0 from (0, 6, 0, 6) = 3
        self.assertAlmostEqual(tests['average']['error'], 4 + 3)
        self.assertEqual(tests['average']['actual'], 6)

    def test_season_wins(self):
        year = [10, 10, 10, 10, 10, 90]
        tests = fc.compare_methods(year * 3, 6, 6)
        self.assertEqual(tests['last_year']['error'], 0)
        self.assertEqual(fc.best_method(tests), 'last_year')

    def test_left_out(self):
        # without stock more than half of the period, and used less than the others on average (11)
        history, empty = [10, 2, 12, 30], [0, 0.6, 0.5, 1]
        self.assertEqual(fc.left_out(history, 0, empty), {1: 'stockout'})
        # bought for each order, never in stock: every period counts
        self.assertEqual(fc.left_out(history, 0, [1, 1, 1, 1]), {})
        # Q1 = median = Q3 = 10: above 20
        self.assertEqual(fc.left_out([10, 10, 10, 10, 21, 10, 10], outliers=True), {4: 'outlier'})
        self.assertEqual(fc.left_out([10, 10, 10, 10, 20, 10, 10], outliers=True), {})
        # mostly zeros: a sale is not an exception
        self.assertEqual(fc.left_out([0, 0, 0, 0, 5, 0, 0], outliers=True), {})
        # before the product existed
        self.assertEqual(fc.known_periods([0, 0, 4, 5], 2), [(2, 4), (3, 5)])

    def test_deviation(self):
        self.assertEqual(fc.deviation({'square': 50, 'count': 2}, [], 12), 5)
        # 2, 4, 6: variance (4 + 0 + 4) / 2
        self.assertEqual(fc.deviation(None, [(0, 2), (1, 4), (2, 6)], 12), 2)
        self.assertEqual(fc.deviation(None, [(0, 2)], 12), 0)

    def test_empty_shares(self):
        # periods of 10 days from 0 and 10, today is 24; 5 came on day 4, were used on day 12, 8 came on day 18
        changes = [(18, 8), (12, -5), (4, 5)]
        # empty: 0-3, then 13-17 (12 started with stock, 18 ended with some)
        self.assertEqual(fc.empty_shares(8, changes, [0, 10, 20], 24), [0.4, 0.5])
        # in and out on the same day, nothing else ever
        self.assertEqual(fc.empty_shares(0, [(5, 0)], [0, 10, 20], 24), [1, 1])
        self.assertEqual(fc.empty_shares(3, [], [0, 10, 20], 24), [0, 0])

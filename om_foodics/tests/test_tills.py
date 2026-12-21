import copy

from odoo import fields
from odoo.tests import tagged

from .common import DAY, TILLS, FoodicsCommon, mock_foodics


def counted_tills():
    """ The tills of the day with their counts: Ali is 4 short, Huda 1 over (3 short for the day). """
    tills = copy.deepcopy(TILLS)
    tills[0].update(estimated_cash=49.45, closing_amount=45.45, variance=-4)
    tills[1].update(estimated_cash=7, closing_amount=8, variance=1)
    return tills


@tagged('post_install', '-at_install')
class TestFoodicsTills(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connect()
        cls.import_menu()

    def session_of(self, external_id):
        return self.env['om.foodics.session'].search([('backend_id', '=', self.backend.id),
                                                      ('external_id', '=', external_id)])

    @staticmethod
    def difference_lines(session):
        return session.statement_line_ids.filtered(lambda l: 'Cash difference' in (l.payment_ref or ''))

    def assert_difference(self, binding, difference):
        """ The cash counted of the closed session is what Odoo expects plus ``difference``, posted as the
        cash difference of the session on the business day. """
        session = binding.record_id
        self.assertEqual(session.state, 'closed')
        cash = sum(session.order_ids.payment_ids.filtered(lambda p: p.payment_method_id.is_cash_count).mapped('amount'))
        self.assertAlmostEqual(session.cash_register_balance_end_real,
                               session.cash_register_balance_start + cash + difference)
        line = self.difference_lines(session)
        if not difference:
            self.assertFalse(line)
            return
        self.assertAlmostEqual(sum(line.mapped('amount')), difference)
        self.assertEqual(set(line.mapped('date')), {fields.Date.to_date(DAY)}, "on the business day")
        journal = session.cash_journal_id
        account = journal.loss_account_id if difference < 0 else journal.profit_account_id
        self.assertIn(account, line.move_id.line_ids.account_id)

    def test_day_session_takes_the_tills_of_the_day(self):
        self.import_day(tills=counted_tills())
        binding = self.session_of(f'day:br-1:{DAY}')
        self.assertTrue(binding.till_counted)
        self.assertAlmostEqual(binding.cash_counted, 53.45)
        self.assertAlmostEqual(binding.cash_expected, 56.45)
        self.assertAlmostEqual(binding.cash_difference, -3.0)
        self.assert_difference(binding, -3.0)

    def test_till_session_takes_its_till(self):
        self.backend.session_mode = 'till'
        self.import_day(tills=counted_tills())
        self.assert_difference(self.session_of('till:till-1'), -4.0)
        self.assert_difference(self.session_of('till:till-2'), 1.0)
        # the orders of no till (no device, two tills open at the time) are in a day session, no count
        rest = self.session_of(f'day:br-1:{DAY}')
        self.assertFalse(rest.till_counted)
        self.assert_difference(rest, 0.0)

    def test_without_counts_counted_is_expected(self):
        self.import_day()
        binding = self.session_of(f'day:br-1:{DAY}')
        self.assertFalse(binding.till_counted)
        self.assert_difference(binding, 0.0)

    def test_tills_not_allowed(self):
        """ Without the operations.read scope Foodics refuses the tills: closed as before. """
        routes = self.routes()
        routes['GET tills'] = (403, {'message': 'This action is unauthorized.'})
        with mock_foodics(routes):
            self.backend._fdk_import_day(self.branch(), fields.Date.to_date(DAY))
        binding = self.session_of(f'day:br-1:{DAY}')
        self.assert_difference(binding, 0.0)

    def test_late_session_does_not_count_twice(self):
        sample = self.sample()
        self.import_day(orders=[o for o in sample if o['id'] != 'o-6'], tills=counted_tills())
        self.import_day(orders=sample, tills=counted_tills())
        late = self.session_of(f'day:br-1:{DAY}:2')
        self.assertTrue(late.record_id)
        self.assertFalse(late.till_counted)
        self.assert_difference(late, 0.0)
        self.assertAlmostEqual(self.session_of(f'day:br-1:{DAY}').cash_difference, -3.0)

    def test_difference_without_cash_orders(self):
        """ No cash sale that day, cash missing in the till: the difference is still on the business day. """
        tills = counted_tills()[:1]
        tills[0].update(estimated_cash=0, closing_amount=-2, variance=-2)
        orders = [o for o in self.sample() if o['id'] in ('o-2', 'o-6')]
        self.import_day(orders=orders, tills=tills)
        self.assert_difference(self.session_of(f'day:br-1:{DAY}'), -2.0)

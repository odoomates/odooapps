from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MpsCommon


@tagged('post_install', '-at_install')
class TestMpsDemand(MpsCommon):
    """ Forecast, and what uses it up """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = cls.make_product('Table', delay=0)
        cls.plan_products(cls.table)
        cls.Forecast = cls.env['om.mps.forecast']

    def forecast(self, quantity, first, last, product=None):
        return self.Forecast._set_forecast(
            product or self.table, self.warehouse, self.date(first), self.date(last), quantity)

    def left(self, product=None, **options):
        return dict(self.node(product or self.table, **options).forecast_left)

    def test_orders_use_the_forecast_up(self):
        self.forecast(100, 5, 5)
        self.make_move(self.table, 30, 5)
        self.assertEqual(self.left(), {5: 70})
        self.assertEqual(self.suggestions(self.table), [(5, 5, 100)])
        # beyond the forecast, the orders are the demand
        self.make_move(self.table, 90, 5)
        self.assertEqual(self.left(), {})
        self.assertEqual(self.suggestions(self.table), [(5, 5, 120)])

    def test_done_deliveries_use_the_forecast_up(self):
        self.env['stock.quant']._update_available_quantity(self.table, self.stock, 60)
        self.forecast(100, -2, 3)
        self.make_move(self.table, 60, -1, done=True)
        node = self.node(self.table)
        self.assertEqual(node.stock, 0)
        self.assertEqual(sum(node.forecast_left.values()), 40)
        self.assertEqual(min(node.forecast_left), 0, "the rest is spread from today on")

    def test_other_outgoing_does_not_use_the_forecast_up(self):
        chair = self.make_product('Chair')
        self.make_bom(chair, [(self.table, 1)])
        self.forecast(100, 5, 5)
        self.make_order(chair, 10, 5)
        self.make_move(self.table, 5, 5, destination=self.env['stock.location'].create({
            'name': 'Elsewhere', 'usage': 'internal', 'company_id': self.company.id}))
        self.assertEqual(self.left(), {5: 100})
        self.assertEqual(self.suggestions(self.table), [(5, 5, 115)])

    def test_deliveries_outside_the_dates_do_not_count(self):
        self.forecast(100, 5, 8)
        self.make_move(self.table, 30, 4)
        self.make_move(self.table, 30, 9)
        self.assertEqual(sum(self.left().values()), 100)

    def test_same_rest_by_day_week_and_month(self):
        """ The period on the screen does not change what is left: the dates of the forecast decide. """
        self.forecast(70, 1, 7)
        # one big order on one day, more than the share of that day
        self.make_move(self.table, 50, 2)
        for period, count in (('day', 20), ('week', 4), ('month', 2)):
            with self.subTest(period=period):
                self.assertAlmostEqual(sum(self.left(period=period, count=count).values()), 20)

    def test_replacing_a_part_keeps_the_rest(self):
        self.forecast(100, 1, 10)
        self.forecast(5, 4, 5)
        lines = self.Forecast.search([('product_id', '=', self.table.id)])
        self.assertEqual(
            [((line.date_from - self.today).days, (line.date_to - self.today).days, line.quantity) for line in lines],
            [(1, 3, 30), (4, 5, 5), (6, 10, 50)])
        self.forecast(0, 1, 10)
        self.assertFalse(self.Forecast.search([('product_id', '=', self.table.id)]))

    def test_no_overlap(self):
        self.forecast(100, 1, 10)
        with self.assertRaises(ValidationError):
            self.Forecast.create({
                'product_id': self.table.id, 'warehouse_id': self.warehouse.id,
                'date_from': self.date(10), 'date_to': self.date(12), 'quantity': 5})

    def test_past_forecast_is_over(self):
        self.Forecast.create({
            'product_id': self.table.id, 'warehouse_id': self.warehouse.id,
            'date_from': self.today - timedelta(days=9), 'date_to': self.today - timedelta(days=2), 'quantity': 50})
        self.assertEqual(self.left(), {})
        self.assertEqual(self.suggestions(self.table), [])

    def test_forecast_of_a_kit(self):
        """ 10 sets of 1 table and 4 chairs; chairs delivered, in sets or not, use their part up once. """
        chair = self.make_product('Chair', delay=0)
        kit = self.make_product('Set', is_storable=False)
        self.make_bom(kit, [(self.table, 1), (chair, 4)], type='phantom')
        self.plan_products(kit, chair)
        self.forecast(10, 5, 5, product=kit)
        self.forecast(8, 5, 5, product=chair)
        self.make_move(chair, 12, 5)
        self.assertEqual(self.left(self.table), {5: 10})
        self.assertEqual(self.left(chair), {5: 36})
        self.assertEqual(self.suggestions(chair), [(5, 5, 48)])
        self.assertEqual(self.node(kit).orders, [])

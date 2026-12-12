from odoo import Command
from odoo.tests import tagged

from .common import OmCommissionCommon


@tagged('post_install', '-at_install')
class TestCommissionSale(OmCommissionCommon):

    def test_sales_basis_counts_orders_once(self):
        plan = self._create_plan(base='order')
        order = self._order([(self.chair, 2), (self.desk, 1)])
        self._order([(self.desk, 1)], confirm=False)
        cancelled = self._order([(self.desk, 3)])
        cancelled._action_cancel()
        self._invoice_order(order, '2026-01-20')
        self._compute(plan)
        self.assertEqual(self._total(plan), 70.0, 'Confirmed orders count once, never their invoices.')
        self.assertEqual(set(self._lines(plan).mapped('order_id')), {order})
        self.assertFalse(self._lines(plan).move_id)

    def test_sales_basis_discount_and_currency(self):
        eur = self.setup_other_currency('EUR', rates=[('2026-01-01', 2.0)])
        pricelist = self.env['product.pricelist'].create({'name': 'EUR', 'currency_id': eur.id})
        plan = self._create_plan(base='order')
        order = self._order([(self.chair, 2)], pricelist_id=pricelist.id)
        order.order_line.write({'price_unit': 100.0, 'discount': 10.0})
        self._compute(plan)
        line = self._lines(plan)
        self.assertEqual(line.base_amount, 90.0, '180 EUR after discount, at 2 EUR per dollar.')
        self.assertEqual(line.amount, 9.0)

    def test_clawback_cancelled_order(self):
        plan = self._create_plan(base='order')
        order = self._order([(self.chair, 2), (self.desk, 1)])
        self._compute(plan)
        self._settle('2026-01-31')
        order._action_cancel()
        self._compute(plan)
        self.assertEqual(self._total(plan, is_clawback=True), -70.0)
        self.assertEqual(self._total(plan), 0.0)
        self._compute(plan)
        self.assertEqual(self._total(plan, is_clawback=True), -70.0)

    def test_margin_with_and_without_cost(self):
        rules = [Command.create({'applies_on': 'all', 'compute_type': 'margin', 'rate': 50.0})]
        on_sales = self._create_plan(name='Sales', base='order', rule_ids=rules)
        on_invoices = self._create_plan(name='Invoices', base='invoice', rule_ids=rules)
        order = self._order([(self.chair, 2), (self.desk, 1)])
        self._invoice_order(order, '2026-01-20')
        self._invoice([(self.chair, 1, 100.0)], user=self.seller_2)
        self._compute(on_sales | on_invoices)
        # Chair: (100 - 60) x 2 = 80; desk without cost: 500.
        self.assertEqual(self._total(on_sales, product_id=self.chair.id), 40.0)
        self.assertEqual(self._total(on_sales, product_id=self.desk.id), 250.0)
        self.assertEqual(self._total(on_invoices, user_id=self.seller_1.id, product_id=self.chair.id), 40.0)
        self.assertEqual(self._total(on_invoices, user_id=self.seller_1.id, product_id=self.desk.id), 250.0)
        self.assertEqual(self._total(on_invoices, user_id=self.seller_2.id), 20.0,
                         'Without a sales order, the cost of the product.')

    def test_tiers_targets_and_cap(self):
        plan = self._create_plan(
            base='order', commission_type='target', target_amount=1000.0, cap_amount=40.0,
            tier_ids=[Command.create({'achievement_from': 0.0, 'rate': 2.0}),
                      Command.create({'achievement_from': 100.0, 'rate': 5.0})],
            target_ids=[Command.create({'user_id': self.seller_2.id, 'target_amount': 2000.0})])
        self._order([(self.desk, 3)], user=self.seller_1)
        self._order([(self.desk, 3)], user=self.seller_2)
        self._compute(plan)
        # Seller 1: 1500 of 1000 = 150%, 5% = 75, capped to 40. Seller 2: 1500 of 2000 = 75%, 2% = 30.
        self.assertEqual(self._total(plan, user_id=self.seller_1.id), 40.0)
        self.assertTrue(self._lines(plan, user_id=self.seller_1.id).capped)
        self.assertEqual(self._total(plan, user_id=self.seller_2.id), 30.0)
        achievements = self.env['om.commission.achievement'].search([('plan_id', '=', plan.id)])
        by_user = {a.user_id: a for a in achievements}
        self.assertEqual(by_user[self.seller_1].achievement, 150.0)
        self.assertEqual(by_user[self.seller_1].commission, 40.0)
        self.assertEqual(by_user[self.seller_2].achievement, 75.0)
        self.assertEqual(by_user[self.seller_2].rate, 2.0)

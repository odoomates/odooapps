from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools import date_utils

from odoo.addons.om_sale_commission.tests.common import OmCommissionCommon
from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged('post_install', '-at_install')
class TestCommissionPos(TestPoSCommon, OmCommissionCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.basic_config
        cls.config.crm_team_id = cls.team
        cls.chair.available_in_pos = True
        cls.desk.available_in_pos = True

    def _pos_order(self, lines, day=None, customer=False, is_invoiced=False, **values):
        data = self.create_ui_order_data(lines, customer=customer, is_invoiced=is_invoiced)
        order_id = self.env['pos.order'].sync_from_ui([data])['pos.order'][0]['id']
        order = self.env['pos.order'].browse(order_id)
        if day:
            order.date_order = fields.Datetime.to_datetime(day).replace(hour=12)
        if values:
            order.write(values)
        return order

    def _pos_refund(self, order, quantity, day=None):
        refund = order._refund()
        refund.lines.qty = -quantity
        refund.lines._onchange_amount_line_all()
        refund._compute_prices()
        self.make_payment(refund, self.cash_pm1, refund.amount_total)
        if day:
            refund.date_order = fields.Datetime.to_datetime(day).replace(hour=12)
        return refund

    def _this_month(self):
        today = fields.Date.context_today(self.env.user)
        return date_utils.start_of(today, 'month'), date_utils.end_of(today, 'month')

    def test_sales_basis_with_pos_order_and_refund(self):
        plan = self._create_plan(base='order')
        self.open_new_session()
        order = self._pos_order([(self.chair, 2)], day='2026-01-12')
        self._order([(self.chair, 2), (self.desk, 1)], user=self.seller_1)
        refund = self._pos_refund(order, 1, day='2026-02-03')
        self._compute(plan)
        pos_lines = self._lines(plan, user_id=self.env.user.id)
        self.assertEqual(self._total(plan, user_id=self.seller_1.id), 70.0)
        self.assertEqual(self._total(plan, user_id=self.env.user.id, period_start='2026-01-01'), 20.0)
        self.assertEqual(self._total(plan, user_id=self.env.user.id, period_start='2026-02-01'), -10.0)
        self.assertEqual(pos_lines.pos_order_id, order | refund)
        self.assertEqual(self._lines(plan, user_id=self.env.user.id, period_start='2026-01-01').team_id, self.team)

    def test_pos_refund_of_approved_order_at_original_rate(self):
        plan = self._create_plan(
            base='order', commission_type='target', target_amount=1000.0,
            tier_ids=[Command.create({'achievement_from': 0.0, 'rate': 2.0}),
                      Command.create({'achievement_from': 100.0, 'rate': 5.0})])
        self.open_new_session()
        order = self._pos_order([(self.desk, 3)], day='2026-01-12')
        self._compute(plan)
        self.assertEqual(self._total(plan), 75.0)
        self._settle('2026-01-31')
        self._pos_refund(order, 1, day='2026-02-03')
        self._compute(plan)
        refund_line = self._lines(plan, period_start='2026-02-01')
        self.assertTrue(refund_line.is_clawback)
        self.assertEqual(refund_line.amount, -25.0, 'The refund takes back 5% of 500, the rate of January.')
        self.assertEqual(self._total(plan), 50.0)

    def test_invoiced_pos_order_counted_once(self):
        date_from, date_to = self._this_month()
        on_sales = self._create_plan(name='Sales', base='order')
        on_invoices = self._create_plan(name='Invoices', base='invoice')
        with_pos = self._create_plan(name='Invoices and POS', base='invoice', include_pos_orders=True)
        on_payments = self._create_plan(name='Payments and POS', base='payment', include_pos_orders=True)
        self.open_new_session()
        invoiced = self._pos_order([(self.chair, 2)], customer=self.customer, is_invoiced=True)
        self.assertTrue(invoiced.account_move)
        self._pos_order([(self.desk, 1)])
        plans = on_sales | on_invoices | with_pos | on_payments
        self._compute(plans, date_from, date_to)
        self.assertEqual(self._total(on_sales), 70.0)
        self.assertFalse(self._lines(on_sales).move_id, 'On the sales basis, the POS order and not its invoice.')
        self.assertEqual(self._total(on_invoices), 20.0, 'Only the invoice.')
        self.assertEqual(self._total(with_pos), 70.0, 'The invoice and the order that is not invoiced.')
        self.assertEqual(self._lines(with_pos, product_id=self.chair.id).move_id, invoiced.account_move)
        self.assertEqual(self._total(on_payments), 70.0, 'The invoice is paid at the till.')

    def test_pos_order_invoiced_after_approval(self):
        date_from, date_to = self._this_month()
        plan = self._create_plan(base='invoice', include_pos_orders=True)
        self.open_new_session()
        order = self._pos_order([(self.chair, 2)], customer=self.customer)
        self._compute(plan, date_from, date_to)
        self._settle(date_to, date_from=date_from)
        order.action_pos_order_invoice()
        self._compute(plan, date_from, date_to)
        self.assertEqual(self._total(plan, is_clawback=True), -20.0)
        self.assertEqual(self._total(plan, move_id=order.account_move.id), 20.0)
        self.assertEqual(self._total(plan), 20.0, 'The order counts once, with its invoice.')

    def test_margin_from_pos_cost(self):
        date_from, date_to = self._this_month()
        plan = self._create_plan(base='order', rule_ids=[
            Command.create({'applies_on': 'all', 'compute_type': 'margin', 'rate': 50.0})])
        self.open_new_session()
        self._pos_order([(self.chair, 2), (self.desk, 1)])
        self._compute(plan, date_from, date_to)
        # Chair: (100 - 60) x 2 = 80, desk without cost: 500.
        self.assertEqual(self._total(plan, product_id=self.chair.id), 40.0)
        self.assertEqual(self._total(plan, product_id=self.desk.id), 250.0)
        session = self.pos_session
        session.close_session_from_ui({self.cash_pm1.id: sum(session.order_ids.payment_ids.mapped('amount'))})
        self.assertEqual(session.state, 'closed')
        self.chair.standard_price = 80.0
        self._compute(plan, date_from, date_to)
        self.assertEqual(self._total(plan, product_id=self.chair.id), 40.0,
                         'After the closing, the cost stored on the order line.')

    def test_other_currency_pos(self):
        date_from, date_to = self._this_month()
        plan = self._create_plan(base='order')
        self.config = self.other_currency_config
        self.config.crm_team_id = self.team
        self.open_new_session()
        order = self._pos_order([(self.chair, 2)])
        self.assertEqual(order.amount_total, 100.0, '200 dollars at 0.5 euro per dollar.')
        self._compute(plan, date_from, date_to)
        self.assertEqual(self._lines(plan).base_amount, 200.0, 'In the currency of the company.')

    def test_employee_salesperson(self):
        if 'employee_id' not in self.env['pos.order']._fields:
            self.skipTest('Point of Sale employees (pos_hr) are not installed.')
        date_from, date_to = self._this_month()
        user_plan = self._create_plan(name='Salespersons', base='order')
        team_plan = self._create_plan(name='Teams', plan_type='team', base='order', team_split='seller')
        employee = self.env['hr.employee'].sudo().create({'name': 'Cashier', 'user_id': self.seller_2.id})
        no_user = self.env['hr.employee'].sudo().create({'name': 'Cashier Without User'})
        self.open_new_session()
        self._pos_order([(self.chair, 2)], employee_id=employee.id)
        self._pos_order([(self.desk, 1)], employee_id=no_user.id)
        self._compute(user_plan | team_plan, date_from, date_to)
        self.assertEqual(self._lines(user_plan).user_id, self.seller_2, 'The user of the employee, not of the till.')
        self.assertEqual(self._total(user_plan), 20.0)
        self.assertEqual(self._total(team_plan, user_id=self.seller_2.id), 20.0)
        self.assertEqual(self._total(team_plan, user_id=self.leader.id), 50.0,
                         'Without a salesperson, the team commission goes to the team leader.')

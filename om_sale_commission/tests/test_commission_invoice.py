from odoo import Command
from odoo.tests import tagged

from .common import OmCommissionCommon


@tagged('post_install', '-at_install')
class TestCommissionInvoice(OmCommissionCommon):

    def test_credit_note_in_another_period(self):
        plan = self._create_plan(base='invoice')
        invoice = self._invoice([(self.chair, 5, 100.0)], day='2026-01-15')
        self._compute(plan)
        self.assertEqual(self._total(plan), 50.0)
        self._settle('2026-01-31')
        self._refund(invoice, '2026-02-05', quantity=2)
        self._compute(plan)
        refund_line = self._lines(plan, period_start='2026-02-01')
        self.assertEqual(refund_line.amount, -20.0)
        self.assertTrue(refund_line.is_clawback, 'The credit note takes back an approved commission.')
        self.assertEqual(self._lines(plan, period_start='2026-01-01').state, 'approved')
        self.assertEqual(self._total(plan), 30.0)
        # Recomputing changes nothing.
        self._compute(plan)
        self.assertEqual(self._total(plan), 30.0)
        self.assertEqual(len(self._lines(plan)), 2)

    def test_multi_currency_invoice(self):
        eur = self.setup_other_currency('EUR', rates=[('2026-01-01', 2.0)])
        plan = self._create_plan(base='invoice')
        self._invoice([(self.chair, 3, 90.0)], currency=eur, day='2026-01-15')
        self._compute(plan)
        line = self._lines(plan)
        self.assertEqual(line.base_amount, 135.0, 'The revenue is in the currency of the company.')
        self.assertEqual(line.amount, 13.5)

    def test_down_payment_and_final_invoice(self):
        plan = self._create_plan(base='invoice')
        fixed_plan = self._create_plan(name='Fixed', base='invoice', rule_ids=[
            Command.create({'applies_on': 'all', 'compute_type': 'fixed', 'fixed_amount': 5.0})])
        order = self._order([(self.desk, 2)])
        down_payment = self._create_down_payment_invoice(order, 'percentage', 30)
        down_payment.invoice_date = '2026-01-20'
        down_payment.action_post()
        self._compute(plan | fixed_plan)
        self.assertFalse(self._lines(plan), 'A down payment is an advance, not a sale.')
        self.assertFalse(self._lines(fixed_plan))
        final = self._create_final_invoice(order)
        final.invoice_date = '2026-02-10'
        final.action_post()
        self.assertEqual(final.amount_untaxed, 700.0)
        self._compute(plan | fixed_plan)
        self.assertEqual(self._total(plan), 100.0, 'The final invoice counts the whole sale once.')
        self.assertEqual(self._lines(plan).period_start.isoformat(), '2026-02-01')
        self.assertEqual(self._total(fixed_plan), 10.0)

    def test_multi_company(self):
        company_2 = self.setup_other_company(name='Company 2')['company']
        plan = self._create_plan(base='invoice', name='Company 1')
        plan_2 = self._create_plan(base='invoice', name='Company 2', company_id=company_2.id)
        self._invoice([(self.chair, 5, 100.0)], user=self.env.user)
        self.env['account.move'].with_company(company_2).create({
            'move_type': 'out_invoice',
            'partner_id': self.customer.id,
            'invoice_user_id': self.env.user.id,
            'invoice_date': '2026-01-15',
            'invoice_line_ids': [Command.create({'product_id': self.chair.id, 'quantity': 3, 'price_unit': 100.0,
                                                 'tax_ids': False})],
        }).action_post()
        self._compute(plan | plan_2)
        self.assertEqual(self._total(plan), 50.0)
        self.assertEqual(self._total(plan_2), 30.0)
        self.assertEqual(self._lines(plan_2).company_id, company_2)

    def test_reseller_commission(self):
        silver = self.env['om.commission.grade'].create({'name': 'Silver'})
        other = self.env['res.partner'].create({'name': 'Other Reseller', 'om_commission_grade_id': silver.id})
        gold = self.env['om.commission.grade'].create({'name': 'Gold'})
        self.reseller.om_commission_grade_id = gold
        plan = self._create_plan(plan_type='partner', base='invoice', grade_ids=gold.ids,
                                 rule_ids=[Command.create({'applies_on': 'all', 'compute_type': 'fixed',
                                                           'fixed_amount': 2.0})])
        self.customer.om_referrer_id = self.reseller
        order = self._order([(self.chair, 5)])
        self.assertEqual(order.om_referrer_id, self.reseller)
        invoice = self._invoice_order(order, '2026-01-15')
        self.assertEqual(invoice.om_referrer_id, self.reseller)
        self._invoice([(self.chair, 4, 100.0)], partner=self.env['res.partner'].create(
            {'name': 'Customer 2', 'om_referrer_id': other.id}), om_referrer_id=other.id)
        self._compute(plan)
        line = self._lines(plan)
        self.assertEqual(line.partner_id, self.reseller, 'Only the resellers of the grades of the plan earn.')
        self.assertFalse(line.user_id)
        self.assertEqual(line.amount, 10.0)

    def test_clawback_cancelled_invoice(self):
        plan = self._create_plan(base='invoice')
        invoice = self._invoice([(self.chair, 5, 100.0)], day='2026-01-15')
        self._compute(plan)
        self._settle('2026-01-31')
        invoice.button_draft()
        invoice.button_cancel()
        self._compute(plan)
        clawback = self._lines(plan, is_clawback=True)
        self.assertEqual(clawback.amount, -50.0)
        self.assertEqual(clawback.origin_line_id, self._lines(plan, is_clawback=False))
        self._compute(plan)
        self.assertEqual(len(self._lines(plan, is_clawback=True)), 1, 'A commission is taken back once.')

    def test_team_split_and_leader_override(self):
        equal = self._create_plan(name='Equal', plan_type='team', base='invoice', team_split='equal',
                                  manager_override=10.0)
        seller = self._create_plan(name='Seller', plan_type='team', base='invoice', team_split='seller',
                                   manager_override=10.0)
        self._invoice([(self.desk, 2, 500.0)], user=self.seller_1)
        self._compute(equal | seller)
        self.assertEqual(self._total(equal, user_id=self.seller_1.id, role='member'), 50.0)
        self.assertEqual(self._total(equal, user_id=self.seller_2.id, role='member'), 50.0)
        self.assertEqual(self._total(equal, user_id=self.leader.id, role='leader'), 10.0)
        self.assertEqual(self._total(seller, user_id=self.seller_1.id, role='member'), 100.0)
        self.assertFalse(self._lines(seller, user_id=self.seller_2.id))
        self.assertEqual(self._total(seller, user_id=self.leader.id, role='leader'), 10.0)

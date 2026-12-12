from odoo.tests import tagged

from .common import OmCommissionCommon


@tagged('post_install', '-at_install')
class TestCommissionStatement(OmCommissionCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.om_commission_product_id = cls._create_product(name='Commission', type='service',
                                                                       taxes_id=False)

    def _pay_bill(self, statement, day):
        statement.action_create_bill()
        bill = statement.move_id
        bill.invoice_date = day
        bill.action_post()
        self._pay(bill, day)
        return bill

    def test_statement_bill_paid(self):
        plan = self._create_plan(base='invoice')
        self._invoice([(self.chair, 5, 100.0)], day='2026-01-15')
        self._compute(plan)
        statement = self._settle('2026-01-31', payout_method='bill')
        self.assertEqual(statement.amount_total, 50.0)
        self.assertEqual(statement.partner_id, self.seller_1.partner_id)
        bill = self._pay_bill(statement, '2026-02-05')
        self.assertEqual(bill.move_type, 'in_invoice')
        self.assertEqual(bill.amount_total, 50.0)
        self.assertEqual(statement.state, 'paid')
        self.assertEqual(self._lines(plan).state, 'paid')

    def test_clawback_after_paid_statement(self):
        plan = self._create_plan(base='invoice')
        invoice = self._invoice([(self.chair, 5, 100.0)], day='2026-01-15')
        self._compute(plan)
        self._pay_bill(self._settle('2026-01-31', payout_method='bill'), '2026-02-05')
        self._refund(invoice, '2026-02-10')
        self._compute(plan)
        self.assertEqual(self._total(plan, is_clawback=True), -50.0)
        statement = self._settle('2026-02-28', date_from='2026-02-01', payout_method='bill')
        self.assertEqual(statement.amount_total, -50.0)
        statement.action_create_bill()
        self.assertEqual(statement.move_id.move_type, 'in_refund', 'A negative statement is a vendor credit note.')
        self.assertEqual(statement.move_id.amount_total, 50.0)

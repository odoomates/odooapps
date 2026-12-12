from odoo.tests import tagged
from odoo.tools.sql import column_exists

from .common import OmCommissionCommon


@tagged('post_install', '-at_install')
class TestCommissionPayment(OmCommissionCommon):

    def test_paid_invoice_counts_when_fully_paid(self):
        plan = self._create_plan(base='payment')
        invoice = self._invoice([(self.desk, 2, 500.0)], day='2026-01-15')
        self._pay(invoice, '2026-01-20', amount=400.0)
        self._compute(plan)
        self.assertFalse(self._lines(plan), 'A partly paid invoice does not count yet.')
        self._pay(invoice, '2026-02-10', amount=600.0)
        self._compute(plan)
        line = self._lines(plan)
        self.assertEqual(line.amount, 100.0)
        self.assertEqual(line.date.isoformat(), '2026-02-10')

    def test_partial_payments_in_proportion(self):
        plan = self._create_plan(base='payment', payment_split=True)
        invoice = self._invoice([(self.desk, 2, 500.0)], day='2026-01-15')
        payment = self._pay(invoice, '2026-01-20', amount=400.0)
        self._pay(invoice, '2026-02-10', amount=600.0)
        self._compute(plan)
        self.assertEqual(self._total(plan, period_start='2026-01-01'), 40.0)
        self.assertEqual(self._total(plan, period_start='2026-02-01'), 60.0)
        self.assertEqual(self._lines(plan, period_start='2026-02-01').date.isoformat(), '2026-02-10')
        # The January payment is cancelled after its commission was approved: it is taken back.
        self._settle('2026-01-31')
        payment.action_draft()
        payment.action_cancel()
        self._compute(plan)
        self.assertEqual(self._total(plan, is_clawback=True), -40.0)
        self.assertEqual(self._total(plan), 60.0)

    def test_partial_payment_with_credit_note(self):
        plan = self._create_plan(base='payment', payment_split=True)
        invoice = self._invoice([(self.desk, 2, 500.0)], day='2026-01-15')
        self._pay(invoice, '2026-01-20', amount=500.0)
        self._refund(invoice, '2026-02-05', quantity=1)
        # in payment until the bank is reconciled when the accounting app keeps that status
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        self._compute(plan)
        self.assertEqual(self._total(plan), 50.0, 'Only what the customer paid earns a commission.')

    def test_upgrade_invoices_counted_when_paid(self):
        """Plans of the first version that counted invoices when paid get the payment basis."""
        plan = self._create_plan(base='invoice')
        plan_posted = self._create_plan(base='invoice')
        cr = self.env.cr
        cr.execute("ALTER TABLE om_commission_plan ADD COLUMN invoice_state varchar")
        cr.execute("UPDATE om_commission_plan SET invoice_state = 'paid' WHERE id = %s", [plan.id])
        cr.execute("UPDATE om_commission_plan SET invoice_state = 'posted' WHERE id = %s", [plan_posted.id])
        self.env['om.commission.plan'].init()
        self.env.invalidate_all()
        self.assertEqual(plan.base, 'payment')
        self.assertEqual(plan_posted.base, 'invoice')
        self.assertFalse(column_exists(cr, 'om_commission_plan', 'invoice_state'))

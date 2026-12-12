import io
import zipfile

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestQatarWithholding(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('qa')
    @AccountTestInvoicingCommon.setup_chart_template('qa')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.royalties = cls.chart.ref('om_qa_wht_royalties')
        cls.services = cls.chart.ref('om_qa_wht_services')
        cls.payable = cls.chart.ref('om_qa_wht_payable')
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Northwind Software GmbH', 'vat': 'DE136695976', 'is_company': True,
            'country_id': cls.env.ref('base.de').id})

    def bill(self, day, amount, tax, partner=None, ref='INV-1'):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.vendor).id, 'ref': ref,
            'invoice_date': fields.Date.to_date(day), 'date': fields.Date.to_date(day),
            'invoice_line_ids': [Command.create({'name': 'Licence', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        bill.action_post()
        return bill

    def pay(self, bill, day):
        return self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create(
                {'payment_date': fields.Date.to_date(day)})._create_payments()

    def statement(self, month='2026-11-01'):
        statement = self.env['om.l10n.qa.wht.statement'].create({
            'company_id': self.company.id, 'date_from': month})
        statement.action_compute()
        return statement

    def test_taxes(self):
        """One withholding tax per type of payment at 5 %, withheld on payment, credited to Withholding Tax
        Payable."""
        types = ['royalties', 'technical', 'interest', 'commissions', 'brokerage', 'directors', 'attendance',
                 'services']
        for wht_type in types:
            tax = self.chart.ref('om_qa_wht_%s' % wht_type)
            self.assertEqual(tax.om_qa_wht_type, wht_type)
            self.assertEqual((tax.amount, tax.is_withholding_tax, tax.type_tax_use), (-5.0, True, 'purchase'))
            self.assertEqual(tax.invoice_repartition_line_ids.account_id, self.payable)
        self.assertEqual(self.payable.account_type, 'liability_current')

    def test_statement_and_reconciliation(self):
        """Payments of November: the statement groups them per payee and type, the register and the payable
        account agree; a manual credit on the payable account shows as a difference; the due date is the 15th of
        December; the paid statement of October is no longer expected in the balance."""
        october = self.pay(self.bill('2026-10-02', 2000.0, self.royalties), '2026-10-20')
        self.assertEqual(sum(october.withholding_line_ids.mapped('amount')), 100.0)
        self.pay(self.bill('2026-11-03', 10000.0, self.royalties), '2026-11-10')
        self.pay(self.bill('2026-11-04', 6000.0, self.royalties, ref='INV-2'), '2026-11-18')
        other = self.env['res.partner'].create({'name': 'Lumen Advisory Ltd', 'is_company': True})
        self.pay(self.bill('2026-11-05', 4000.0, self.services, other, 'S-7'), '2026-11-25')
        self.pay(self.bill('2026-12-01', 1000.0, self.services, other, 'S-8'), '2026-12-02')

        first = self.statement('2026-10-01')
        self.assertEqual(first.tax_total, 100.0)
        # October paid to the GTA in November
        payment = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2026-11-12',
            'line_ids': [Command.create({'account_id': self.payable.id, 'debit': 100.0, 'name': 'GTA'}),
                         Command.create({'account_id': self.company_data['default_journal_bank']
                                        .default_account_id.id, 'credit': 100.0, 'name': 'GTA'})],
        })
        payment.action_post()
        first.payment_move_id = payment
        self.assertEqual(first.paid_amount, 100.0)

        statement = self.statement()
        self.assertEqual(str(statement.date_due), '2026-12-15')
        rows = {(line.partner_id, line.wht_type): (line.base_amount, line.tax_amount) for line in statement.line_ids}
        self.assertEqual(rows, {(self.vendor, 'royalties'): (16000.0, 800.0), (other, 'services'): (4000.0, 200.0)})
        self.assertEqual((statement.base_total, statement.tax_total, statement.register_total),
                         (20000.0, 1000.0, 1000.0))
        self.assertEqual((statement.rec_opening, statement.rec_withheld, statement.rec_other, statement.rec_paid,
                          statement.rec_closing), (100.0, 1000.0, 0.0, 100.0, 1000.0))
        self.assertEqual((statement.rec_expected, statement.rec_difference), (1000.0, 0.0))
        checks = statement.check_ids.mapped('check')
        self.assertIn('tin', checks)
        self.assertNotIn('account', checks)

        # a manual entry crediting the payable account in November: difference shown
        manual = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2026-11-28',
            'line_ids': [Command.create({'account_id': self.payable.id, 'credit': 30.0, 'name': 'Manual'}),
                         Command.create({'account_id': self.company_data['default_account_expense'].id,
                                         'debit': 30.0, 'name': 'Manual'})],
        })
        manual.action_post()
        statement.action_compute()
        self.assertEqual((statement.rec_other, statement.rec_closing, statement.rec_difference), (30.0, 1030.0, 30.0))
        self.assertIn('account', statement.check_ids.mapped('check'))

        # without the payment link, October is still expected in the balance
        first.payment_move_id = False
        statement.action_compute()
        self.assertEqual((statement.rec_expected, statement.rec_difference), (1100.0, -70.0))

    def test_manual_line_kept_and_filed_locked(self):
        """A line changed by hand keeps its figures on the next computation and shows against the register; a
        filed statement cannot be changed or computed again."""
        self.pay(self.bill('2026-11-03', 10000.0, self.royalties), '2026-11-10')
        statement = self.statement()
        line = statement.line_ids
        line.tax_amount = 450.0
        self.assertTrue(line.is_manual)
        statement.action_compute()
        self.assertEqual((line.tax_amount, line.computed_tax, statement.tax_total), (450.0, 500.0, 450.0))
        self.assertIn('register', statement.check_ids.mapped('check'))
        line.action_reset_to_books()
        self.assertEqual((line.tax_amount, line.is_manual), (500.0, False))
        with self.assertRaises(UserError):
            statement.action_file()
        statement.write({'reference': 'WHT-2026-11', 'filing_date': '2026-12-10'})
        statement.action_file()
        with self.assertRaises(UserError):
            line.tax_amount = 1.0
        with self.assertRaises(UserError):
            statement.action_compute()

    def test_export(self):
        """The Excel export has the statement, the register and the reconciliation sheets."""
        self.pay(self.bill('2026-11-03', 10000.0, self.royalties), '2026-11-10')
        statement = self.statement()
        content = statement._om_xlsx()
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            workbook = archive.read('xl/workbook.xml').decode()
        for sheet in ('Statement', 'Register', 'Reconciliation'):
            self.assertIn('name="%s"' % sheet, workbook)
        action = statement.action_export_xlsx()
        self.assertEqual(action['type'], 'ir.actions.act_url')

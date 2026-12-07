import csv
import io

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ke_wht.wizard.wht_sheet import COLUMNS


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestKenyaWithholding(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ke')
    @AccountTestInvoicingCommon.setup_chart_template('ke')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.professional = cls.chart.ref('om_ke_wht_professional_5')
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Mlima Consulting Ltd', 'vat': 'P051234567X', 'is_company': True,
            'country_id': cls.env.ref('base.ke').id})

    def bill(self, day, amount, tax, partner=None, ref='SUP-1'):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.vendor).id, 'ref': ref,
            'invoice_date': fields.Date.to_date(day), 'date': fields.Date.to_date(day),
            'invoice_line_ids': [Command.create({'name': 'Audit fees', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        bill.action_post()
        return bill

    def pay(self, bill, day):
        return self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create(
                {'payment_date': fields.Date.to_date(day)})._create_payments()

    def test_taxes(self):
        """The Kenyan withholding taxes at the published rates, withheld on payment, credited to Withholding Tax
        Payable."""
        expected = {'om_ke_wht_professional_5': -5.0, 'om_ke_wht_contractual_3': -3.0, 'om_ke_wht_rent_10': -10.0,
                    'om_ke_wht_rent_residential_7_5': -7.5, 'om_ke_wht_non_resident_20': -20.0}
        payable = self.chart.ref('ke2203')
        for xmlid, amount in expected.items():
            tax = self.chart.ref(xmlid)
            self.assertEqual((tax.amount, tax.is_withholding_tax, tax.type_tax_use), (amount, True, 'purchase'))
            self.assertEqual(tax.invoice_repartition_line_ids.account_id, payable)
            self.assertTrue(tax.om_ke_wht_type)

    def test_withheld_on_payment_and_sheet(self):
        """Paying a bill of 100,000 with the professional fees tax withholds 5,000; the iTax sheet of the month has
        one row with the PIN, the nature of the transaction, the bill number, the gross amount, the rate and the
        tax; a withholdee without a PIN is flagged."""
        bill = self.bill('2026-11-05', 100000.0, self.professional)
        payment = self.pay(bill, '2026-11-12')
        self.assertEqual(sum(payment.withholding_line_ids.mapped('amount')), 5000.0)
        other = self.env['res.partner'].create({'name': 'Wanjiru Designs', 'is_company': True})
        self.pay(self.bill('2026-11-06', 20000.0, self.chart.ref('om_ke_wht_contractual_3'), other, 'D-9'),
                 '2026-11-20')
        self.pay(self.bill('2026-10-01', 5000.0, self.professional), '2026-10-28')
        self.pay(self.bill('2026-12-01', 5000.0, self.professional), '2026-12-02')
        sheet = self.env['om.l10n.ke.wht.sheet'].create({
            'company_id': self.company.id, 'date_from': '2026-11-01', 'date_to': '2026-11-30'})
        self.assertEqual((sheet.line_count, sheet.total), (2, 5600.0))
        self.assertEqual(sheet.missing_pin, 'Wanjiru Designs')
        rows = sheet._om_ke_rows()
        self.assertEqual(rows[0], ['P051234567X', 'Mlima Consulting Ltd', 'Management, professional or training '
                                   'fees', '12/11/2026', 'SUP-1', '100000.00', '5', '5000.00'])
        self.assertEqual(rows[1][2:], ['Contractual fees', '20/11/2026', 'D-9', '20000.00', '3', '600.00'])
        self.assertEqual(len(rows[0]), len(COLUMNS))
        sheet.action_export()
        content = sheet.with_context(bin_size=False).sheet_file
        content = getattr(content, 'content', content)
        lines = list(csv.reader(io.StringIO(bytes(content).decode('utf-8-sig'))))
        self.assertEqual(lines[0], COLUMNS)
        self.assertEqual(len(lines), 3)
        empty = self.env['om.l10n.ke.wht.sheet'].create({
            'company_id': self.company.id, 'date_from': '2026-09-01', 'date_to': '2026-09-30'})
        with self.assertRaises(UserError):
            empty.action_export()

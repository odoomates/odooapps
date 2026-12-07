import csv
import io
import zipfile
from datetime import date

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ke_vat.models import itax_file


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestKenyaVatReturn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ke')
    @AccountTestInvoicingCommon.setup_chart_template('ke')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.write({'vat': 'P051234567X'})
        chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.vat16, cls.input16, cls.wh2 = chart.ref('ST16'), chart.ref('PT16'), chart.ref('SWT2')
        cls.partner_a.write({'vat': 'P051111111A', 'country_id': cls.env.ref('base.ke').id})
        cls.partner_b.write({'vat': 'A001234567B', 'country_id': cls.env.ref('base.ke').id})

    def invoice(self, move_type, day, amount, taxes, partner=None, **values):
        move = self.init_invoice(move_type, partner=partner, invoice_date=day, amounts=[amount], taxes=taxes)
        move.write(values)
        move.action_post()
        return move

    def new_return(self, date_from):
        vat_return = self.env['om.l10n.ke.vat.return'].create({
            'company_id': self.company.id, 'date_from': fields.Date.to_date(date_from)})
        vat_return.action_compute()
        return vat_return

    def boxes(self, vat_return):
        return {line.report_line_id.code: (line.base, line.tax) for line in vat_return.line_ids
                if not line.display_type}

    def test_boxes_and_credit_brought_forward(self):
        """The boxes come from the Kenyan tax report; the credit carried forward by November (box 26 below zero)
        is brought forward in December (box 19) and reduces the VAT to pay; the return is due on the 20th."""
        self.invoice('out_invoice', '2026-11-05', 100000.0, self.vat16)
        self.invoice('in_invoice', '2026-11-10', 200000.0, self.input16, partner=self.partner_b, ref='SUP-77')
        november = self.new_return('2026-11-01')
        boxes = self.boxes(november)
        self.assertEqual(boxes['box_1'], (100000.0, 16000.0))
        self.assertEqual(boxes['box_7'], (200000.0, 32000.0))
        self.assertEqual((november.output_vat, november.deductible_vat, november.net_vat),
                         (16000.0, 32000.0, -16000.0))
        self.assertEqual(november.date_due, date(2026, 12, 20))
        self.invoice('out_invoice', '2026-12-03', 150000.0, self.vat16)
        december = self.new_return('2026-12-01')
        self.assertEqual(self.boxes(december)['box_19'][1], 16000.0)
        self.assertEqual(december.net_vat, 8000.0)
        self.assertNotIn('brought_forward', december.check_ids.mapped('code'))
        with self.assertRaises(ValidationError):
            self.env['om.l10n.ke.vat.return'].create({
                'company_id': self.company.id, 'date_from': '2026-10-01', 'period_type': 'quarterly'})

    def test_itax_sheets(self):
        """One row per document in the section of its box, with the columns of the template: a credit note gives
        negative amounts and names the invoice it corrects; a bill carries the number of the supplier."""
        invoice = self.invoice('out_invoice', '2026-11-05', 100000.0, self.vat16)
        refund = invoice._reverse_moves([{'invoice_date': fields.Date.to_date('2026-11-20')}])
        refund.invoice_line_ids.price_unit = 10000.0
        refund.action_post()
        self.invoice('in_invoice', '2026-11-10', 50000.0, self.input16, partner=self.partner_b, ref='SUP-77')
        vat_return = self.new_return('2026-11-01')
        self.assertEqual(vat_return.action_export_itax()['type'], 'ir.actions.act_url')
        self.assertTrue(vat_return.itax_filename.endswith('_202611.zip'))
        with zipfile.ZipFile(io.BytesIO(itax_file.build_zip(vat_return))) as archive:
            sheets = {name: list(csv.reader(io.StringIO(archive.read(name).decode())))
                      for name in archive.namelist()}
        self.assertEqual(set(sheets), {'B_General_Rated_Sales.csv', 'F_General_Rated_Purchases.csv'})
        sales = sheets['B_General_Rated_Sales.csv']
        self.assertEqual(sales, [
            ['P051111111A', self.partner_a.name, '', '05/11/2026', invoice.name, 'test line', '100000.00',
             '16000.00', '', ''],
            ['P051111111A', self.partner_a.name, '', '20/11/2026', refund.name, 'test line', '-10000.00',
             '-1600.00', invoice.name, '05/11/2026'],
        ])
        self.assertEqual(len(sales[0]), len(itax_file.COLUMNS['sale_vat']))
        self.assertEqual(sheets['F_General_Rated_Purchases.csv'], [
            ['Local', 'A001234567B', self.partner_b.name, '10/11/2026', 'SUP-77', 'test line', '', '50000.00',
             '8000.00', '', '']])

    def test_withholding_vat_credit(self):
        """The VAT withheld by a customer (2 %, due on payment) is the credit of box 20, listed with the
        certificate of the invoice; without the certificate the return warns."""
        invoice = self.invoice('out_invoice', '2026-11-05', 100000.0, self.vat16 | self.wh2)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({
                'payment_date': '2026-11-15'})._create_payments()
        vat_return = self.new_return('2026-11-01')
        self.assertEqual(vat_return.withholding_credit, 2000.0)
        self.assertIn('wh_certificate', vat_return.check_ids.mapped('code'))
        invoice.write({'l10n_ke_wh_certificate_number': 'KRAWHT0012345',
                       'l10n_ke_wh_certificate_date': '2026-11-16'})
        vat_return.action_run_checks()
        self.assertNotIn('wh_certificate', vat_return.check_ids.mapped('code'))
        self.assertEqual(itax_file.sheet_rows(vat_return)[itax_file.WITHHOLDING_SHEET], [
            ['P051111111A', self.partner_a.name, 'KRAWHT0012345', '16/11/2026', '2000.00']])

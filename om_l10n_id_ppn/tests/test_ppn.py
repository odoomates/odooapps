from lxml import etree

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_id_ppn.models.ppn_files import build_retur_xml


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestIndonesiaPpn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('id')
    @AccountTestInvoicingCommon.setup_chart_template('id')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = '0029482015507000'
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.ppn = ref('tax_ST4')
        cls.ppn_collector = ref('tax_pemungut_ppn')
        cls.ppn_export = ref('tax_ST7')
        cls.ppn_input = ref('tax_PT4')
        cls.ppn_import = ref('tax_PT7')
        cls.supplier = cls.env['res.partner'].create({'name': 'CV Maju Bersama', 'vat': '1091031210912281'})
        cls.collector = cls.env['res.partner'].create({'name': 'PT Persero BUMN', 'l10n_id_kode_transaksi': '03'})

    def invoice(self, move_type, date, amount, taxes, partner=None, **extra):
        return self._create_invoice(
            move_type=move_type, invoice_date=date, partner_id=partner or self.partner_a, post=True,
            invoice_line_ids=[self._prepare_invoice_line(price_unit=amount, tax_ids=taxes)], **extra)

    def new_return(self, date_from, **extra):
        tax_return = self.env['om.l10n.id.ppn.return'].create({
            'company_id': self.company.id, 'date_from': fields.Date.to_date(date_from), **extra})
        tax_return.action_compute()
        return tax_return

    def boxes(self, tax_return):
        return {line.box: (line.base, line.tax) for line in tax_return.line_ids if not line.display_type}

    def test_mapping_of_the_indonesian_taxes(self):
        """Each tax of the chart 'id' goes to its box; a tax of your own follows its tax group."""
        ref = self.chart.ref
        expected = {
            'tax_ST4': 'out_taxable', 'tax_ST7': 'out_export', 'tax_ST0': 'out_not_collected',
            'tax_ST2': 'out_exempt', 'tax_luxury_sales': 'out_stlg', 'tax_pemungut_ppn': 'out_taxable',
            'tax_wapu': 'out_by_collector', 'tax_sltg_wapu': 'out_stlg_by_collector', 'tax_PT4': 'in_domestic',
            'tax_PT7': 'in_import', 'tax_PT6': 'in_not_creditable', 'tax_PT0': 'in_exempt', 'tax_PT5': 'in_stlg',
        }
        for xmlid, box in expected.items():
            with self.subTest(tax=xmlid):
                self.assertEqual(ref(xmlid).om_id_ppn_box, box)
        own = self.env['account.tax'].create({
            'name': 'PPN 12% Jasa', 'amount': 11.0, 'type_tax_use': 'purchase', 'company_id': self.company.id,
            'country_id': self.env.ref('base.id').id, 'tax_group_id': ref('l10n_id_tax_group_non_luxury_goods').id})
        self.assertEqual(own.om_id_ppn_box, 'in_domestic')

    def test_return_figures(self):
        """Deliveries split by the transaction code, the VAT the collector keeps, input VAT credited or not, and
        the VAT payable in whole rupiah."""
        self.invoice('out_invoice', '2026-03-05', 1000000.0, self.ppn)
        self.invoice('out_invoice', '2026-03-06', 2000000.0, self.ppn_collector, partner=self.collector)
        self.invoice('out_invoice', '2026-03-07', 500000.0, self.ppn_export)
        self.invoice('in_invoice', '2026-03-10', 400000.0, self.ppn_input, partner=self.supplier,
                     om_id_faktur_number='04002600000000001')
        self.invoice('in_invoice', '2026-03-11', 100000.0, self.ppn_input, partner=self.supplier,
                     om_id_faktur_number='04002600000000002', om_id_ppn_creditable=False)
        self.invoice('in_invoice', '2026-03-12', 300000.0, self.ppn_import, partner=self.supplier,
                     om_id_import_doc_number='000123')
        # the tax of a sale of 10,000.5 rupiah: 1,100.06, filed as 1,100
        self.invoice('out_invoice', '2026-03-13', 10000.5, self.ppn)
        tax_return = self.new_return('2026-03-01')
        boxes = self.boxes(tax_return)
        self.assertEqual(boxes['A1'][0], 500000.0)
        self.assertEqual(boxes['A2'], (1010001.0, 111100.0))
        self.assertEqual(boxes['A3'], (2000000.0, 220000.0))
        self.assertEqual(boxes['A4'][1], 220000.0)
        self.assertEqual(boxes['B1'], (300000.0, 33000.0))
        self.assertEqual(boxes['B2'], (400000.0, 44000.0))
        self.assertEqual(boxes['B3'], (100000.0, 11000.0))
        self.assertEqual(tax_return.output_vat, 111100.0)
        self.assertEqual(tax_return.input_vat, 77000.0)
        self.assertEqual(tax_return.vat_payable, 34100.0)
        self.assertEqual(tax_return.date_due, fields.Date.to_date('2026-04-30'))
        self.assertEqual(tax_return.name, 'SPT Masa PPN Mar 2026')

    def test_overpayment_carried_forward(self):
        """The VAT overpaid in a month opens the return of the next month, unless it is asked back."""
        self.invoice('in_invoice', '2026-04-10', 1000000.0, self.ppn_input, partner=self.supplier,
                     om_id_faktur_number='04002600000000003')
        april = self.new_return('2026-04-01')
        self.assertEqual(april.vat_overpaid, 110000.0)
        self.invoice('out_invoice', '2026-05-05', 2000000.0, self.ppn)
        may = self.new_return('2026-05-01')
        self.assertEqual(self.boxes(may)['C3'][1], 110000.0)
        self.assertEqual(may.vat_payable, 110000.0)
        april.overpaid_treatment = 'refund'
        may.action_compute()
        self.assertEqual(self.boxes(may)['C3'][1], 0.0)
        self.assertEqual(may.vat_payable, 220000.0)

    def test_faktur_number(self):
        """A supplier e-Faktur number has 17 digits and starts with a transaction code; separators are removed."""
        bill = self.invoice('in_invoice', '2026-03-10', 100.0, self.ppn_input, partner=self.supplier,
                            om_id_faktur_number='04.002-6000.0000.0004')
        self.assertEqual(bill.om_id_faktur_number, '04002600000000004')
        with self.assertRaises(ValidationError):
            bill.om_id_faktur_number = '0400260000000000'
        with self.assertRaises(ValidationError):
            bill.om_id_faktur_number = '11002600000000004'

    def test_checks(self):
        """Bills credited without a supplier e-Faktur, the same e-Faktur on two bills, invoices without e-Faktur
        and collector taxes without code 02 or 03 are reported."""
        self.invoice('in_invoice', '2026-06-10', 100000.0, self.ppn_input, partner=self.supplier)
        self.invoice('in_invoice', '2026-06-11', 100000.0, self.ppn_input, partner=self.supplier,
                     om_id_faktur_number='04002600000000005')
        self.invoice('in_invoice', '2026-06-12', 100000.0, self.ppn_input, partner=self.supplier,
                     om_id_faktur_number='04002600000000005')
        self.invoice('out_invoice', '2026-06-13', 100000.0, self.ppn_collector, l10n_id_kode_transaksi='04')
        tax_return = self.new_return('2026-06-01')
        codes = [check.code for check in tax_return.check_ids]
        self.assertEqual(codes.count('faktur_number'), 1)
        self.assertEqual(codes.count('faktur_duplicate'), 2)
        self.assertIn('no_efaktur', codes)
        self.assertIn('collector_code', codes)
        tax_return.write({'reference': 'BPE-1', 'filing_date': fields.Date.to_date('2026-07-20')})
        with self.assertRaises(UserError):
            tax_return.action_file()

    def test_retur_faktur_masukan(self):
        """A vendor refund of a credited bill gives the Retur Faktur Masukan XML of the Coretax template."""
        bill = self.invoice('in_invoice', '2026-07-01', 1200000.0, self.ppn_input, partner=self.supplier,
                            om_id_faktur_number='04002600000000006')
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=bill.ids).create({
                'date': fields.Date.to_date('2026-07-15'), 'journal_id': bill.journal_id.id})
        refund = self.env['account.move'].browse(reversal.refund_moves()['res_id'])
        refund.invoice_date = fields.Date.to_date('2026-07-15')
        refund.action_post()
        self.assertEqual(refund.om_id_faktur_number, '04002600000000006')
        tax_return = self.new_return('2026-07-01')
        tax_return.action_export_retur()
        self.assertEqual(tax_return.retur_filename, 'Retur_Faktur_Masukan_0029482015507000_202607.xml')
        data, errors = tax_return._om_id_retur_data()
        self.assertFalse(errors)
        root = etree.fromstring(build_retur_xml(data))
        self.assertEqual(root.tag, 'InputTaxInvoiceReturn')
        self.assertEqual(root.findtext('TIN'), '0029482015507000')
        document = root.find('InputReturnDataList/InputReturnData/TransactionDocumentData')
        self.assertEqual(document.findtext('InvoiceNumber'), '04002600000000006')
        self.assertEqual(document.findtext('SellerTIN'), '1091031210912281')
        self.assertEqual(document.findtext('ReturnDate'), '15-07-2026')
        self.assertEqual(document.findtext('ReturnTaxBase'), '1200000')
        self.assertEqual(document.findtext('ReturnOtherTaxBase'), '1100000')
        self.assertEqual(document.findtext('ReturnVAT'), '132000')
        row = root.find('InputReturnDataList/InputReturnData/TransactionDetailsData/Rows')
        self.assertEqual(row.findtext('ReturnOtherTaxBaseCheck'), 'true')
        self.assertEqual(root.findtext('InputReturnDataList/InputReturnData/TransactionDetailsData/FooterRow/'
                                       'ReturnVATTotal'), '132000')

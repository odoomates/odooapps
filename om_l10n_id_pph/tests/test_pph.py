from freezegun import freeze_time
from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestIndonesiaPph(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('id')
    @AccountTestInvoicingCommon.setup_chart_template('id')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = '0029482015507000'
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.pph23 = cls.chart.ref('om_id_pph23_2_services')
        cls.pph42 = cls.chart.ref('om_id_pph42_10_rent')
        cls.vendor = cls.env['res.partner'].create({
            'name': 'CV Jasa Teknik', 'vat': '1091031210912281', 'country_id': cls.env.ref('base.id').id,
            'is_company': True})
        cls.foreign = cls.env['res.partner'].create({
            'name': 'Tokyo Consulting KK', 'country_id': cls.env.ref('base.jp').id,
            'street': '1-1 Marunouchi', 'city': 'Tokyo', 'is_company': True})

    def bill(self, date, amount, tax, partner=None):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.vendor).id, 'ref': 'INV-%s' % date,
            'invoice_date': fields.Date.to_date(date), 'date': fields.Date.to_date(date),
            'invoice_line_ids': [Command.create({'name': 'Jasa', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        bill.action_post()
        return bill

    def pay(self, bill, date):
        register = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({'payment_date': fields.Date.to_date(date)})
        lines = register.withholding_line_ids
        return lines, register._create_payments()

    def new_return(self, date_from):
        tax_return = self.env['om.l10n.id.pph.return'].create({
            'company_id': self.company.id, 'date_from': fields.Date.to_date(date_from)})
        tax_return.action_compute()
        return tax_return

    def boxes(self, tax_return):
        return {line.report_line_id.code: (line.base, line.tax) for line in tax_return.line_ids}

    def test_taxes_of_the_chart(self):
        """The PPh taxes are withholding taxes with their tax object code and the slip sequence."""
        self.assertEqual(self.pph23.om_id_kop_id.code, '24-104-01')
        self.assertEqual(self.pph23.amount, -2.0)
        self.assertTrue(self.pph23.is_withholding_tax)
        self.assertEqual(self.pph23.withholding_sequence_id.code, 'om.l10n.id.bupot')
        self.assertEqual(self.pph42.om_id_kop_id.article, 'pph42')
        self.assertEqual(self.company.withholding_tax_base_account_id, self.chart.ref('om_id_pph_base_control'))
        self.assertGreater(self.env['om.l10n.id.kop'].search_count([]), 200)

    @freeze_time('2026-03-31')
    def test_return_from_the_payments(self):
        """The payments of the month give one slip each; the return adds them up per article and is due by the
        20th, paid by the 15th."""
        _lines, payment = self.pay(self.bill('2026-03-02', 10000000.0, self.pph23), '2026-03-10')
        self.pay(self.bill('2026-03-03', 5000000.0, self.pph42), '2026-03-12')
        tax_line = payment.move_id.line_ids.filtered('tax_line_id')
        self.assertEqual(tax_line.balance, -200000.0)
        tax_return = self.new_return('2026-03-01')
        boxes = self.boxes(tax_return)
        self.assertEqual(boxes['IDPPH_PPH23'], (10000000.0, 200000.0))
        self.assertEqual(boxes['IDPPH_PPH42'], (5000000.0, 500000.0))
        self.assertEqual(tax_return.tax_payable, 700000.0)
        self.assertEqual(tax_return.date_due, fields.Date.to_date('2026-04-20'))
        self.assertEqual(tax_return.payment_due, fields.Date.to_date('2026-04-15'))
        slips = tax_return.bupot_ids | tax_return._om_id_slips()
        self.assertEqual(len(slips), 2)
        slip = slips.filtered(lambda s: s.article == 'pph23')
        self.assertEqual((slip.kind, slip.counterpart_tin, slip.counterpart_tku),
                         ('bppu', '1091031210912281', '1091031210912281000000'))
        self.assertEqual((slip.document_number, slip.withheld_amount), ('INV-2026-03-02', 200000.0))
        self.assertTrue(slip.name.startswith('BP/2026/'))
        # computing again does not build the slips twice
        tax_return.action_compute()
        self.assertEqual(len(tax_return._om_id_slips()), 2)

    def test_facilities(self):
        """An exemption (SKB) withholds nothing but keeps the slip; PP 23 withholds 0.5% under its own code."""
        self.env['om.l10n.id.pph.facility'].create({
            'partner_id': self.vendor.id, 'facility': 'TaxExAr23', 'number': 'KET-00001/SKB/2026',
            'date_from': fields.Date.to_date('2026-01-01'), 'date_to': fields.Date.to_date('2026-06-30')})
        lines, _payment = self.pay(self.bill('2026-04-02', 1000000.0, self.pph23), '2026-04-10')
        self.assertEqual(lines.amount, 0.0)
        # after the validity, the normal rate
        lines, _payment = self.pay(self.bill('2026-07-02', 1000000.0, self.pph23), '2026-07-10')
        self.assertEqual(lines.amount, 20000.0)
        self.env['om.l10n.id.pph.facility'].create({
            'partner_id': self.vendor.id, 'facility': 'PP23', 'number': 'PP23-2026-001',
            'date_from': fields.Date.to_date('2026-08-01')})
        lines, _payment = self.pay(self.bill('2026-08-02', 1000000.0, self.pph23), '2026-08-10')
        self.assertEqual(lines.amount, 5000.0)
        april = self.new_return('2026-04-01')
        slip = april._om_id_slips()
        self.assertEqual((slip.facility, slip.facility_number, slip.tax_amount, slip.tax_base),
                         ('TaxExAr23', 'KET-00001/SKB/2026', 0.0, 1000000.0))
        august = self.new_return('2026-08-01')
        slip = august._om_id_slips()
        self.assertEqual((slip.kop_id.code, slip.article, slip.rate, slip.tax_amount),
                         ('28-423-01', 'pph42', 0.5, 5000.0))
        self.assertEqual(self.boxes(august)['IDPPH_PPH42'], (1000000.0, 5000.0))

    def test_coretax_files(self):
        """The BPPU XML of the residents and the BPNR XML of the non-residents, in the layout of the Coretax
        converters."""
        self.pay(self.bill('2026-05-04', 3000000.0, self.pph23), '2026-05-11')
        self.pay(self.bill('2026-05-05', 2000000.0, self.chart.ref('om_id_pph26_20_services'), self.foreign),
                 '2026-05-12')
        tax_return = self.new_return('2026-05-01')
        # the foreign tax number of a non-resident is given on the slip
        tax_return._om_id_slips().filtered(lambda slip: slip.kind == 'bpnr').counterpart_tin = '7788-9900'
        tax_return.action_export_slips()
        self.assertEqual(tax_return.bppu_filename, 'BPPU_0029482015507000_202605.xml')
        self.assertEqual(tax_return.bpnr_filename, 'BPNR_0029482015507000_202605.xml')
        root = etree.fromstring(tax_return._om_id_slips_xml('bppu'))
        self.assertEqual(root.tag, 'BpuBulk')
        self.assertEqual(root.findtext('TIN'), '0029482015507000')
        bpu = root.find('ListOfBpu/Bpu')
        self.assertEqual([child.tag for child in bpu][:8], [
            'TaxPeriodMonth', 'TaxPeriodYear', 'CounterpartTin', 'IDPlaceOfBusinessActivityOfIncomeRecipient',
            'TaxCertificate', 'TaxObjectCode', 'TaxBase', 'Rate'])
        self.assertEqual((bpu.findtext('TaxPeriodMonth'), bpu.findtext('TaxObjectCode'), bpu.findtext('TaxBase'),
                          bpu.findtext('Rate'), bpu.findtext('WithholdingDate')),
                         ('5', '24-104-01', '3000000', '2', '2026-05-11'))
        self.assertEqual(bpu.findtext('IDPlaceOfBusinessActivity'), '0029482015507000000000')
        bpnr = etree.fromstring(tax_return._om_id_slips_xml('bpnr')).find('ListOfBpnr/Bpnr')
        self.assertEqual((bpnr.findtext('CounterpartCountry'), bpnr.findtext('TaxObjectCode'),
                          bpnr.findtext('GrossIncome'), bpnr.findtext('Rate')),
                         ('JPN', '27-104-01', '2000000', '20'))

    def test_checks_and_filing(self):
        """A slip Coretax would refuse is an error; filing keeps the slips with the return and locks them."""
        self.vendor.vat = False
        self.pay(self.bill('2026-06-02', 1000000.0, self.pph23), '2026-06-10')
        tax_return = self.new_return('2026-06-01')
        self.assertIn('slip', tax_return.check_ids.mapped('code'))
        tax_return.write({'reference': 'BPE-1', 'filing_date': fields.Date.to_date('2026-07-20')})
        with self.assertRaises(UserError):
            tax_return.action_file()
        slip = tax_return._om_id_slips()
        slip.counterpart_tin = '1091031210912281'
        slip.counterpart_tku = '1091031210912281000000'
        tax_return.action_file()
        self.assertEqual(tax_return.state, 'filed')
        self.assertEqual((slip.state, slip.return_id), ('reported', tax_return))
        with self.assertRaises(UserError):
            slip.tax_base = 1.0

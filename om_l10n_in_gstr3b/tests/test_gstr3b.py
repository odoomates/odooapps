import json

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_in_gstr1.tests.common import gst_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGstr3b(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    def setUpClass(cls):
        super().setUpClass()
        cls.books = gst_books(cls.env, cls.company_data['company'])
        cls.company = cls.books['company']
        cls.gstr3b = cls.env['om.l10n.in.gstr3b'].create({'company_id': cls.company.id, 'date_from': '2026-11-01'})
        cls.gstr3b.action_compute()

    def line(self, code):
        return self.gstr3b.line_ids.filtered(lambda line: line.code == code)

    def amounts(self, code, names=('taxable_value', 'igst', 'cgst', 'sgst', 'cess')):
        line = self.line(code)
        return tuple(round(sum(line.mapped(name)), 2) for name in names)

    def test_outward_supplies(self):
        # B2B, B2CL, B2CS, deemed export, composition dealer, credit and debit notes netted
        self.assertEqual(self.amounts('3.1a'), (195500.0, 30850.0, 1715.0, 1715.0, 0.0))
        # exports and SEZ, with and without payment of tax
        self.assertEqual(self.amounts('3.1b'), (117000.0, 11700.0, 0.0, 0.0, 0.0))
        # nil rated, exempt and the supply under reverse charge (value only)
        self.assertEqual(self.amounts('3.1c'), (14500.0, 0.0, 0.0, 0.0, 0.0))
        self.assertEqual(self.amounts('3.1e'), (1500.0, 0.0, 0.0, 0.0, 0.0))

    def test_reverse_charge_inward(self):
        # unregistered transporter (CGST/SGST) and import of services (IGST)
        self.assertEqual(self.amounts('3.1d'), (15000.0, 1800.0, 450.0, 450.0, 0.0))

    def test_interstate_supplies(self):
        rows = {(line.category_32, line.pos_state_id.l10n_in_tin): (line.taxable_value, line.igst)
                for line in self.gstr3b.line_ids.filtered(lambda line: line.table == '3.2')}
        self.assertEqual(rows, {('unreg', '29'): (145000.0, 26100.0), ('comp', '33'): (7000.0, 1260.0)})

    def test_itc(self):
        heads = ('igst', 'cgst', 'sgst', 'cess')
        self.assertEqual(self.amounts('4A1', heads), (5400.0, 0.0, 0.0, 0.0))
        self.assertEqual(self.amounts('4A2', heads), (1800.0, 0.0, 0.0, 0.0))
        self.assertEqual(self.amounts('4A3', heads), (0.0, 450.0, 450.0, 0.0))
        # regular bills less the vendor credit note
        self.assertEqual(self.amounts('4A5', heads), (3600.0, 810.0, 810.0, 0.0))
        self.assertEqual(self.gstr3b._om_itc_net(), {'igst': 10800.0, 'cgst': 1260.0, 'sgst': 1260.0, 'cess': 0.0})

    def test_itc_reversal_tag(self):
        """A tax tagged NON ITC (blocked credit, section 17(5)) is available in 4(A) and reversed in 4(B)(1)."""
        tax = self.env['account.chart.template'].with_company(self.company).ref('igst_purchase_18').copy(
            {'name': 'IGST 18% blocked'})
        non_itc = self.env.ref('l10n_in.tax_tag_non_itc')
        for line in tax.invoice_repartition_line_ids.filtered(lambda l: l.repartition_type == 'tax'):
            line.tag_ids |= non_itc
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.books['vendor_mh'].id, 'invoice_date': '2026-11-15',
            'invoice_line_ids': [Command.create({'name': 'Car', 'quantity': 1, 'price_unit': 1000,
                                                 'tax_ids': [Command.set(tax.ids)]})]})
        bill.action_post()
        self.gstr3b.action_compute()
        self.assertEqual(self.amounts('4A5', ('igst',)), (3780.0,))
        self.assertEqual(self.amounts('4B1', ('igst',)), (180.0,))
        self.assertEqual(self.gstr3b._om_itc_net()['igst'], 10800.0)

    def test_exempt_inward(self):
        self.assertEqual(self.amounts('5gst', ('inter', 'intra')), (2000.0, 3000.0))
        self.assertEqual(self.amounts('5ngst', ('inter', 'intra')), (0.0, 1000.0))

    def test_payment(self):
        payment = self.gstr3b._om_payment()
        self.assertEqual(payment['igst']['payable'], 42550.0)
        self.assertEqual(payment['igst']['itc_igst'], 10800.0)
        self.assertEqual(payment['igst']['cash'], 31750.0)
        self.assertEqual((payment['cgst']['itc_cgst'], payment['cgst']['cash'], payment['cgst']['rcm_cash']),
                         (1260.0, 455.0, 450.0))

    def test_payment_igst_credit_first(self):
        """IGST credit is used on IGST, then on CGST and SGST; CGST credit then goes to IGST."""
        self.line('3.1a').write({'igst': 100.0, 'cgst': 300.0, 'sgst': 300.0})
        self.line('3.1b').write({'igst': 0.0})
        self.line('4A1').write({'igst': 0.0})
        self.line('4A2').write({'igst': 0.0})
        self.line('4A3').write({'cgst': 0.0, 'sgst': 0.0})
        self.line('4A5').write({'igst': 500.0, 'cgst': 50.0, 'sgst': 0.0})
        payment = self.gstr3b._om_payment()
        self.assertEqual((payment['igst']['itc_igst'], payment['cgst']['itc_igst'], payment['sgst']['itc_igst']),
                         (100.0, 300.0, 100.0))
        self.assertEqual((payment['cgst']['itc_cgst'], payment['sgst']['cash']), (0.0, 200.0))

    def test_comparison_with_gstr1(self):
        self.assertEqual(self.gstr3b.difference_count, 0, self.gstr3b.compare_html)
        gstr1 = self.env['om.l10n.in.gstr1'].create({'company_id': self.company.id, 'date_from': '2026-11-01'})
        gstr1.action_compute()
        self.gstr3b.invalidate_recordset(['gstr1_id'])
        self.assertEqual(self.gstr3b.gstr1_id, gstr1)
        self.env['om.l10n.in.gstr1.line'].create({
            'return_id': gstr1.id, 'section': 'at', 'pos_state_id': self.env.ref('base.state_in_ka').id,
            'rate': 18.0, 'taxable_value': 10000.0, 'igst': 1800.0, 'supply_type': 'inter'})
        buckets = self.gstr3b._om_gstr1_buckets()
        self.assertEqual(buckets['3.1a']['taxable_value'], 205500.0)
        self.gstr3b.invalidate_recordset(['compare_html', 'difference_count'])
        self.assertEqual(self.gstr3b.difference_count, 2)

    def test_manual_figures_kept(self):
        line = self.line('4A4')
        line.write({'igst': 250.0, 'note': 'ISD invoice of the head office'})
        self.assertTrue(line.is_manual)
        self.gstr3b.action_compute()
        self.assertEqual((line.igst, line.computed_igst, line.difference), (250.0, 0.0, 250.0))
        line.action_reset_to_books()
        self.assertEqual((line.igst, line.is_manual), (0.0, False))
        with self.assertRaises(UserError):
            self.line('3.1a').unlink()

    def test_json_and_filing(self):
        self.gstr3b.action_generate_files()
        data = json.loads(self.gstr3b.json_file.content)
        self.assertEqual((data['gstin'], data['ret_period']), (self.company.vat, '112026'))
        self.assertEqual(data['sup_details']['osup_det'],
                         {'txval': 195500.0, 'iamt': 30850.0, 'camt': 1715.0, 'samt': 1715.0, 'csamt': 0.0})
        self.assertEqual(data['sup_details']['osup_zero'], {'txval': 117000.0, 'iamt': 11700.0, 'csamt': 0.0})
        self.assertEqual(data['sup_details']['isup_rev']['iamt'], 1800.0)
        self.assertEqual(data['inter_sup']['unreg_details'], [{'pos': '29', 'txval': 145000.0, 'iamt': 26100.0}])
        avl = {row['ty']: row for row in data['itc_elg']['itc_avl']}
        self.assertEqual((avl['IMPG']['iamt'], avl['IMPS']['iamt'], avl['ISRC']['camt'], avl['OTH']['camt']),
                         (5400.0, 1800.0, 450.0, 810.0))
        self.assertEqual(data['itc_elg']['itc_net']['iamt'], 10800.0)
        self.assertEqual(data['inward_sup']['isup_details'][0], {'ty': 'GST', 'inter': 2000.0, 'intra': 3000.0})
        self.assertEqual(self.gstr3b.xlsx_file.content[:2], b'PK')
        self.gstr3b.write({'arn': 'AA3211261234567', 'filing_date': '2026-12-20'})
        self.gstr3b.action_file()
        with self.assertRaises(UserError):
            self.line('4A4').igst = 5.0
        with self.assertRaises(UserError):
            self.gstr3b.action_compute()

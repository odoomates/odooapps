from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestPakistanSalesTax(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    @AccountTestInvoicingCommon.setup_chart_template('pk')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.write({'vat': '1234567-8', 'om_pk_strn': '3277876175852'})
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.gst = ref('pk_sales_tax_gst_18')
        cls.further = ref('pk_sales_tax_gst_ft_4')
        cls.input_gst = ref('pk_purchase_tax_gst_18')
        cls.swht = ref('pk_sales_tax_swht_1_10th')
        cls.wh_1_5 = ref('om_pk_st_wh_1_5')
        cls.misc = cls.company_data['default_journal_misc']

    def invoice(self, move_type, date, amount, taxes):
        return self.init_invoice(move_type, invoice_date=date, amounts=[amount], taxes=taxes, post=True)

    def tax_entry(self, date, tax, amount, account):
        """An entry with a journal item of ``tax`` of ``amount`` (debit positive) against ``account``."""
        repartition = tax.invoice_repartition_line_ids.filtered(lambda line: line.repartition_type == 'tax')
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.misc.id, 'date': fields.Date.to_date(date),
            'line_ids': [
                Command.create({'name': tax.name, 'account_id': repartition.account_id.id,
                                'tax_repartition_line_id': repartition.id, 'balance': amount}),
                Command.create({'name': tax.name, 'account_id': account.id, 'balance': -amount,
                                'partner_id': self.partner_a.id}),
            ],
        })
        move.action_post()
        return move

    def new_return(self, date_from):
        tax_return = self.env['om.l10n.pk.sales.tax.return'].create({
            'company_id': self.company.id, 'date_from': fields.Date.to_date(date_from)})
        tax_return.action_compute()
        return tax_return

    def boxes(self, tax_return):
        return {line.box: (line.base, line.tax) for line in tax_return.line_ids if not line.display_type}

    # ------------------------------------------------------------------
    # Mapping of the taxes
    # ------------------------------------------------------------------

    def test_mapping_of_the_pakistani_taxes(self):
        """Each tax of the chart 'pk' goes to its box, the income tax withheld goes to none, and the Eleventh
        Schedule taxes are added as purchase withholding taxes of the withholding agent."""
        expected = {
            'pk_sales_tax_gst_18': 'out_standard', 'pk_sales_tax_gst_5_rr': 'out_reduced',
            'pk_sales_tax_gst_25': 'out_other', 'pk_sales_tax_gst_18_3rd': 'out_retail',
            'pk_sales_tax_0': 'out_zero', 'pk_sales_tax_0_ext': 'out_exempt',
            'pk_sales_tax_gst_ft_4': 'out_further', 'pk_sales_tax_swht_1_10th': 'swht_customer',
            'pk_sales_tax_itwht_5': False, 'pk_purchase_tax_gst_18': 'in_standard',
            'pk_purchase_tax_gst_18_3rd': 'in_retail', 'pk_purchase_tax_0_ext': 'in_exempt',
        }
        for template, box in expected.items():
            with self.subTest(template=template):
                self.assertEqual(self.chart.ref(template).om_pk_st_box, box)
        rates = {xmlid: self.chart.ref(xmlid) for xmlid in (
            'om_pk_st_wh_1_5', 'om_pk_st_wh_1_10', 'om_pk_st_wh_5_gross', 'om_pk_st_wh_whole')}
        self.assertEqual([tax.amount for tax in rates.values()], [-20.0, -10.0, -5.0, -100.0])
        for tax in rates.values():
            self.assertEqual((tax.type_tax_use, tax.is_withholding_tax, tax.om_pk_st_box),
                             ('purchase', True, 'wh_agent'))
            self.assertEqual(tax.invoice_repartition_line_ids.account_id, self.chart.ref('l10n_pk_2111100'))

    def test_mapping_of_new_taxes(self):
        Tax = self.env['account.tax'].with_company(self.company)
        group = self.gst.tax_group_id
        values = {'tax_group_id': group.id, 'country_id': self.env.ref('base.pk').id}
        reduced = Tax.create({**values, 'name': 'GST 10%', 'amount': 10.0, 'type_tax_use': 'sale'})
        further = Tax.create({**values, 'name': 'FT 3%', 'amount': 3.0, 'type_tax_use': 'sale',
                              'l10n_pk_is_further_tax': True})
        zero = Tax.create({**values, 'name': 'Input 0%', 'amount': 0.0, 'type_tax_use': 'purchase'})
        self.assertEqual((reduced.om_pk_st_box, further.om_pk_st_box, zero.om_pk_st_box),
                         ('out_reduced', 'out_further', 'in_exempt'))
        reduced.om_pk_st_box = 'out_extra'
        self.assertEqual(reduced.om_pk_st_box, 'out_extra')

    # ------------------------------------------------------------------
    # The return
    # ------------------------------------------------------------------

    def test_return_of_the_month(self):
        """Output tax with further tax, input tax above 90% of the output tax kept out, the tax withheld by a buyer
        deducted and the tax withheld as withholding agent added to the tax payable."""
        self.invoice('out_invoice', '2026-01-10', 100000.0, [self.gst])
        self.invoice('out_invoice', '2026-01-12', 10000.0, [self.gst, self.further])
        self.invoice('in_invoice', '2026-01-15', 120000.0, [self.input_gst])
        self.tax_entry('2026-01-20', self.swht, 1800.0, self.company_data['default_account_receivable'])
        self.tax_entry('2026-01-25', self.wh_1_5, -2000.0, self.company_data['default_account_payable'])
        # outside the month
        self.invoice('out_invoice', '2026-02-01', 50000.0, [self.gst])
        tax_return = self.new_return('2026-01-01')
        boxes = self.boxes(tax_return)
        expected = {
            '1': (110000.0, 19800.0), '7': (10000.0, 400.0), '9': (110000.0, 20200.0), '10': (120000.0, 21600.0),
            '14': (0.0, 21600.0), '15': (0.0, 3420.0), '16': (0.0, 18180.0), '17': (0.0, 1800.0),
            '18': (0.0, 2000.0), '19': (0.0, 0.0), '20': (0.0, 220.0), '21': (0.0, 0.0), '22': (0.0, 220.0),
            '23': (0.0, 2220.0),
        }
        for box, (base, tax) in expected.items():
            with self.subTest(box=box):
                self.assertAlmostEqual(boxes[box][0], base)
                self.assertAlmostEqual(boxes[box][1], tax)
        self.assertEqual((tax_return.tax_payable, tax_return.above_limit, tax_return.carried_forward),
                         (2220.0, 3420.0, 0.0))
        self.assertEqual(tax_return._om_result_line().box, '23')
        self.assertEqual(tax_return.payment_due, fields.Date.to_date('2026-02-15'))
        self.assertEqual(tax_return.date_due, fields.Date.to_date('2026-02-18'))
        self.assertIn('input_limit', tax_return.check_ids.mapped('code'))
        # the journal items of a box
        line = tax_return.line_ids.filtered(lambda line: line.box == '7')
        self.assertTrue(line.can_drill)
        items = self.env['account.move.line'].search(line.action_open_items()['domain'])
        self.assertEqual(sorted(items.mapped('balance')), [-10000.0, -400.0])

    def test_balance_carried_forward(self):
        """The input tax on capital goods is outside the 90% limit; the balance left over is carried to the next
        month and brought forward by its return."""
        capital = self.input_gst.copy({'name': 'GST 18% Capital Goods', 'om_pk_st_box': 'in_capital'})
        self.invoice('out_invoice', '2026-02-10', 10000.0, [self.gst])
        self.invoice('in_invoice', '2026-02-11', 50000.0, [capital])
        february = self.new_return('2026-02-01')
        self.assertEqual(self.boxes(february)['13'], (50000.0, 9000.0))
        self.assertEqual((february.carried_forward, february.tax_payable), (7200.0, 0.0))
        self.invoice('out_invoice', '2026-03-05', 50000.0, [self.gst])
        march = self.new_return('2026-03-01')
        self.assertEqual(self.boxes(march)['19'], (0.0, 7200.0))
        self.assertEqual((march.carried_forward, march.tax_payable), (0.0, 1800.0))
        self.assertNotIn('brought_forward', march.check_ids.mapped('code'))
        # the balance brought forward typed by hand differs from the previous return: a check says so
        march.line_ids.filtered(lambda line: line.box == '19').tax = 5000.0
        self.assertEqual(march.tax_payable, 4000.0)
        march.action_run_checks()
        self.assertIn('brought_forward', march.check_ids.mapped('code'))

    def test_monthly_only(self):
        with self.assertRaises(ValidationError):
            self.env['om.l10n.pk.sales.tax.return'].create({
                'company_id': self.company.id, 'date_from': fields.Date.to_date('2026-01-01'),
                'period_type': 'quarterly'})

    def test_checks(self):
        """A sales tax in no box of the return, and a company without its STRN."""
        unmapped = self.gst.copy({'name': 'GST 18% Unmapped'})
        unmapped.om_pk_st_box = False
        invoice = self.invoice('out_invoice', '2026-04-10', 1000.0, [unmapped])
        self.company.om_pk_strn = False
        tax_return = self.new_return('2026-04-01')
        checks = {check.code: check for check in tax_return.check_ids}
        self.assertEqual(checks['no_box'].move_id, invoice)
        self.assertIn('strn', checks)
        self.assertNotIn('refund_origin', checks)

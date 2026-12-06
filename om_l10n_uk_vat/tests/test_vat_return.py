from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUkVatReturn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({'vat': 'GB123456782', 'om_tax_return_period': 'quarterly',
                           'om_tax_return_first_month': '1'})
        cls.tax_s20 = cls.chart_ref('ST11')
        cls.tax_s5 = cls.chart_ref('ST5')
        cls.tax_p20 = cls.chart_ref('PT_20_G')
        cls.income = cls.chart_ref('400000')
        cls.expense = cls.chart_ref('500000')
        cls.plant = cls.chart_ref('007000')
        # Q1 2026: two sales, an ordinary purchase, a capital purchase over 2,000 GBP and one under it
        cls.move('out_invoice', '2026-02-10', [(1000.0, cls.income, cls.tax_s20), (500.0, cls.income, cls.tax_s5)])
        cls.move('in_invoice', '2026-02-12', [(400.0, cls.expense, cls.tax_p20)])
        cls.move('in_invoice', '2026-03-05', [(3000.0, cls.plant, cls.tax_p20)])
        cls.move('in_invoice', '2026-03-06', [(1000.0, cls.plant, cls.tax_p20)])
        cls.vat_return = cls.env['om.l10n.uk.vat.return'].create({
            'company_id': cls.company.id, 'period_type': 'quarterly', 'date_from': '2026-01-01'})

    @classmethod
    def chart_ref(cls, xmlid):
        return cls.env['account.chart.template'].with_company(cls.company).ref(xmlid)

    @classmethod
    def move(cls, move_type, day, lines):
        move = cls.env['account.move'].create({
            'move_type': move_type,
            'partner_id': cls.partner_a.id,
            'invoice_date': day,
            'date': day,
            'company_id': cls.company.id,
            'invoice_line_ids': [Command.create({
                'name': 'line', 'quantity': 1, 'price_unit': amount, 'account_id': account.id,
                'tax_ids': [Command.set(tax.ids)],
            }) for amount, account, tax in lines],
        })
        move.action_post()
        return move

    def line(self, box, record=None):
        return (record or self.vat_return).line_ids.filtered(lambda line: line.box == box)

    def test_period_and_due_date(self):
        self.assertEqual(self.vat_return.date_to, fields.Date.to_date('2026-03-31'))
        # one calendar month and seven days after the end of the period
        self.assertEqual(self.vat_return.date_due, fields.Date.to_date('2026-05-07'))
        yearly = self.env['om.l10n.uk.vat.return'].create({
            'company_id': self.company.id, 'period_type': 'yearly', 'date_from': '2027-01-01'})
        # annual accounting scheme: two months after the end of the year
        self.assertEqual(yearly.date_due, fields.Date.to_date('2028-02-29'))

    def test_boxes(self):
        self.vat_return.action_compute()
        self.assertEqual(self.vat_return._uk_boxes(), {
            '1': 225.0, '2': 0.0, '3': 225.0, '4': 880.0, '5': -655.0,
            '6': 1500.0, '7': 4400.0, '8': 0.0, '9': 0.0,
        })
        self.assertTrue(self.vat_return.repayment)
        self.assertEqual(self.vat_return.net_vat, -655.0)
        # the headings of the UK tax report are sections, not boxes
        sections = self.vat_return.line_ids.filtered(lambda line: line.display_type == 'line_section')
        self.assertEqual(len(sections), 3)
        # box 6 adds its own grids: a box of the books, with its journal items
        self.assertTrue(self.line('6').is_input)
        self.assertEqual(len(self.vat_return._om_box_items(self.line('6').report_line_id)), 2)

    def test_whole_pounds(self):
        self.move('out_invoice', '2026-03-20', [(100.75, self.income, self.tax_s20)])
        self.vat_return.action_compute()
        boxes = self.vat_return._uk_boxes()
        # box 1 keeps the pence, box 6 drops them
        self.assertEqual(boxes['1'], 245.15)
        self.assertEqual(boxes['6'], 1600.0)
        self.assertEqual(boxes['3'], 245.15)
        self.assertEqual(boxes['5'], -634.85)

    def test_flat_rate_scheme(self):
        self.company.write({'om_uk_vat_flat_rate': True, 'om_uk_vat_flat_rate_percent': 10.0})
        self.vat_return.action_compute()
        boxes = self.vat_return._uk_boxes()
        # turnover 1,500 + VAT 225 = 1,725; box 1 = 10 %; box 4 = the VAT of the machine (3,600 >= 2,000) only
        self.assertEqual(boxes['1'], 172.5)
        self.assertEqual(boxes['6'], 1725.0)
        self.assertEqual(boxes['4'], 600.0)
        self.assertEqual(boxes['5'], -427.5)
        self.assertTrue(self.vat_return.flat_rate)
        self.assertEqual(self.vat_return.flat_rate_turnover, 1725.0)
        # the books did not change: the return can be filed
        self.assertEqual(self.vat_return._om_differences(), [])

    def test_bridging_file(self):
        self.vat_return.period_key = '26A1'
        self.vat_return.action_compute()
        rows = self.vat_return._uk_csv().decode().splitlines()
        self.assertIn('VRN,123456782', rows)
        self.assertIn('Period key,26A1', rows)
        # box 5 goes positive, the repayment is told apart; boxes 6 to 9 without pence
        self.assertIn('5,VAT to pay/reclaim,655.00', rows)
        self.assertIn('6,Total value of sales and all other outputs excluding any VAT,1500', rows)
        self.assertEqual(rows[-1], 'Box 5 is,a repayment due to the company')

    def test_checks(self):
        self.vat_return.action_compute()
        codes = set(self.vat_return.check_ids.mapped('code'))
        self.assertIn('period_key', codes)
        self.assertNotIn('whole_pounds', codes)
        # pence typed in box 7 and a correction above 10,000 GBP
        self.line('7').base = 4400.5
        self.env['om.l10n.uk.vat.adjustment'].create({
            'return_id': self.vat_return.id, 'line_id': self.line('1').id, 'reason': 'correction',
            'base': 12000.0})
        self.vat_return.action_run_checks()
        codes = set(self.vat_return.check_ids.mapped('code'))
        self.assertIn('whole_pounds', codes)
        self.assertIn('correction_limit', codes)
        self.assertEqual(self.line('1').base, 12225.0)
        self.assertNotIn('vrn_format', codes)
        self.vat_return.company_id.vat = 'FR23334175221'
        self.vat_return.action_run_checks()
        self.assertIn('vrn_format', self.vat_return.check_ids.mapped('code'))

    def test_ni_boxes_outside_northern_ireland(self):
        self.vat_return.action_compute()
        self.line('8').base = 100.0
        self.vat_return.action_run_checks()
        self.assertIn('ni_boxes', self.vat_return.check_ids.mapped('code'))

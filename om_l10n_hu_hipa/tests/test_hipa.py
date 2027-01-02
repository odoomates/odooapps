from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_hu_hipa.models import hipa_rules


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuHipa(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']

    def account(self, code):
        return self.env['account.account'].search([
            ('code', '=', code.ljust(6, '0')), ('company_ids', 'in', self.company.id)])

    def entry(self, *lines, day=date(2026, 6, 30)):
        total = sum(balance for _code, balance in lines)
        move = self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id, 'date': day,
            'line_ids': [Command.create({'account_id': self.account(code).id, 'balance': balance})
                         for code, balance in (*lines, ('384', -total))]})
        move.action_post()

    def paper(self, *municipalities, **values):
        record = self.env['om.l10n.hu.hipa'].create({
            'company_id': self.company.id, 'year': 2026, **values,
            'line_ids': [Command.create(vals) for vals in municipalities]})
        record.action_compute()
        return record

    def test_base_shared_between_municipalities(self):
        self.entry(('911', -100000000.0), ('931', -20000000.0), ('814', 30000000.0), ('815', 5000000.0),
                   ('511', 10000000.0), ('522', 7000000.0), ('541', 9000000.0), ('969', -400000.0))
        self.entry(('911', -999.0), day=date(2025, 12, 31))
        record = self.paper(
            {'name': 'Budapest', 'is_seat': True, 'share': 70.0, 'rate': 2.0, 'advance_paid': 900000.0,
             'advance_march': 450000.0},
            {'name': 'Debrecen', 'share': 30.0, 'rate': 1.8, 'advance_paid': 500000.0}, toll=2000000.0)
        # 120,000,000 - 35,000,000 - 10,000,000
        self.assertEqual((record.net_sales, record.cost_of_sales, record.tax_base), (120000000, 35000000, 75000000))
        budapest, debrecen = record.line_ids
        # 7.5% of the tolls: 150,000, shared 105,000 and 45,000
        self.assertEqual((budapest.base, budapest.toll_deduction, budapest.tax, budapest.balance),
                         (52500000, 105000, 945000, 45000))
        self.assertEqual((debrecen.base, debrecen.tax, debrecen.balance), (22500000, 360000, -140000))
        self.assertEqual((record.tax_total, record.balance_total), (1305000, -95000))
        self.assertEqual((budapest.advance_september, budapest.advance_next_march), (495000, 472500))
        self.assertEqual(record.date_due, date(2027, 5, 31))
        record.action_file()
        with self.assertRaises(UserError):
            budapest.rate = 1.0

    def test_bands_above_500_million(self):
        # 1,000,000,000 of sales, 900,000,000 of cost: half of it in the first band in full, in the second 85% of
        # 500,000,000 at most
        self.assertEqual(hipa_rules.deductible_cost_of_sales(1e9, 9e8), 4.5e8 + 4.25e8)
        self.assertEqual(hipa_rules.deductible_cost_of_sales(1e9, 8e8), 8e8)
        self.assertEqual(hipa_rules.deductible_cost_of_sales(4e8, 5e8), 5e8)
        # 100 billion, all of it cost: 0.5 + 19.5 x 85% + 60 x 75% + 20 x 70%
        self.assertEqual(hipa_rules.deductible_cost_of_sales(1e11, 1e11), 5e8 + 1.6575e10 + 4.5e10 + 1.4e10)

    def test_account_choice_and_manual_amount(self):
        self.entry(('911', -10000000.0), ('522', 4000000.0))
        self.account('522').om_hu_hipa_item = 'subcontractors'
        record = self.paper({'name': 'Szeged', 'rate': 2.0})
        self.assertEqual(record.tax_base, 6000000)
        record.item_ids.filtered(lambda line: line.item == 'subcontractors').amount = 1000000.0
        self.assertEqual((record.tax_base, record.tax_total), (9000000, 180000))
        record.action_compute()
        self.assertEqual(record.tax_base, 9000000)

    def test_simplified_basis(self):
        self.entry(('911', -13000000.0))
        record = self.paper({'name': 'Budapest', 'share': 100.0, 'rate': 2.0}, {'name': 'Eger', 'share': 0.0,
                                                                                'rate': 1.0},
                            method='simplified')
        self.assertEqual(record.line_ids.mapped('tax'), [120000, 60000])
        self.entry(('911', -13000000.0))
        record.action_compute()
        with self.assertRaises(UserError):
            record.action_file()

    def test_limits(self):
        with self.assertRaises(ValidationError):
            self.paper({'name': 'Budapest', 'rate': 2.1})
        self.entry(('911', -13000000.0))
        record = self.paper({'name': 'Budapest', 'share': 60.0})
        with self.assertRaises(UserError):
            record.action_file()

    def test_excel_and_pdf(self):
        record = self.paper({'name': 'Budapest'})
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)
        html = self.env['ir.actions.report']._render_qweb_html('om_l10n_hu_hipa.report_hipa', record.ids)[0].decode()
        self.assertIn('Budapest', html)

from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ae_reports.models.ifrs_ae import UaeLayout
from odoo.addons.om_l10n_ae_reports.tests.common import uae_books

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
CF = 'om.ifrs.cash.flow'
EQ = 'om.ifrs.equity'
MAP = 'om.ifrs.account.map'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUaeStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ae')
    @AccountTestInvoicingCommon.setup_chart_template('ae')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.books = uae_books(cls.env, cls.company)

    def report(self, model, options=FY, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def items(self, action):
        return self.env['account.move.line'].search(action['domain'])

    def assertLines(self, report, expected, column='n'):
        for key, amount in expected.items():
            with self.subTest(line=key, column=column):
                self.assertAlmostEqual(self.line(report, key)['values'][column], amount)

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_uae_layout(self):
        """The UAE companies get the layout of the UAE chart, its tables are sound, and the amounts with decimals
        are "with fils"."""
        self.assertIs(self.env[FP]._ifrs_layout_of(self.company), UaeLayout)
        self.assertEqual(UaeLayout.problems(), [])
        choice = self.env[FP]._ifrs_unit_choice()
        self.assertEqual(dict(choice['choices'])['decimals'], 'With fils')

    def test_mapping_of_the_uae_chart(self):
        mapping = self.env[FP]._ifrs_mapping_of(self.company)
        chart = self.env['account.chart.template'].with_company(self.company)
        cases = [
            ('100200', 'intangibles'), ('110800', 'ppe'), ('111400', 'rou_assets'), ('120100', 'inventories'),
            ('130200', 'prepayments'), ('140100', 'c_financial'), ('150100', 'trade_receivables'),
            ('151100', 'other_receivables'), ('160101', 'cash'), ('200100', 'nc_borrowings'),
            ('220102', 'eosb'), ('220200', 'other_payables'), ('230100', 'trade_payables'),
            ('240100', 'contract_liabilities'), ('601000', 'share_capital'), ('603000', 'statutory_reserve'),
            ('604000', 'retained_earnings'), ('605000', 'dividends'), ('400100', 'cost_of_sales'),
            ('410100', 'employee'), ('424100', 'depreciation'), ('430300', 'finance_costs'),
            ('440300', 'impairment'), ('440900', 'income_tax'), ('500100', 'revenue'), ('510200', 'other_income'),
            ('520200', 'finance_income'),
        ]
        for code, category in cases:
            with self.subTest(code=code):
                self.assertEqual(mapping.rule(chart.ref('uae_account_%s' % code)), (category, 'chart'))
        self.assertEqual(mapping.rule(self.company.account_journal_suspense_account_id)[0],
                         ('other_receivables', 'other_payables'))
        self.assertEqual(mapping.rule(chart.ref('account_journal_payment_debit_account_id'))[0], 'cash')
        # every account of a new UAE company is placed by the chart
        self.assertEqual(self.env[MAP]._om_ifrs_unmapped_accounts(self.company),
                         self.books['accumulated'])

    def test_mapping_by_hand_by_parent_prefix_and_type(self):
        Account = self.env['account.account'].with_company(self.company)
        chart = self.env['account.chart.template'].with_company(self.company)
        child = Account.create({'code': '424990', 'name': 'Depreciation - Racks', 'account_type': 'expense',
                                'parent_id': chart.ref('uae_account_430000').id, 'tag_ids': [Command.clear()]})
        prefixed = Account.create({'code': '880010', 'name': 'Fixed deposit', 'account_type': 'asset_current',
                                   'tag_ids': [Command.clear()]})
        plain = Account.create({'code': '890020', 'name': 'Sundry', 'account_type': 'asset_current',
                               'tag_ids': [Command.clear()]})
        self.env[MAP].create({'company_id': self.company.id, 'code_prefix': '8800',
                                                   'category': 'nc_financial'})
        mapping = self.env[FP]._ifrs_mapping_of(self.company)
        self.assertEqual(mapping.rule(child, '424990'), ('finance_costs', 'chart'))
        self.assertEqual(mapping.rule(prefixed, '880010'), ('nc_financial', 'map'))
        self.assertEqual(mapping.rule(plain, '890020'), (('other_receivables', 'other_payables'), 'type'))
        self.assertEqual(mapping.rule(self.books['tax_payable'], '210900'), ('current_tax_liab', 'map'))

    def test_unmapped_accounts_check(self):
        report = self.report(FP)
        self.assertIn('Accumulated Depreciation - Equipment', report['notice'])
        self.env[MAP].with_company(self.company).action_add_unmapped()
        row = self.env[MAP].search([('account_id', '=', self.books['accumulated'].id)])
        self.assertEqual(row.category, 'ppe')
        self.assertFalse(self.env[MAP]._om_ifrs_unmapped_accounts(self.company))
        self.assertNotIn('Accumulated Depreciation', self.report(FP)['notice'])

    # ------------------------------------------------------------------
    # Statement of financial position
    # ------------------------------------------------------------------

    def test_financial_position_balances(self):
        report = self.report(FP)
        for column, amount in (('n', 1406000.0), ('n1', 950000.0)):
            with self.subTest(column=column):
                self.assertAlmostEqual(self.line(report, 'total_assets')['values'][column], amount)
                self.assertAlmostEqual(self.line(report, 'total_el')['values'][column], amount)
        self.assertNotIn('differ', report['notice'])

    def test_financial_position_lines(self):
        report = self.report(FP)
        self.assertLines(report, {
            'ppe': 146000.0, 'trade_receivables': 277000.0, 'prepayments': 8000.0, 'cash': 975000.0,
            'share_capital': 500000.0, 'statutory_reserve': 10000.0, 'other_reserves': 50000.0,
            'retained_earnings': 299000.0, 'total_equity': 859000.0, 'nc_borrowings': 300000.0, 'eosb': 12000.0,
            'trade_payables': 86000.0, 'contract_liabilities': 20000.0, 'c_borrowings': 120000.0, 'ctl': 9000.0,
            'total_liabilities': 547000.0,
        })
        self.assertLines(report, {'trade_receivables': 30000.0, 'cash': 920000.0, 'retained_earnings': 150000.0,
                                  'total_equity': 650000.0}, column='n1')

    # ------------------------------------------------------------------
    # Statement of profit or loss
    # ------------------------------------------------------------------

    def test_profit_or_loss_by_nature(self):
        report = self.report(PL, expense_method='nature')
        self.assertLines(report, {
            'revenue': 500000.0, 'cost_of_sales': -150000.0, 'employee': -62000.0, 'depreciation': -24000.0,
            'impairment': -3000.0, 'other_expenses': -42000.0, 'operating_profit': 219000.0,
            'finance_income': 4000.0, 'finance_costs': -15000.0, 'pbt': 208000.0, 'income_tax': -9000.0,
            'profit': 199000.0, 'oci_items': 50000.0, 'total_oci': 50000.0, 'tci': 249000.0,
        })
        self.assertLines(report, {'revenue': 230000.0, 'cost_of_sales': -80000.0, 'profit': 150000.0}, column='n1')

    def test_profit_or_loss_by_function(self):
        """By function the advertising is a selling expense, the employees, depreciation and rent are
        administration; the operating profit is the same as by nature."""
        report = self.report(PL, expense_method='function')
        self.assertLines(report, {
            'revenue': 500000.0, 'fn_cost_of_sales': -150000.0, 'gross_profit': 350000.0,
            'fn_distribution': -6000.0, 'fn_administrative': -122000.0, 'impairment': -3000.0,
            'operating_profit': 219000.0, 'profit': 199000.0,
        })
        self.env[MAP].create({
            'company_id': self.company.id, 'account_id': self.env['account.chart.template'].with_company(
                self.company).ref('uae_account_410100').id, 'category': 'employee', 'function': 'cost_of_sales'})
        report = self.report(PL, expense_method='function')
        self.assertLines(report, {'fn_cost_of_sales': -200000.0, 'fn_administrative': -72000.0,
                                  'operating_profit': 219000.0})

    # ------------------------------------------------------------------
    # Statement of cash flows
    # ------------------------------------------------------------------

    def test_cash_flow(self):
        report = self.report(CF)
        self.assertLines(report, {
            'cf_pbt': 208000.0, 'cf_depreciation': 24000.0, 'cf_finance_costs': 15000.0,
            'cf_finance_income': -4000.0, 'cf_oci': 50000.0, 'cf_before_wc': 293000.0, 'cf_receivables': -247000.0,
            'cf_prepayments': -8000.0, 'cf_payables': 86000.0, 'cf_contract': 20000.0, 'cf_eosb': 12000.0,
            'cf_generated': 156000.0, 'cf_taxes': 0.0, 'cf_net_operating': 156000.0, 'cf_capex': -170000.0,
            'cf_interest_received': 4000.0, 'cf_net_investing': -166000.0, 'cf_borrowings': 120000.0,
            'cf_finance_paid': -15000.0, 'cf_dividends': -40000.0, 'cf_net_financing': 65000.0,
            'cf_net_change': 55000.0, 'cf_cash_start': 920000.0, 'cf_cash_end': 975000.0,
        })

    # ------------------------------------------------------------------
    # Statement of changes in equity
    # ------------------------------------------------------------------

    def test_changes_in_equity(self):
        report = self.report(EQ)
        expected = {
            'close_0': {'share_capital': 500000.0, 'retained_earnings': 150000.0, 'total': 650000.0},
            'profit_1': {'retained_earnings': 199000.0, 'total': 199000.0},
            'oci_1': {'other_reserves': 50000.0, 'total': 50000.0},
            'tci_1': {'total': 249000.0},
            'dividends_1': {'retained_earnings': -40000.0, 'total': -40000.0},
            'transfers_1': {'statutory_reserve': 10000.0, 'retained_earnings': -10000.0, 'total': 0.0},
            'close_1': {'share_capital': 500000.0, 'statutory_reserve': 10000.0, 'other_reserves': 50000.0,
                        'retained_earnings': 299000.0, 'total': 859000.0},
            'open_0': {'total': 0.0},
            'capital_0': {'share_capital': 500000.0},
        }
        for key, columns in expected.items():
            for column, amount in columns.items():
                with self.subTest(row=key, column=column):
                    self.assertAlmostEqual(self.line(report, key)['values'][column], amount)
        self.assertNotIn('do not explain', report['notice'])
        self.assertNotIn('l-open_1', [line['id'] for line in report['lines']])
        fp = self.report(FP)
        self.assertAlmostEqual(self.line(report, 'close_1')['values']['total'],
                               self.line(fp, 'total_equity')['values']['n'])
        action = self.env[EQ].om_open_cell(report['options'], 'l-dividends_1', 'retained_earnings')
        self.assertAlmostEqual(sum(self.items(action).mapped('balance')), 40000.0)

    # ------------------------------------------------------------------
    # Figures for the returns
    # ------------------------------------------------------------------

    def test_financial_data(self):
        data = self.company._om_ifrs_financial_data('2026-01-01', '2026-12-31')
        self.assertAlmostEqual(data['revenue'], 500000.0)
        self.assertAlmostEqual(data['net_profit'], 199000.0)
        self.assertAlmostEqual(data['profit_before_tax'], 208000.0)
        self.assertAlmostEqual(data['income_tax'], 9000.0)
        self.assertAlmostEqual(data['finance_costs'], 15000.0)
        self.assertAlmostEqual(data['total_assets'], 1406000.0)
        self.assertAlmostEqual(data['total_equity'], 859000.0)
        self.assertAlmostEqual(data['categories']['depreciation'], 24000.0)


from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ae_reports.models.ifrs import (
    BS_CATEGORIES, CASH_FLOW, CATEGORY_LABELS, FINANCIAL_POSITION, PL_CATEGORIES, PROFIT_LOSS,
)
from odoo.addons.om_l10n_ae_reports.models.report_ae import OmL10nAeMapping
from odoo.addons.om_l10n_ae_reports.tests.common import uae_books

FP = 'om.l10n.ae.financial.position'
PL = 'om.l10n.ae.profit.loss'
CF = 'om.l10n.ae.cash.flow'
EQ = 'om.l10n.ae.equity'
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

    def test_every_category_has_one_line(self):
        """No category falls between two lines: each balance sheet category sits on exactly one line of the
        Statement of Financial Position and of the Statement of Cash Flows (cash apart), each income or expense
        category on one line of each layout of the Statement of Profit or Loss."""
        placed = [category for row in FINANCIAL_POSITION if row[0] == 'line' for category in row[4]]
        self.assertCountEqual(placed, BS_CATEGORIES)
        in_cash_flow = [category for row in CASH_FLOW if row[0] == 'line' and row[4][0] != 'cash_start'
                        for category in row[4][1]]
        self.assertCountEqual(in_cash_flow + ['cash'], BS_CATEGORIES)
        for method, rows in PROFIT_LOSS.items():
            lines = [category for row in rows if row[0] == 'line' for category in row[4]]
            categories = {category for category in lines if not category.startswith('fn_')}
            with self.subTest(method=method):
                self.assertEqual(len(lines), len(set(lines)))
                if method == 'nature':
                    self.assertEqual(categories, set(PL_CATEGORIES))
        self.assertEqual(set(CATEGORY_LABELS), set(BS_CATEGORIES) | set(PL_CATEGORIES))

    def test_mapping_of_the_uae_chart(self):
        mapping = OmL10nAeMapping(self.env, self.company)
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
        self.assertEqual(self.env['om.l10n.ae.account.map']._om_ae_unmapped_accounts(self.company),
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
        self.env['om.l10n.ae.account.map'].create({'company_id': self.company.id, 'code_prefix': '8800',
                                                   'category': 'nc_financial'})
        mapping = OmL10nAeMapping(self.env, self.company)
        self.assertEqual(mapping.rule(child, '424990'), ('finance_costs', 'chart'))
        self.assertEqual(mapping.rule(prefixed, '880010'), ('nc_financial', 'map'))
        self.assertEqual(mapping.rule(plain, '890020'), (('other_receivables', 'other_payables'), 'type'))
        self.assertEqual(mapping.rule(self.books['tax_payable'], '210900'), ('current_tax_liab', 'map'))

    def test_mapping_refuses_a_line_of_the_other_statement(self):
        Map = self.env['om.l10n.ae.account.map']
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'account_id': self.books['accumulated'].id,
                        'category': 'revenue'})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'category': 'ppe', 'account_id': self.env[
                'account.chart.template'].with_company(self.company).ref('uae_account_500100').id})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'category': 'ppe'})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'code_prefix': '52', 'category': 'finance_income',
                        'function': 'administrative'})

    def test_unmapped_accounts_check(self):
        report = self.report(FP)
        self.assertIn('Accumulated Depreciation - Equipment', report['notice'])
        self.env['om.l10n.ae.account.map'].with_company(self.company).action_add_unmapped()
        row = self.env['om.l10n.ae.account.map'].search([('account_id', '=', self.books['accumulated'].id)])
        self.assertEqual(row.category, 'ppe')
        self.assertFalse(self.env['om.l10n.ae.account.map']._om_ae_unmapped_accounts(self.company))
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

    def test_balances_on_their_side(self):
        """A customer who paid in advance is a contract liability, a vendor paid in advance a prepayment, a bank
        account in overdraft a borrowing."""
        report = self.report(FP)
        customer_c, vendor_w = self.books['partners'][2], self.books['partners'][7]
        advances = self.items(self.env[FP].om_open_line(report['options'], 'l-contract_liabilities'))
        self.assertEqual(advances.partner_id, customer_c)
        prepaid = self.items(self.env[FP].om_open_line(report['options'], 'l-prepayments'))
        self.assertEqual(prepaid.partner_id, vendor_w)
        borrowings = self.items(self.env[FP].om_open_line(report['options'], 'l-c_borrowings'))
        self.assertEqual(borrowings.account_id, self.books['second_bank'])

    def test_amounts_in_thousands(self):
        report = self.report(FP, amount_unit='thousands')
        self.assertEqual(self.line(report, 'total_assets')['values']['n'], 1406.0)
        column = next(column for column in report['columns'] if column['key'] == 'n')
        self.assertEqual((column['type'], column['digits']), ('float', 0))
        self.assertIn('thousands', report['subtitle'])
        self.assertEqual(self.line(self.report(FP, amount_unit='millions'), 'total_assets')['values']['n'], 1.41)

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
        self.env['om.l10n.ae.account.map'].create({
            'company_id': self.company.id, 'account_id': self.env['account.chart.template'].with_company(
                self.company).ref('uae_account_410100').id, 'category': 'employee', 'function': 'cost_of_sales'})
        report = self.report(PL, expense_method='function')
        self.assertLines(report, {'fn_cost_of_sales': -200000.0, 'fn_administrative': -72000.0,
                                  'operating_profit': 219000.0})

    def test_result_ties_to_the_equity(self):
        """The profit is the profit for the year in the retained earnings, the other comprehensive income the
        change of the other reserves."""
        pl = self.report(PL)
        options = self.env[FP]._om_normalize_options(FY)
        data = self.env[FP]._om_prepare(options)._om_compute(options)
        parts = data['periods'][0]['parts']
        self.assertAlmostEqual(self.line(pl, 'profit')['values']['n'],
                               parts['retained_earnings']['earnings-current']['amount'])
        self.assertAlmostEqual(self.line(pl, 'total_oci')['values']['n'],
                               parts['other_reserves']['earnings-oci']['amount'])

    def test_line_opens_its_journal_items(self):
        report = self.report(PL)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 500000.0)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n1'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 230000.0)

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

    def test_cash_flow_ties_to_the_cash(self):
        """The net change of the statement is the change of the cash of the Statement of Financial Position, in
        both years."""
        fp = self.report(FP)
        report = self.report(CF)
        for column in ('n', 'n1'):
            with self.subTest(column=column):
                self.assertAlmostEqual(self.line(report, 'cf_cash_end')['values'][column],
                                       self.line(fp, 'cash')['values'][column])
        self.assertAlmostEqual(self.line(report, 'cf_net_change')['values']['n1'], 920000.0)
        self.assertNotIn('differs', report['notice'])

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
    # Figures for the returns, companies, export
    # ------------------------------------------------------------------

    def test_financial_data(self):
        data = self.company._om_ae_financial_data('2026-01-01', '2026-12-31')
        self.assertAlmostEqual(data['revenue'], 500000.0)
        self.assertAlmostEqual(data['net_profit'], 199000.0)
        self.assertAlmostEqual(data['profit_before_tax'], 208000.0)
        self.assertAlmostEqual(data['income_tax'], 9000.0)
        self.assertAlmostEqual(data['finance_costs'], 15000.0)
        self.assertAlmostEqual(data['total_assets'], 1406000.0)
        self.assertAlmostEqual(data['total_equity'], 859000.0)
        self.assertAlmostEqual(data['categories']['depreciation'], 24000.0)

    def test_company_without_uae_books(self):
        other = self.env['res.company'].create({'name': 'Other Co', 'country_id': self.env.ref('base.us').id})
        self.env.user.company_ids |= other
        self.env['account.chart.template'].try_loading('generic_coa', other, install_demo=False)
        env = self.env(context={**self.env.context, 'allowed_company_ids': [other.id]})
        self.assertIn('Other Co', env[FP].om_get_report(FY)['notice'])
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, other.id]})
        report = env[FP].om_get_report(FY)
        self.assertIn('Left out', report['notice'])
        self.assertAlmostEqual(self.line(report, 'total_assets')['values']['n'], 1406000.0)

    def test_export(self):
        for model in (FP, PL, CF, EQ):
            with self.subTest(model=model):
                options = {**FY, 'amount_unit': 'thousands'}
                export = self.env[model].om_export_data(options, expand_all=True)
                self.assertTrue(export['lines'])
                self.assertIn('thousands', export['note'])
                html = self.env['ir.actions.report']._render_qweb_html(
                    'om_report_engine.action_report_dynamic', None,
                    data={'params': {'model': model, 'format': 'pdf', 'options': options, 'expand_all': True}})[0]
                self.assertIn(export['title'], html.decode())

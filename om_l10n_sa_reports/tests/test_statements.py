from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_sa_reports.models.ifrs import (
    BS_CATEGORIES, CASH_FLOW, FINANCIAL_POSITION, PL_CATEGORIES, PROFIT_LOSS,
)
from odoo.addons.om_l10n_sa_reports.models.report_sa import OmL10nSaMapping
from odoo.addons.om_l10n_sa_reports.tests.common import saudi_books

FP = 'om.l10n.sa.financial.position'
PL = 'om.l10n.sa.profit.loss'
CF = 'om.l10n.sa.cash.flow'
EQ = 'om.l10n.sa.equity'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestSaudiStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('sa')
    @AccountTestInvoicingCommon.setup_chart_template('sa')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.books = saudi_books(cls.env, cls.company)

    def report(self, model, options=FY, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def items(self, action):
        return self.env['account.move.line'].search(action['domain'])

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_every_category_has_one_line(self):
        """No category falls between two lines: each sits on exactly one line of the Statement of Financial
        Position, of each presentation of the Statement of Profit or Loss and of the Statement of Cash Flows
        (cash apart)."""
        placed = [category for row in FINANCIAL_POSITION if row[0] == 'line' for category in row[4]]
        self.assertCountEqual(placed, BS_CATEGORIES)
        cash_flow = [category for row in CASH_FLOW if row[0] == 'line' and row[4][0] in ('bs', 'taxes', 'capex')
                     for category in row[4][1] if category in BS_CATEGORIES]
        self.assertCountEqual(cash_flow + ['cash'], BS_CATEGORIES)
        for presentation, rows in PROFIT_LOSS.items():
            placed = [category for row in rows if row[0] == 'line' for category in row[4][0]]
            with self.subTest(presentation=presentation):
                self.assertCountEqual(placed, PL_CATEGORIES)

    def test_mapping_of_the_saudi_chart(self):
        mapping = OmL10nSaMapping(self.env, self.company)
        chart = self.env['account.chart.template'].with_company(self.company)
        cases = [
            ('sa_account_100109', 'intangibles'), ('sa_account_100108', 'ppe'), ('sa_account_100101', 'right_of_use'),
            ('sa_account_131100', 'inventories'), ('sa_account_104020', 'prepayments'),
            ('sa_account_102011', 'trade_receivables'), ('sa_account_100103', 'prepayments'),
            ('sa_account_160100', 'cash'), ('sa_account_200100', 'lt_borrowings'),
            ('sa_account_202001', 'employee_benefits'), ('sa_account_201019', 'zakat_tax_payable'),
            ('sa_account_201017', 'other_payables'), ('sa_account_202003', 'other_payables'),
            ('sa_account_201002', 'trade_payables'), ('sa_account_240200', 'contract_liab'),
            ('sa_account_601000', 'share_capital'), ('sa_account_604000', 'retained_earnings'),
            ('sa_account_605000', 'dividends'), ('sa_account_500001', 'revenue'),
            ('sa_account_500009', 'finance_income'), ('sa_account_400001', 'cost_of_sales'),
            ('sa_account_400003', 'employee'), ('sa_account_401006', 'depreciation'),
            ('sa_account_400059', 'finance_costs'), ('sa_account_400068', 'impairment'),
            ('sa_account_400072', 'zakat'), ('sa_account_400055', 'income_tax'),
        ]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(chart.ref(template)), (category, 'chart'))
        self.assertEqual(mapping.rule(self.company.account_journal_suspense_account_id)[0],
                         ('prepayments', 'other_payables'))

    def test_mapping_by_hand_parent_code_and_type(self):
        Account = self.env['account.account'].with_company(self.company)
        chart = self.env['account.chart.template'].with_company(self.company)
        under_finance = Account.create({'code': '430900', 'name': 'Murabaha Charges', 'account_type': 'expense',
                                        'parent_id': chart.ref('sa_account_430000').id,
                                        'tag_ids': [Command.clear()]})
        by_code = Account.create({'code': '160900', 'name': 'Petty Cash Riyadh', 'account_type': 'asset_current',
                                  'tag_ids': [Command.clear()]})
        prefixed = Account.create({'code': '190010', 'name': 'Murabaha Deposit', 'account_type': 'asset_current',
                                   'tag_ids': [Command.clear()]})
        self.env['om.l10n.sa.account.map'].create({'company_id': self.company.id, 'code_prefix': '1900',
                                                   'category': 'c_investments'})
        mapping = OmL10nSaMapping(self.env, self.company)
        self.assertEqual(mapping.rule(under_finance, '430900'), ('finance_costs', 'chart'))
        self.assertEqual(mapping.rule(by_code, '160900'), ('cash', 'chart'))
        self.assertEqual(mapping.rule(prefixed, '190010'), ('c_investments', 'map'))
        self.assertEqual(mapping.rule(self.books['sundry'], '180100'), (('prepayments', 'other_payables'), 'type'))
        self.assertEqual(mapping.rule(self.books['statutory'], '603000'), ('statutory_reserve', 'map'))

    def test_mapping_refuses_a_line_of_the_other_statement(self):
        with self.assertRaises(ValidationError):
            self.env['om.l10n.sa.account.map'].create({
                'company_id': self.company.id, 'account_id': self.books['sundry'].id, 'category': 'revenue'})
        with self.assertRaises(ValidationError):
            self.env['om.l10n.sa.account.map'].create({
                'company_id': self.company.id,
                'account_id': self.env['account.chart.template'].with_company(self.company).ref('sa_account_400003').id,
                'category': 'ppe'})
        with self.assertRaises(ValidationError):
            self.env['om.l10n.sa.account.map'].create({'company_id': self.company.id, 'category': 'ppe'})

    def test_unmapped_accounts_check(self):
        self.assertIn('Sundry Asset', self.report(FP)['notice'])
        unmapped = self.env['om.l10n.sa.account.map']._om_sa_unmapped_accounts(self.company)
        self.assertIn(self.books['sundry'], unmapped)
        self.env['om.l10n.sa.account.map'].with_company(self.company).action_add_unmapped()
        row = self.env['om.l10n.sa.account.map'].search([('account_id', '=', self.books['sundry'].id)])
        self.assertEqual(row.category, 'prepayments')
        self.assertFalse(self.env['om.l10n.sa.account.map']._om_sa_unmapped_accounts(self.company))
        self.assertNotIn('Sundry Asset', self.report(FP)['notice'])

    # ------------------------------------------------------------------
    # Statement of financial position
    # ------------------------------------------------------------------

    def test_financial_position_balances(self):
        report = self.report(FP)
        for column, amount in (('n', 2508000.0), ('n1', 1600000.0)):
            with self.subTest(column=column):
                self.assertAlmostEqual(self.line(report, 'total_assets')['values'][column], amount)
                self.assertAlmostEqual(self.line(report, 'total_el')['values'][column], amount)
        self.assertNotIn('differ', report['notice'])

    def test_financial_position_lines(self):
        report = self.report(FP)
        expected = {
            'ppe': (270000.0, 0.0), 'trade_receivables': (300000.0, 0.0), 'prepayments': (22000.0, 0.0),
            'cash': (1916000.0, 1600000.0), 'share_capital': (1000000.0, 1000000.0),
            'statutory_reserve': (10000.0, 0.0), 'retained_earnings': (486000.0, 200000.0),
            'total_equity': (1496000.0, 1200000.0), 'lt_borrowings': (400000.0, 400000.0),
            'employee_benefits': (30000.0, 0.0), 'trade_payables': (250000.0, 0.0), 'contract_liab': (20000.0, 0.0),
            'st_borrowings': (300000.0, 0.0), 'zakat_tax_payable': (12000.0, 0.0),
            'total_liab': (1012000.0, 400000.0),
        }
        for key, (current, previous) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertAlmostEqual(line['values']['n'], current)
                self.assertAlmostEqual(line['values']['n1'], previous)

    def test_balances_on_their_side(self):
        """A customer who paid in advance is a contract liability, a vendor paid in advance a prepayment, a bank
        account in overdraft a borrowing."""
        report = self.report(FP)
        customer_c, vendor_w = self.books['partners'][2], self.books['partners'][5]
        advances_received = self.items(self.env[FP].om_open_line(report['options'], 'l-contract_liab'))
        self.assertEqual(advances_received.partner_id, customer_c)
        advances_paid = self.items(self.env[FP].om_open_line(report['options'], 'l-prepayments'))
        self.assertIn(vendor_w, advances_paid.partner_id)
        self.assertNotIn(self.books['partners'][3], advances_paid.partner_id)
        borrowings = self.items(self.env[FP].om_open_line(report['options'], 'l-st_borrowings'))
        self.assertEqual(borrowings.account_id, self.books['second_bank'])

    def test_amounts_in_thousands(self):
        report = self.report(FP, amount_unit='thousands')
        self.assertEqual(self.line(report, 'total_assets')['values']['n'], 2508.0)
        column = next(column for column in report['columns'] if column['key'] == 'n')
        self.assertEqual((column['type'], column['digits']), ('float', 0))
        self.assertIn('thousands', report['subtitle'])
        self.assertEqual(self.line(self.report(FP, amount_unit='millions'), 'total_assets')['values']['n'], 2.51)

    def test_bilingual_labels(self):
        report = self.report(FP, labels='bilingual')
        self.assertEqual(self.line(report, 'cash')['name'], 'Cash and cash equivalents / النقد وما في حكمه')
        self.assertTrue(report['subtitle'].startswith('قائمة المركز المالي'))
        self.assertEqual(self.line(self.report(FP), 'cash')['name'], 'Cash and cash equivalents')

    # ------------------------------------------------------------------
    # Statement of profit or loss and other comprehensive income
    # ------------------------------------------------------------------

    def test_profit_or_loss_by_nature(self):
        report = self.report(PL)
        expected = {
            'revenue': (800000.0, 500000.0), 'materials': (250000.0, 200000.0), 'employee': (145000.0, 100000.0),
            'depreciation': (30000.0, 0.0), 'operating_profit': (375000.0, 200000.0),
            'finance_income': (4000.0, 0.0), 'finance_costs': (16000.0, 0.0), 'pbzt': (363000.0, 200000.0),
            'zakat': (12000.0, 0.0), 'profit': (351000.0, 200000.0), 'oci_items': (-5000.0, 0.0),
            'tci': (346000.0, 200000.0),
        }
        for key, (current, previous) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertAlmostEqual(line['values']['n'], current)
                self.assertAlmostEqual(line['values']['n1'], previous)

    def test_profit_or_loss_by_function(self):
        report = self.report(PL, presentation='function')
        expected = {'cost_of_sales': 250000.0, 'gross_profit': 550000.0, 'admin': 175000.0,
                    'operating_profit': 375000.0, 'tci': 346000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_profit_ties_to_the_financial_position(self):
        """The total comprehensive income is the profit of the year in the retained earnings of the Statement of
        Financial Position."""
        tci = self.line(self.report(PL), 'tci')['values']
        options = self.env[FP]._om_normalize_options(FY)
        data = self.env[FP]._om_prepare(options)._om_compute(options)
        current = data['periods'][0]['parts']['retained_earnings']['earnings-current']['amount']
        self.assertAlmostEqual(tci['n'], current)

    def test_line_opens_its_journal_items(self):
        report = self.report(PL)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 800000.0)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n1'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 500000.0)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-oci_items', 'n'))
        self.assertEqual(lines.account_id, self.books['remeasurement'])

    # ------------------------------------------------------------------
    # Statement of cash flows
    # ------------------------------------------------------------------

    def test_cash_flow(self):
        report = self.report(CF)
        expected = {
            'cf_pbzt': 363000.0, 'cf_oci': -5000.0, 'cf_before_wc': 400000.0, 'cf_receivables': -300000.0,
            'cf_prepayments': -22000.0, 'cf_payables': 250000.0, 'cf_other_payables': 20000.0,
            'cf_employee_benefits': 30000.0, 'cf_generated': 378000.0, 'cf_zakat_tax': 0.0,
            'cf_net_operating': 378000.0, 'cf_capex': -300000.0, 'cf_finance_received': 4000.0,
            'cf_net_investing': -296000.0, 'cf_borrowings': 300000.0, 'cf_finance_paid': -16000.0,
            'cf_dividends': -50000.0, 'cf_net_financing': 234000.0, 'cf_net_change': 316000.0,
            'cf_cash_start': 1600000.0, 'cf_cash_end': 1916000.0,
        }
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_cash_flow_ties_to_the_cash(self):
        """The cash at the end of the statement is the cash of the Statement of Financial Position, in both
        years, and its net change the movement of the bank account."""
        fp = self.report(FP)
        report = self.report(CF)
        for column in ('n', 'n1'):
            with self.subTest(column=column):
                self.assertAlmostEqual(self.line(report, 'cf_cash_end')['values'][column],
                                       self.line(fp, 'cash')['values'][column])
        self.assertNotIn('differs', report['notice'])
        cash = self.env['account.move.line'].search([
            ('account_id', '=', self.books['bank'].id), ('parent_state', '=', 'posted'),
            ('date', '>=', '2026-01-01'), ('date', '<=', '2026-12-31')])
        self.assertAlmostEqual(sum(cash.mapped('balance')), self.line(report, 'cf_net_change')['values']['n'])

    # ------------------------------------------------------------------
    # Statement of changes in equity
    # ------------------------------------------------------------------

    def test_changes_in_equity(self):
        report = self.report(EQ, hide_zero=False)
        opening = self.line(report, '0-eq_opening')['values']
        self.assertAlmostEqual(opening['share_capital'], 1000000.0)
        self.assertAlmostEqual(opening['retained_earnings'], 200000.0)
        self.assertAlmostEqual(self.line(report, '0-eq_profit')['values']['retained_earnings'], 351000.0)
        self.assertAlmostEqual(self.line(report, '0-eq_oci')['values']['retained_earnings'], -5000.0)
        statutory = self.line(report, '0-eq_statutory')['values']
        self.assertEqual((statutory['statutory_reserve'], statutory['retained_earnings']), (10000.0, -10000.0))
        self.assertAlmostEqual(self.line(report, '0-eq_dividends')['values']['retained_earnings'], -50000.0)
        self.assertAlmostEqual(self.line(report, '0-eq_other')['values']['total'], 0.0)
        closing = self.line(report, '0-eq_closing')['values']
        fp = self.report(FP)
        for column, line in (('share_capital', 'share_capital'), ('statutory_reserve', 'statutory_reserve'),
                             ('retained_earnings', 'retained_earnings'), ('total', 'total_equity')):
            with self.subTest(column=column):
                self.assertAlmostEqual(closing[column], self.line(fp, line)['values']['n'])
        # the earlier year ends where the current one starts
        self.assertEqual(self.line(report, '1-eq_closing')['values'], opening)
        action = self.env[EQ].om_open_cell(report['options'], 'l-0-eq_dividends', 'retained_earnings')
        self.assertAlmostEqual(sum(self.items(action).mapped('balance')), 50000.0)

    # ------------------------------------------------------------------
    # Figures for zakat, companies and export
    # ------------------------------------------------------------------

    def test_financial_data_for_zakat(self):
        data = self.env['om.l10n.sa.report']._om_sa_financial_data(self.company, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(data['balances']['share_capital'], -1000000.0)
        self.assertAlmostEqual(data['balances']['ppe'], 270000.0)
        self.assertAlmostEqual(data['balances']['employee_benefits'], -30000.0)
        self.assertAlmostEqual(data['brought_forward'], -200000.0)
        self.assertAlmostEqual(data['profit_before_zakat'], 363000.0)
        self.assertAlmostEqual(data['net_profit'], 351000.0)
        self.assertIn(self.books['sundry'], data['unmapped'])

    def test_company_without_saudi_books(self):
        other = self.env['res.company'].create({'name': 'Other Co', 'country_id': self.env.ref('base.us').id})
        self.env.user.company_ids |= other
        self.env['account.chart.template'].try_loading('generic_coa', other, install_demo=False)
        env = self.env(context={**self.env.context, 'allowed_company_ids': [other.id]})
        self.assertIn('Other Co', env[FP].om_get_report(FY)['notice'])
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, other.id]})
        report = env[FP].om_get_report(FY)
        self.assertIn('Left out', report['notice'])
        self.assertAlmostEqual(self.line(report, 'total_assets')['values']['n'], 2508000.0)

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

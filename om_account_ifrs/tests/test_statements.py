from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout, _lt
from odoo.addons.om_account_ifrs.tests.common import ifrs_books

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
CF = 'om.ifrs.cash.flow'
EQ = 'om.ifrs.equity'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


class CodeLayout(IfrsLayout):
    """A country layout for the tests: it places the office expenses of its chart by their code."""
    key = 'test_code'
    CODE_RULES = {'955': 'employee'}


class SecondLanguageLayout(IfrsLayout):
    key = 'test_language'
    SECOND_LANGUAGE = 'xx_XX'
    TRANSLATIONS = {'xx': {'TOTAL ASSETS': 'TOTAL DES ACTIFS'}}


class OciInProfitLayout(IfrsLayout):
    key = 'test_oci'
    OCI_RESERVE = None


@tagged('post_install', '-at_install')
class TestIfrsStatements(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.books = ifrs_books(cls.env, cls.company)

    def report(self, model, options=FY, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def assertLines(self, report, expected, column='n'):
        for key, amount in expected.items():
            with self.subTest(line=key, column=column):
                self.assertAlmostEqual(self.line(report, key)['values'][column], amount)

    def with_layout(self, layout):
        """The statements of the company with ``layout`` registered for its chart of accounts."""
        layout.CHARTS = (self.company.chart_template,)
        return patch.object(self.registry['om.ifrs.report'], '_ifrs_layouts', lambda self: [layout])

    # ------------------------------------------------------------------
    # Layout and mapping
    # ------------------------------------------------------------------

    def test_layout_is_sound(self):
        """Each balance sheet category sits on one line of the Statement of Financial Position and of the Cash
        Flows, each income or expense category once in each Statement of Profit or Loss, each row has a label,
        and each type rule fits the accounts of its type."""
        self.assertEqual(IfrsLayout.problems(), [])
        # an account type added by Odoo needs a rule
        types = set(self.env['account.account']._fields['account_type'].get_values(self.env))
        self.assertEqual(set(IfrsLayout.TYPE_RULES), types - {'off_balance'})
        for account_type, (rule, _known) in IfrsLayout.TYPE_RULES.items():
            earnings = account_type.startswith(('income', 'expense'))
            with self.subTest(account_type=account_type):
                self.assertTrue(IfrsLayout.fits(rule, earnings))

    def test_mapping_by_type_by_hand_and_by_prefix(self):
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
        books = self.books
        self.assertEqual(mapping.rule(books['receivable'], '911100'), ('trade_receivables', 'chart'))
        self.assertEqual(mapping.rule(books['equipment'], '912100'), ('ppe', 'chart'))
        retained = self.env['account.account'].create({
            'code': '930999', 'name': 'Accumulated Retained Earnings', 'account_type': 'equity_retained',
        })
        self.assertEqual(mapping.rule(retained, '930999'), ('retained_earnings', 'chart'))
        self.assertEqual(mapping.rule(books['salaries'], '952000'), ('employee', 'map'))
        self.assertEqual(mapping.rule(books['loan'], '925010'), ('nc_borrowings', 'map'))
        self.assertEqual(mapping.rule(books['office'], '955000'), ('other_expenses', 'type'))
        self.assertEqual(mapping.function(books['salaries'], '952000', 'employee'), 'distribution')
        self.assertEqual(mapping.function(books['office'], '955000', 'other_expenses'), 'administrative')
        self.assertEqual(mapping.rule(self.company.account_journal_suspense_account_id)[0],
                         ('other_receivables', 'other_payables'))

    def test_country_layout_places_the_accounts_of_its_chart(self):
        with self.with_layout(CodeLayout):
            mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
            self.assertIs(mapping.layout, CodeLayout)
            self.assertEqual(mapping.rule(self.books['office'], '955000'), ('employee', 'chart'))
            report = self.report(PL, hide_zero=False)
            self.assertLines(report, {'employee': -13000.0, 'other_expenses': 0.0})
            self.assertNotIn('Office Expenses', report['notice'])

    def test_mapping_refuses_a_line_of_the_other_statement(self):
        Map = self.env['om.ifrs.account.map']
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'account_id': self.books['equipment'].id,
                        'category': 'revenue'})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'account_id': self.books['office'].id, 'category': 'ppe'})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'category': 'ppe'})
        with self.assertRaises(ValidationError):
            Map.create({'company_id': self.company.id, 'code_prefix': '94', 'category': 'finance_income',
                        'function': 'administrative'})

    def test_unmapped_accounts_check(self):
        self.assertIn('Office Expenses', self.report(PL)['notice'])
        Map = self.env['om.ifrs.account.map'].with_company(self.company)
        self.assertIn(self.books['office'], Map._om_ifrs_unmapped_accounts(self.company))
        Map.action_add_unmapped()
        row = Map.search([('account_id', '=', self.books['office'].id)])
        self.assertEqual(row.category, 'other_expenses')
        self.assertFalse(Map._om_ifrs_unmapped_accounts(self.company))
        self.assertNotIn('Office Expenses', self.report(PL)['notice'])

    # ------------------------------------------------------------------
    # Statements
    # ------------------------------------------------------------------

    def test_financial_position(self):
        report = self.report(FP)
        self.assertLines(report, {
            'ppe': 34000.0, 'trade_receivables': 60000.0, 'cash': 127000.0, 'total_assets': 221000.0,
            'share_capital': 100000.0, 'other_reserves': 10000.0, 'retained_earnings': 53000.0,
            'total_equity': 163000.0, 'nc_borrowings': 50000.0, 'contract_liabilities': 5000.0, 'ctl': 3000.0,
            'total_liabilities': 58000.0, 'total_el': 221000.0,
        })
        self.assertLines(report, {'cash': 175000.0, 'retained_earnings': 25000.0, 'total_assets': 175000.0,
                                  'total_el': 175000.0}, column='n1')

    def test_profit_or_loss_by_nature(self):
        report = self.report(PL, expense_method='nature')
        self.assertLines(report, {
            'revenue': 60000.0, 'employee': -12000.0, 'depreciation': -6000.0, 'other_expenses': -1000.0,
            'operating_profit': 41000.0, 'finance_costs': -2000.0, 'pbt': 39000.0, 'income_tax': -3000.0,
            'profit': 36000.0, 'oci_items': 10000.0, 'tci': 46000.0,
        })
        self.assertLines(report, {'revenue': 40000.0, 'cost_of_sales': -15000.0, 'profit': 25000.0}, column='n1')

    def test_profit_or_loss_by_function(self):
        report = self.report(PL, expense_method='function', hide_zero=False)
        self.assertLines(report, {
            'revenue': 60000.0, 'fn_cost_of_sales': 0.0, 'gross_profit': 60000.0, 'fn_distribution': -12000.0,
            'fn_administrative': -7000.0, 'operating_profit': 41000.0, 'profit': 36000.0,
        })

    def test_amounts_in_thousands(self):
        report = self.report(FP, amount_unit='thousands')
        self.assertLines(report, {'total_assets': 221.0, 'cash': 127.0})

    def test_cash_flow_ties_to_the_cash(self):
        report = self.report(CF)
        self.assertLines(report, {'cf_net_change': -48000.0, 'cf_cash_start': 175000.0, 'cf_cash_end': 127000.0})
        self.assertLines(report, {'cf_cash_end': 175000.0}, column='n1')

    def test_changes_in_equity(self):
        report = self.report(EQ)
        close = self.line(report, 'close_1')
        self.assertAlmostEqual(close['values']['total'], 163000.0)
        self.assertAlmostEqual(close['values']['retained_earnings'], 53000.0)
        self.assertAlmostEqual(close['values']['other_reserves'], 10000.0)
        self.assertNotIn('do not explain', report['notice'])

    def test_oci_with_the_profit_when_the_layout_says_so(self):
        with self.with_layout(OciInProfitLayout):
            report = self.report(FP, hide_zero=False)
        self.assertLines(report, {'other_reserves': 0.0, 'retained_earnings': 63000.0, 'total_el': 221000.0})

    def test_line_opens_its_journal_items(self):
        report = self.report(FP)
        action = self.env[FP]._om_cell_action(report['options'], 'l-trade_receivables', 'n')
        items = self.env['account.move.line'].search(action['domain'])
        self.assertEqual(items.partner_id, self.books['partners'][0])
        self.assertAlmostEqual(sum(items.mapped('balance')), 60000.0)

    def test_labels_in_two_languages(self):
        Report = self.env[FP]
        with self.with_layout(SecondLanguageLayout):
            self.assertEqual(Report._ifrs_label({'labels': 'bilingual'}, IfrsLayout.LABELS['total_assets']),
                             'TOTAL ASSETS / TOTAL DES ACTIFS')
            self.assertEqual(Report._ifrs_label({'labels': 'user'}, IfrsLayout.LABELS['total_assets']),
                             'TOTAL ASSETS')
            # a label without a wording in the second language is printed once
            self.assertEqual(Report._ifrs_label({'labels': 'bilingual'}, _lt("Revenue")), 'Revenue')

    def test_figures_for_the_returns(self):
        figures = self.env['om.ifrs.report']._om_ifrs_figures(self.company, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(figures['profit_before_tax'], 39000.0)
        self.assertAlmostEqual(figures['net_profit'], 36000.0)
        self.assertAlmostEqual(figures['brought_forward'], -25000.0)
        self.assertAlmostEqual(figures['balances']['cash'], 127000.0)
        data = self.company._om_ifrs_financial_data('2026-01-01', '2026-12-31')
        self.assertAlmostEqual(data['net_profit'], 36000.0)
        self.assertAlmostEqual(data['total_assets'], 221000.0)

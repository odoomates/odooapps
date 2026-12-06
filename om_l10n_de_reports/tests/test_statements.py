from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_de_reports.models.hgb import ASSET_ITEMS, LIABILITY_ITEMS, balance_rows, income_rows
from odoo.addons.om_l10n_de_reports.tests.common import german_books

BILANZ = 'om.l10n.de.bilanz'
GUV = 'om.l10n.de.guv'
YEAR = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}
END = {'date_preset': 'custom', 'date_to': '2026-12-31'}


class GermanStatementsCase(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly')
        cls.company = cls.company_data['company']
        cls.books = german_books(cls.env, cls.company, 2026)

    def report(self, model, options, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def values(self, report, key):
        line = next((line for line in report['lines'] if line['id'] == 'l-%s' % key), None)
        return line and line['values']

    def value(self, report, key, column='current'):
        values = self.values(report, key)
        return values[column] if values else 0.0


class GermanStatementsTests:
    """The tests of both charts (SKR03 and SKR04): the books of tests/common.py give the same figures."""

    # ------------------------------------------------------------------
    # Bilanz
    # ------------------------------------------------------------------

    def test_balance_sheet_items(self):
        report = self.report(BILANZ, END, size='large', hide_zero=False)
        expected = {
            'A_II_2': 8000.0,       # machine 10,000 less its depreciation booked on the contra account
            'B_II_1': 8800.0,       # customer A
            'B_II_4': 4000.0,       # input VAT 3,952 and supplier Y paid in advance 48
            'B_IV': 40890.0,        # the bank account in debit
            'P_A_I': 25000.0,       # capital
            'P_A_IV': 6000.0,       # result of the previous year, not carried forward
            'P_A_V': 4550.0,        # net income of the year
            'P_B_3': 400.0,         # provision
            'P_C_2': 11900.0,       # the second bank account in overdraft
            'P_C_4': 7140.0,        # supplier X
            'P_C_8': 6700.0,        # output VAT 6,270 and customer B who paid too much 430
        }
        for key, amount in expected.items():
            with self.subTest(item=key):
                self.assertAlmostEqual(self.value(report, key), amount)
        self.assertAlmostEqual(self.value(report, 'total_assets'), 61690.0)
        self.assertAlmostEqual(self.value(report, 'total_liabilities'), 61690.0)
        # the groups add up their items
        self.assertAlmostEqual(self.value(report, 'B_II'), 12800.0)
        self.assertAlmostEqual(self.value(report, 'P_A'), 35550.0)

    def test_previous_year_column(self):
        report = self.report(BILANZ, END, size='large', hide_zero=False)
        self.assertAlmostEqual(self.value(report, 'B_IV', 'previous'), 32140.0)
        self.assertAlmostEqual(self.value(report, 'P_A_V', 'previous'), 6000.0)
        self.assertAlmostEqual(self.value(report, 'P_A_IV', 'previous'), 0.0)
        self.assertAlmostEqual(self.value(report, 'total_assets', 'previous'),
                               self.value(report, 'total_liabilities', 'previous'))

    def test_accounts_change_side_with_their_balance(self):
        report = self.env[BILANZ]
        tags = report._de_tags()
        account = self.books['account']
        receivable, payable, bank = self.books['receivable'], self.books['payable'], self.books['bank_account']
        cases = [
            (receivable, 100.0, 'B_II_1'), (receivable, -100.0, 'P_C_8'),
            (payable, -100.0, 'P_C_4'), (payable, 100.0, 'B_II_4'),
            (bank, 100.0, 'B_IV'), (bank, -100.0, 'P_C_2'),
            (account('provisions'), -100.0, 'P_B_3'), (account('capital'), -100.0, 'P_A_I'),
        ]
        for record, balance, item in cases:
            with self.subTest(account=record.code, balance=balance):
                self.assertEqual(report._de_item_of(record, balance, tags, [])[0], item)

    def test_account_without_tag_is_placed_and_reported(self):
        contra = self.books['account']('machine_depreciation')
        self.assertFalse(contra.tag_ids, "the contra account of the localization carries no HGB tag")
        report = self.report(BILANZ, END, size='large', hide_zero=False)
        self.assertIn(contra.code, report['notice'])
        machine_line = self.env[BILANZ].om_get_children({**END, 'size': 'large', 'hide_zero': False}, 'l-A_II_2')
        self.assertIn('l-A_II_2|p-acc-%s' % contra.id, [line['id'] for line in machine_line['lines']])

    def test_size_presentation(self):
        small = self.report(BILANZ, END, size='small', hide_zero=False)
        ids = [line['id'] for line in small['lines']]
        self.assertNotIn('l-B_II_1', ids, "small companies show letters and Roman numerals only")
        self.assertAlmostEqual(self.value(small, 'B_II'), 12800.0)
        self.assertAlmostEqual(self.value(small, 'P_C'), 25740.0)
        micro = self.report(BILANZ, END, size='micro', hide_zero=False)
        ids = [line['id'] for line in micro['lines']]
        self.assertNotIn('l-B_II', ids, "micro companies show letters only")
        self.assertAlmostEqual(self.value(micro, 'A'), 8000.0)
        self.assertAlmostEqual(self.value(micro, 'B'), 53690.0)
        self.assertAlmostEqual(self.value(micro, 'P_A'), 35550.0)
        self.assertAlmostEqual(self.value(micro, 'total_assets'), self.value(micro, 'total_liabilities'))

    def test_every_item_once_in_each_layout(self):
        for depth in (1, 2, 3):
            rows = balance_rows(depth)
            for items, side in ((ASSET_ITEMS, 'assets'), (LIABILITY_ITEMS, 'liabilities')):
                lines = [item for kind, _key, _level, row_items in rows if kind == 'line' for item in row_items
                         if item in items]
                with self.subTest(depth=depth, side=side):
                    self.assertEqual(sorted(lines), sorted(items))

    def test_drill_down_gives_the_figure(self):
        options = {**END, 'size': 'large', 'hide_zero': False}
        action = self.env[BILANZ].om_open_cell(options, 'l-P_C_8', 'current')
        lines = self.env['account.move.line'].search(Domain(action['domain']))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 6700.0)

    def test_company_without_german_chart(self):
        other = self.env['res.company'].create({'name': 'Other Co'})
        self.env.user.company_ids |= other
        report = self.env[BILANZ].with_context(allowed_company_ids=other.ids).om_get_report(END)
        self.assertIn('Other Co', report['notice'])
        self.assertAlmostEqual(self.value(report, 'total_assets'), 0.0)

    # ------------------------------------------------------------------
    # GuV
    # ------------------------------------------------------------------

    def test_income_statement_nature_of_expense(self):
        report = self.report(GUV, YEAR, size='large', method='nature', hide_zero=False)
        expected = {
            'g01': 23000.0, 'g05': 6800.0, 'g06': 6000.0, 'g07': 2000.0, 'g08': 2300.0, 'g08_1': 1600.0,
            'g08_5': 700.0, 'g11': 50.0, 'g13': 300.0, 'g14': 900.0, 'g15': 4750.0, 'g16': 200.0, 'g17': 4550.0,
        }
        for key, amount in expected.items():
            with self.subTest(item=key):
                self.assertAlmostEqual(self.value(report, key), amount)
        self.assertAlmostEqual(self.value(report, 'g01', 'previous'), 10000.0)
        self.assertAlmostEqual(self.value(report, 'g17', 'previous'), 6000.0)

    def test_net_income_equals_balance_sheet(self):
        balance = self.report(BILANZ, END, size='large', hide_zero=False)
        for size in ('large', 'small', 'micro'):
            for method in ('nature', 'cost_of_sales'):
                options = {'size': size, 'method': method, 'hide_zero': False}
                guv = self.report(GUV, YEAR, **options)
                key = self.env[GUV]._de_result_key(options)
                with self.subTest(size=size, method=method):
                    self.assertAlmostEqual(self.value(guv, key), self.value(balance, 'P_A_V'))
                    self.assertAlmostEqual(self.value(guv, key, 'previous'),
                                           self.value(balance, 'P_A_V', 'previous'))

    def test_gross_result_and_micro_items(self):
        gross = self.report(GUV, YEAR, size='small', method='nature', gross_result=True, hide_zero=False)
        self.assertAlmostEqual(self.value(gross, 'gross_result'), 16200.0)
        self.assertNotIn('l-g08_1', [line['id'] for line in gross['lines']])
        self.assertAlmostEqual(self.value(gross, 'g08'), 2300.0)
        large = self.report(GUV, YEAR, size='large', method='nature', gross_result=True, hide_zero=False)
        self.assertFalse(self.values(large, 'gross_result'), "§ 276 HGB is for small and medium-sized companies")
        self.assertIn('§ 276', large['notice'])
        micro = self.report(GUV, YEAR, size='micro', hide_zero=False)
        expected = {'m1': 23000.0, 'm2': 50.0, 'm3': 6800.0, 'm4': 6000.0, 'm5': 2000.0, 'm6': 2600.0,
                    'm7': 1100.0, 'm8': 4550.0}
        for key, amount in expected.items():
            with self.subTest(item=key):
                self.assertAlmostEqual(self.value(micro, key), amount)

    def test_cost_of_sales_method(self):
        account = self.books['account']
        self.env['om.l10n.de.cost.function'].create([
            {'company_id': self.company.id, 'account_id': account('salaries').id, 'function': 'cost_of_sales',
             'percent': 60.0},
            {'company_id': self.company.id, 'account_id': account('salaries').id, 'function': 'selling',
             'percent': 40.0},
            {'company_id': self.company.id, 'account_id': account('depreciation').id, 'function': 'other'},
        ])
        report = self.report(GUV, YEAR, size='large', method='cost_of_sales', hide_zero=False)
        # cost of sales: materials 6,800 and 60 % of the salaries; selling: 40 % of the salaries and advertising
        # 700; administration: social security 1,000 and rent 1,600 (no mapping); other: depreciation 2,000
        expected = {'u01': 23000.0, 'u02': 9800.0, 'u03': 13200.0, 'u04': 2700.0, 'u05': 2600.0, 'u07': 2000.0,
                    'u10': 50.0, 'u12': 300.0, 'u13': 900.0, 'u14': 4750.0, 'u15': 200.0, 'u16': 4550.0}
        for key, amount in expected.items():
            with self.subTest(item=key):
                self.assertAlmostEqual(self.value(report, key), amount)
        gross = self.report(GUV, YEAR, size='medium', method='cost_of_sales', gross_result=True, hide_zero=False)
        self.assertAlmostEqual(self.value(gross, 'gross_result'), 13200.0)
        self.assertAlmostEqual(self.value(gross, 'u16'), 4550.0)

    def test_cost_function_shares_at_most_100(self):
        account = self.books['account']('salaries')
        Mapping = self.env['om.l10n.de.cost.function']
        Mapping.create({'company_id': self.company.id, 'account_id': account.id, 'function': 'selling',
                        'percent': 70.0})
        with self.assertRaises(ValidationError):
            Mapping.create({'company_id': self.company.id, 'account_id': account.id, 'function': 'other',
                            'percent': 40.0})

    def test_every_tag_has_a_line(self):
        tags = {item for kind, item in self.env[BILANZ]._de_tags().values() if kind == 'pl'}
        for method in ('nature', 'cost_of_sales'):
            for size in ('large', 'small', 'micro'):
                rows = income_rows(method, size, False)
                sources = {source for row in rows if row[0] == 'line' for source in row[4]}
                if method == 'cost_of_sales' and size != 'micro':
                    sources |= {'02', '03', '05', '06', '07', '08_1', '08_2', '08_3', '08_4', '08_5', '08_6',
                                '08_7'}
                with self.subTest(method=method, size=size):
                    self.assertFalse(tags - sources)


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGermanStatementsSkr03(GermanStatementsCase, GermanStatementsTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr03')
    def setUpClass(cls):
        super().setUpClass()


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGermanStatementsSkr04(GermanStatementsCase, GermanStatementsTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr04')
    def setUpClass(cls):
        super().setUpClass()

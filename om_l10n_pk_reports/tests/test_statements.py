from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_pk_reports.models.ifrs_pk import PakistanLayout

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
CF = 'om.ifrs.cash.flow'
# the tax year 2026 of Pakistan: 1 July 2025 to 30 June 2026
FY = {'date_preset': 'custom', 'date_from': '2025-07-01', 'date_to': '2026-06-30'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestPakistanStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    @AccountTestInvoicingCommon.setup_chart_template('pk')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        misc = cls.company_data['default_journal_misc']
        customer, vendor = cls.env['res.partner'].create([{'name': 'Lahore Mills'}, {'name': 'Karachi Traders'}])

        def entry(date, ref_text, lines):
            move = cls.env['account.move'].create({
                'move_type': 'entry', 'journal_id': misc.id, 'date': fields.Date.to_date(date), 'ref': ref_text,
                'line_ids': [Command.create({'account_id': account.id, 'debit': debit, 'credit': credit,
                                             'partner_id': partner.id if partner else False, 'name': ref_text})
                             for account, debit, credit, partner in lines],
            })
            move.action_post()
            return move

        entry('2025-07-01', 'Capital', [(cls.bank, 1000000.0, 0.0, None), (ref('l10n_pk_3110100'), 0.0, 1000000.0, None)])
        entry('2025-07-15', 'Term finance', [(cls.bank, 300000.0, 0.0, None),
                                             (ref('l10n_pk_2210100'), 0.0, 300000.0, None)])
        entry('2025-08-01', 'Building under construction', [(ref('l10n_pk_1110200'), 200000.0, 0.0, None),
                                                            (cls.bank, 0.0, 200000.0, None)])
        entry('2025-09-01', 'Sale', [(ref('l10n_pk_1220100'), 500000.0, 0.0, customer),
                                     (ref('l10n_pk_4110100'), 0.0, 500000.0, None)])
        entry('2025-09-05', 'Purchase', [(ref('l10n_pk_5110100'), 300000.0, 0.0, None),
                                         (ref('l10n_pk_2110100'), 0.0, 300000.0, vendor)])
        entry('2025-10-01', 'Advance tax', [(ref('l10n_pk_1220500'), 5000.0, 0.0, None), (cls.bank, 0.0, 5000.0, None)])
        entry('2026-06-30', 'Mark-up', [(ref('l10n_pk_6310100'), 30000.0, 0.0, None),
                                        (ref('l10n_pk_2110400'), 0.0, 30000.0, None)])
        entry('2026-06-30', 'Current portion', [(ref('l10n_pk_2210100'), 50000.0, 0.0, None),
                                                (ref('l10n_pk_2120100'), 0.0, 50000.0, None)])
        entry('2026-06-30', 'Taxation', [(ref('l10n_pk_6410100'), 20000.0, 0.0, None),
                                         (ref('l10n_pk_2160100'), 0.0, 20000.0, None)])

    def report(self, model, **extra):
        return self.env[model].om_get_report({**FY, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def test_layout_is_sound(self):
        """Each category sits on one line of each statement, each row has a label, and a company on the chart
        'pk' gets the Pakistani layout."""
        self.assertEqual(PakistanLayout.problems(), [])
        self.assertIs(self.env['om.ifrs.report']._ifrs_layout_of(self.company), PakistanLayout)

    def test_mapping_of_the_pakistani_chart(self):
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
        cases = [
            ('l10n_pk_1110100', 'ppe'), ('l10n_pk_1110200', 'cwip'), ('l10n_pk_1120200', 'intangibles'),
            ('l10n_pk_1160100', 'nc_financial'), ('l10n_pk_1180100', 'other_nc_assets'),
            ('l10n_pk_1210300', 'inventories'), ('l10n_pk_1220100', 'trade_receivables'),
            ('l10n_pk_1220200', 'prepayments'), ('l10n_pk_1220400', 'current_tax_assets'),
            ('l10n_pk_2110100', 'trade_payables'), ('l10n_pk_2110400', 'accrued_markup'),
            ('l10n_pk_2110500', 'contract_liabilities'), ('l10n_pk_2111600', 'other_payables'),
            ('l10n_pk_2120100', 'current_portion'), ('l10n_pk_2150100', 'unpaid_dividends'),
            ('l10n_pk_2160100', 'current_tax_liab'), ('l10n_pk_2210100', 'nc_borrowings'),
            ('l10n_pk_2210200', 'nc_lease'), ('l10n_pk_2230100', 'eosb'), ('l10n_pk_3110100', 'share_capital'),
            ('l10n_pk_3120100', 'other_reserves'), ('l10n_pk_3130100', 'retained_earnings'),
            ('l10n_pk_4110200', 'revenue'), ('l10n_pk_6110300', 'employee'), ('l10n_pk_6111700', 'impairment'),
            ('l10n_pk_6112700', 'cost_of_sales'), ('l10n_pk_6310100', 'finance_costs'),
            ('l10n_pk_6410100', 'income_tax'), ('l10n_pk_7110200', 'finance_income'),
            ('l10n_pk_8120100', 'depreciation'),
        ]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(self.chart.ref(template)), (category, 'chart'))
        self.assertEqual(mapping.rule(self.company.account_journal_suspense_account_id)[0],
                         ('other_receivables', 'other_payables'))
        # an account added under a head of the chart goes with its head
        added = self.env['account.account'].with_company(self.company).create({
            'code': '6310300', 'name': 'Mark-up on Running Finance', 'account_type': 'expense',
            'parent_id': self.chart.ref('l10n_pk_group_631').id})
        self.assertEqual(mapping.rule(added, '6310300'), ('finance_costs', 'chart'))
        distribution = self.chart.ref('l10n_pk_6210300')
        self.assertEqual(mapping.function(distribution, distribution.code, 'other_expenses'), 'distribution')

    def test_financial_position(self):
        report = self.report(FP)
        expected = {
            'cwip': 200000.0, 'trade_receivables': 500000.0, 'cta': 5000.0, 'cash': 1095000.0,
            'total_assets': 1800000.0, 'share_capital': 1000000.0, 'retained_earnings': 150000.0,
            'nc_borrowings': 250000.0, 'trade_payables': 300000.0, 'accrued_markup': 30000.0,
            'current_portion': 50000.0, 'ctl': 20000.0, 'total_el': 1800000.0,
        }
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)
        self.assertEqual(self.line(report, 'cta')['name'], 'Tax refunds due from the Government')
        self.assertIn('Companies Act, 2017', report['subtitle'])

    def test_profit_or_loss(self):
        report = self.report(PL)
        expected = {'revenue': 500000.0, 'finance_costs': -30000.0, 'pbt': 170000.0, 'income_tax': -20000.0,
                    'profit': 150000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_cash_flow(self):
        """The mark-up accrued and not paid is no finance cost paid, the capital work-in-progress is a capital
        expenditure, and the cash at the end is the cash of the Statement of Financial Position."""
        report = self.report(CF)
        expected = {'cf_finance_paid': 0.0, 'cf_capex': -200000.0, 'cf_borrowings': 300000.0,
                    'cf_cash_end': 1095000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_rupee_units(self):
        report = self.report(FP, amount_unit='units')
        self.assertIn('rounded to the rupee', report['subtitle'])
        unit = self.env[FP]._ifrs_unit_choice()
        self.assertIn(['units', 'In rupees'], unit['choices'])

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.om_l10n_qa_reports.models.ifrs_qa import QatarLayout

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
EQ = 'om.ifrs.equity'
MAP = 'om.ifrs.account.map'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestQatarStatements(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # the Qatari chart has no taxes: a company of its own rather than the invoicing test company with taxes
        cls.company = cls.env['res.company'].create({
            'name': 'Doha Test Trading', 'country_id': cls.env.ref('base.qa').id})
        cls.env.user.company_ids |= cls.company
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': [cls.company.id]})
        cls.env['account.chart.template'].try_loading('qa', company=cls.company, install_demo=False)
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        Journal = cls.env['account.journal']
        cls.bank = Journal.search([('company_id', '=', cls.company.id), ('type', '=', 'bank')],
                                  limit=1).default_account_id
        misc = Journal.search([('company_id', '=', cls.company.id), ('type', '=', 'general')], limit=1)
        customer, vendor = cls.env['res.partner'].create([{'name': 'Lusail Trading'}, {'name': 'Pearl Supplies'}])
        # the Qatari chart has no share capital nor legal reserve account: the company adds them and maps them
        Account = cls.env['account.account'].with_company(cls.company)
        cls.capital, cls.legal_reserve = Account.create([
            {'code': '300200', 'name': 'Share Capital', 'account_type': 'equity', 'tag_ids': [Command.clear()]},
            {'code': '300300', 'name': 'Legal Reserve', 'account_type': 'equity', 'tag_ids': [Command.clear()]},
        ])
        cls.env[MAP].create([
            {'company_id': cls.company.id, 'account_id': cls.capital.id, 'category': 'share_capital'},
            {'company_id': cls.company.id, 'account_id': cls.legal_reserve.id, 'category': 'statutory_reserve'},
        ])

        def entry(date, label, lines):
            move = cls.env['account.move'].create({
                'move_type': 'entry', 'journal_id': misc.id, 'date': fields.Date.to_date(date), 'ref': label,
                'line_ids': [Command.create({'account_id': account.id, 'debit': debit, 'credit': credit,
                                             'partner_id': partner.id if partner else False, 'name': label})
                             for account, debit, credit, partner in lines],
            })
            move.action_post()

        bank = cls.bank
        entry('2026-01-02', 'Capital', [(bank, 1000000.0, 0.0, None), (cls.capital, 0.0, 1000000.0, None)])
        entry('2026-01-10', 'Office rent deposit', [(ref('qa_account_100301'), 15000.0, 0.0, None),
                                                    (bank, 0.0, 15000.0, None)])
        entry('2026-02-01', 'Furniture', [(ref('qa_account_100604'), 200000.0, 0.0, None), (bank, 0.0, 200000.0, None)])
        entry('2026-03-01', 'Sale', [(ref('qa_account_100201'), 600000.0, 0.0, customer),
                                     (ref('qa_account_400101'), 0.0, 600000.0, None)])
        entry('2026-03-05', 'Purchase', [(ref('qa_account_500101'), 250000.0, 0.0, None),
                                         (ref('qa_account_200102'), 0.0, 250000.0, vendor)])
        entry('2026-06-30', 'Salaries', [(ref('qa_account_500301'), 80000.0, 0.0, None), (bank, 0.0, 80000.0, None)])
        entry('2026-07-31', 'Vehicle expenses', [(ref('qa_account_500802'), 5000.0, 0.0, None),
                                                 (bank, 0.0, 5000.0, None)])
        entry('2026-08-31', 'Bank charges', [(ref('qa_account_500602'), 1000.0, 0.0, None),
                                             (ref('qa_account_500603'), 4000.0, 0.0, None),
                                             (bank, 0.0, 5000.0, None)])
        entry('2026-12-31', 'End of service', [(ref('qa_account_500202'), 10000.0, 0.0, None),
                                               (ref('qa_account_200503'), 0.0, 10000.0, None)])
        entry('2026-12-31', 'Depreciation', [(ref('qa_account_500804'), 20000.0, 0.0, None),
                                             (ref('qa_account_100606'), 0.0, 20000.0, None)])
        entry('2026-12-31', 'Income tax', [(ref('qa_account_500651'), 23000.0, 0.0, None),
                                           (ref('qa_account_200504'), 0.0, 23000.0, None)])
        entry('2026-12-31', 'Legal reserve', [(ref('qa_account_300100'), 20000.0, 0.0, None),
                                              (cls.legal_reserve, 0.0, 20000.0, None)])

    def report(self, model, **extra):
        return self.env[model].om_get_report({**FY, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def assertLines(self, report, expected):
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_layout_and_mapping(self):
        """The layout is sound, a company on the chart 'qa' gets it, and the accounts of the chart go to their
        lines: the end of service provision as employees' end of service benefits, the income tax provision as
        current tax, the vehicle expenses (typed as depreciation in the chart) as other expenses, loan charges as
        finance costs and bank charges as other expenses."""
        self.assertEqual(QatarLayout.problems(), [])
        self.assertIs(self.env[FP]._ifrs_layout_of(self.company), QatarLayout)
        mapping = self.env[FP]._ifrs_mapping_of(self.company)
        cases = [
            ('100103', 'cash'), ('100107', 'other_receivables'), ('100302', 'c_financial'),
            ('100403', 'prepayments'), ('100505', 'inventories'), ('100606', 'ppe'), ('100701', 'intangibles'),
            ('100802', 'rou_assets'), ('100201', 'trade_receivables'), ('200102', 'trade_payables'),
            ('200103', 'other_payables'), ('200303', 'other_payables'), ('200401', 'contract_liabilities'),
            ('200503', 'eosb'), ('200504', 'current_tax_liab'), ('300100', 'retained_earnings'),
            ('400104', 'revenue'), ('400301', 'other_income'), ('500102', 'cost_of_sales'),
            ('500202', 'employee'), ('500203', 'other_expenses'), ('500602', 'other_expenses'),
            ('500603', 'finance_costs'), ('500651', 'income_tax'), ('500802', 'other_expenses'),
            ('500851', 'depreciation'), ('500904', 'impairment'),
        ]
        for code, category in cases:
            with self.subTest(code=code):
                self.assertEqual(mapping.rule(self.chart.ref('qa_account_%s' % code)), (category, 'chart'))
        for code in ('100102', '100106', '200901', '200905'):
            with self.subTest(code=code):
                self.assertEqual(mapping.rule(self.chart.ref('qa_account_%s' % code))[0],
                                 ('other_receivables', 'other_payables'))
        advertising = self.chart.ref('qa_account_500701')
        self.assertEqual(mapping.function(advertising, advertising.code, 'other_expenses'), 'distribution')

    def test_accounts_added_to_the_chart(self):
        """An account added under a group of the chart, or with the code of a group, goes where the group goes;
        any other one is listed as unmapped."""
        Account = self.env['account.account'].with_company(self.company)
        under_group, accumulated, interest, tax, sundry = Account.create([
            {'code': '777001', 'name': 'Murabaha Profit Charges', 'account_type': 'expense',
             'parent_id': self.chart.ref('qa_group_25').id, 'tag_ids': [Command.clear()]},
            {'code': '100608', 'name': 'Accumulated Depreciation - Vehicles', 'account_type': 'asset_fixed',
             'tag_ids': [Command.clear()]},
            {'code': '500610', 'name': 'Overdraft Interest', 'account_type': 'expense', 'tag_ids': [Command.clear()]},
            {'code': '500660', 'name': 'Withholding Tax Borne', 'account_type': 'expense',
             'tag_ids': [Command.clear()]},
            {'code': '890020', 'name': 'Sundry Assets', 'account_type': 'asset_fixed', 'tag_ids': [Command.clear()]},
        ])
        mapping = self.env[FP]._ifrs_mapping_of(self.company)
        self.assertEqual(mapping.rule(under_group, '777001'), ('finance_costs', 'chart'))
        self.assertEqual(mapping.rule(accumulated, '100608'), ('ppe', 'chart'))
        self.assertEqual(mapping.rule(interest, '500610'), ('finance_costs', 'chart'))
        self.assertEqual(mapping.rule(tax, '500660'), ('income_tax', 'chart'))
        self.assertEqual(mapping.rule(sundry, '890020'), ('ppe', 'type'))
        self.assertEqual(self.env[MAP]._om_ifrs_unmapped_accounts(self.company), sundry)

    def test_statements(self):
        position = self.report(FP)
        self.assertLines(position, {
            'ppe': 180000.0, 'trade_receivables': 600000.0, 'c_financial': 15000.0, 'cash': 695000.0,
            'total_assets': 1490000.0, 'share_capital': 1000000.0, 'statutory_reserve': 20000.0,
            'retained_earnings': 187000.0, 'total_equity': 1207000.0, 'eosb': 10000.0, 'trade_payables': 250000.0,
            'ctl': 23000.0, 'total_el': 1490000.0,
        })
        self.assertEqual(self.line(position, 'statutory_reserve')['name'], 'Legal reserve')
        profit = self.report(PL, expense_method='nature')
        self.assertLines(profit, {
            'revenue': 600000.0, 'cost_of_sales': -250000.0, 'employee': -90000.0, 'depreciation': -20000.0,
            'other_expenses': -6000.0, 'operating_profit': 234000.0, 'finance_costs': -4000.0, 'pbt': 230000.0,
            'income_tax': -23000.0, 'profit': 207000.0,
        })
        equity = self.report(EQ)
        transfers = self.line(equity, 'transfers_1')['values']
        self.assertAlmostEqual(transfers['statutory_reserve'], 20000.0)
        self.assertAlmostEqual(transfers['retained_earnings'], -20000.0)

    def test_labels(self):
        """The amounts in riyals and dirhams, the Qatari wording first for the Arabic of the statements."""
        choices = dict(self.env[FP]._ifrs_unit_choice()['choices'])
        self.assertEqual(choices['decimals'], 'With dirhams')
        self.assertEqual(choices['units'], 'In riyals')
        self.assertEqual(self.env[FP]._ifrs_label_modules()[0], 'om_l10n_qa_reports')
        self.assertEqual(self.env[FP]._ifrs_translate('Legal reserve', 'ar_001'), 'الاحتياطي القانوني')

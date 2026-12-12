from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ke_reports.models.ifrs_ke import KenyaLayout

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestKenyaStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ke')
    @AccountTestInvoicingCommon.setup_chart_template('ke')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        misc = cls.company_data['default_journal_misc']
        customer = cls.env['res.partner'].create({'name': 'Nyeri Coffee Ltd'})

        def entry(date, label, lines):
            move = cls.env['account.move'].create({
                'move_type': 'entry', 'journal_id': misc.id, 'date': fields.Date.to_date(date), 'ref': label,
                'line_ids': [Command.create({'account_id': account.id, 'debit': debit, 'credit': credit,
                                             'partner_id': partner.id if partner else False, 'name': label})
                             for account, debit, credit, partner in lines],
            })
            move.action_post()

        entry('2026-01-02', 'Capital', [(cls.bank, 1000000.0, 0.0, None), (ref('ke3000'), 0.0, 1000000.0, None)])
        entry('2026-02-01', 'Vehicle', [(ref('ke0050'), 400000.0, 0.0, None), (cls.bank, 0.0, 400000.0, None)])
        entry('2026-03-01', 'Sale', [(ref('ke1100'), 580000.0, 0.0, customer), (ref('ke4001'), 0.0, 500000.0, None),
                                     (ref('ke2201'), 0.0, 80000.0, None)])
        entry('2026-04-01', 'VAT withheld', [(ref('ke1120'), 10000.0, 0.0, None),
                                             (ref('ke1100'), 0.0, 10000.0, customer)])
        entry('2026-12-31', 'Corporation tax', [(ref('ke5143'), 150000.0, 0.0, None),
                                                (ref('ke2240'), 0.0, 150000.0, None)])

    def report(self, model, **extra):
        return self.env[model].om_get_report({**FY, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def test_layout_and_mapping(self):
        """The layout is sound, a company on the chart 'ke' gets it, and the accounts of the chart go to their
        lines: the VAT and withholding balances with KRA are other receivables and payables, the corporation tax
        the current tax."""
        self.assertEqual(KenyaLayout.problems(), [])
        self.assertIs(self.env['om.ifrs.report']._ifrs_layout_of(self.company), KenyaLayout)
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
        cases = [('ke0010', 'intangibles'), ('ke0050', 'ppe'), ('ke1003', 'inventories'),
                 ('ke1100', 'trade_receivables'), ('ke1120', 'other_receivables'), ('ke2201', 'other_payables'),
                 ('ke2203', 'other_payables'), ('ke2240', 'current_tax_liab'), ('ke2300', 'nc_borrowings'),
                 ('ke3020', 'other_reserves'), ('ke4005', 'finance_income'), ('ke5109', 'employee'),
                 ('ke5137', 'finance_costs'), ('ke5143', 'income_tax'), ('ke5205', 'depreciation')]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(self.chart.ref(template)), (category, 'chart'))
        marketing = self.chart.ref('ke5101')
        self.assertEqual(mapping.function(marketing, marketing.code, 'other_expenses'), 'distribution')

    def test_statements(self):
        report = self.report(FP)
        expected = {'ppe': 400000.0, 'trade_receivables': 570000.0, 'other_receivables': 10000.0,
                    'cash': 600000.0, 'total_assets': 1580000.0, 'share_capital': 1000000.0,
                    'retained_earnings': 350000.0, 'other_payables': 80000.0, 'ctl': 150000.0,
                    'total_el': 1580000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)
        self.assertEqual(self.line(report, 'ctl')['name'], 'Current income tax (corporation tax) payable')
        self.assertIn('Companies Act, 2015', report['subtitle'])
        profit = self.report(PL)
        self.assertAlmostEqual(self.line(profit, 'income_tax')['values']['n'], -150000.0)
        self.assertAlmostEqual(self.line(profit, 'profit')['values']['n'], 350000.0)
        self.assertIn('rounded to the shilling', self.report(FP, amount_unit='units')['subtitle'])

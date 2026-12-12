from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_cl_reports.models.ifrs_cl import ChileLayout

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestChileReports(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        misc = cls.company_data['default_journal_misc']
        customer = cls.env['res.partner'].create({'name': 'Viña Sur SpA'})

        def entry(date, label, lines):
            move = cls.env['account.move'].create({
                'move_type': 'entry', 'journal_id': misc.id, 'date': fields.Date.to_date(date), 'ref': label,
                'line_ids': [Command.create({'account_id': account.id, 'debit': debit, 'credit': credit,
                                             'partner_id': partner.id if partner else False, 'name': label})
                             for account, debit, credit, partner in lines],
            })
            move.action_post()

        # 2025: capital and a profit of 100,000 (brought forward)
        entry('2025-01-02', 'Capital', [(cls.bank, 1000000.0, 0.0, None),
                                        (ref('account_230110'), 0.0, 1000000.0, None)])
        entry('2025-06-01', 'Venta 2025', [(cls.bank, 100000.0, 0.0, None),
                                           (ref('account_310115'), 0.0, 100000.0, None)])
        # 2026
        entry('2026-02-01', 'Vehículo', [(ref('account_121130'), 400000.0, 0.0, None),
                                         (cls.bank, 0.0, 400000.0, None)])
        entry('2026-03-01', 'Venta', [(ref('account_110310'), 595000.0, 0.0, customer),
                                      (ref('account_310115'), 0.0, 500000.0, None),
                                      (ref('account_210710'), 0.0, 95000.0, None)])
        entry('2026-04-01', 'Arriendo', [(ref('account_410140'), 200000.0, 0.0, None),
                                         (cls.bank, 0.0, 200000.0, None)])
        entry('2026-12-31', 'Impuesto renta', [(ref('account_410210'), 75000.0, 0.0, None),
                                               (ref('account_210750'), 0.0, 75000.0, None)])

    def lines(self, **extra):
        report = self.env['om.l10n.cl.balance8'].om_get_report({**FY, **extra})
        return report

    def test_balance8(self):
        """Sums with the opening balance, balances, inventory and result; the profit of the period balances the
        inventory and result pairs, so each pair adds up to the same total."""
        report = self.lines()
        by_id = {line['id']: line['values'] for line in report['lines']}
        bank = by_id['account-%s' % self.bank.id]
        # opening 1,100,000 debit + no debit in the year; credits 600,000
        self.assertEqual((bank['sum_debit'], bank['sum_credit'], bank['debtor'], bank['asset']),
                         (1100000.0, 600000.0, 500000.0, 500000.0))
        sales = by_id['account-%s' % self.chart.ref('account_310115').id]
        self.assertEqual((sales['sum_credit'], sales['creditor'], sales['gain'], sales['liability']),
                         (500000.0, 500000.0, 500000.0, 0.0))
        self.assertEqual(by_id['undistributed']['liability'], 100000.0)
        result = by_id['result']
        self.assertEqual((result['loss'], result['liability']), (225000.0, 225000.0))
        total = report['total']['values']
        self.assertEqual(total['sum_debit'], total['sum_credit'])
        self.assertEqual(total['debtor'], total['creditor'])
        self.assertEqual((total['asset'], total['liability']), (1495000.0, 1495000.0))
        self.assertEqual((total['loss'], total['gain']), (500000.0, 500000.0))
        report = self.lines(date_from='2026-01-01', date_to='2026-06-30')
        result = next(line for line in report['lines'] if line['id'] == 'result')['values']
        self.assertEqual(result['loss'], 300000.0)

    def test_ifrs_layout(self):
        """A company on the chart 'cl' gets the Chilean layout; the VAT debit and the first category tax are
        current tax liabilities, the VAT credit a current tax asset."""
        self.assertEqual(ChileLayout.problems(), [])
        self.assertIs(self.env['om.ifrs.report']._ifrs_layout_of(self.company), ChileLayout)
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
        cases = [('account_110310', 'trade_receivables'), ('account_110710', 'current_tax_assets'),
                 ('account_110610', 'inventories'), ('account_121130', 'ppe'), ('account_130110', 'intangibles'),
                 ('account_210210', 'trade_payables'), ('account_210710', 'current_tax_liab'),
                 ('account_210740', 'other_payables'), ('account_230110', 'share_capital'),
                 ('account_230250', 'statutory_reserve'), ('account_310115', 'revenue'),
                 ('account_320235', 'finance_income'), ('account_410110', 'employee'),
                 ('account_410190', 'finance_costs'), ('account_410210', 'income_tax'),
                 ('account_420120', 'depreciation'), ('account_410235', 'cost_of_sales')]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(self.chart.ref(template)), (category, 'chart'))
        report = self.env[FP].om_get_report(FY)
        line = {line['id']: line for line in report['lines']}
        self.assertAlmostEqual(line['l-ctl']['values']['n'], 170000.0)
        self.assertAlmostEqual(line['l-ppe']['values']['n'], 400000.0)
        self.assertAlmostEqual(line['l-total_assets']['values']['n'], line['l-total_el']['values']['n'])
        self.assertIn('Chile', report['subtitle'])
        profit = {line['id']: line for line in self.env[PL].om_get_report(FY)['lines']}
        self.assertAlmostEqual(profit['l-profit']['values']['n'], 225000.0)

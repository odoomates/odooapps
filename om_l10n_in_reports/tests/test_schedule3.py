from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_in_reports.models.report_in import OmL10nInMapping
from odoo.addons.om_l10n_in_reports.models.schedule3 import (
    BALANCE_SHEETS, BS_CATEGORIES, CASH_FLOW, CATEGORY_LABELS, PROFIT_LOSS, TRADE_PAYABLES,
)
from odoo.addons.om_l10n_in_reports.tests.common import indian_books

BS = 'om.l10n.in.balance.sheet'
PL = 'om.l10n.in.profit.loss'
CF = 'om.l10n.in.cash.flow'
AR = 'om.l10n.in.ageing.receivable'
AP = 'om.l10n.in.ageing.payable'
FY = {'date_preset': 'custom', 'date_from': '2025-04-01', 'date_to': '2026-03-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestScheduleIII(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    @AccountTestInvoicingCommon.setup_chart_template('in')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.books = indian_books(cls.env, cls.company)

    def report(self, model, options=FY, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def items(self, action):
        return self.env['account.move.line'].search(action['domain'])

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_every_category_has_a_line_in_both_divisions(self):
        """No balance sheet category falls between two lines: each sits on exactly one line of each Division and
        of the cash flow statement (cash apart)."""
        fine = [category for category in BS_CATEGORIES if category not in TRADE_PAYABLES]
        fine += ['tp_msme', 'tp_other', 'nc_tp_msme', 'nc_tp_other']
        cash_flow = [category for row in CASH_FLOW if row[0] == 'line' and row[4][0] in ('bs', 'taxes', 'capex')
                     for category in row[4][1] if category in fine]
        for division, rows in BALANCE_SHEETS.items():
            placed = [category for row in rows if row[0] == 'line' for category in row[4]]
            with self.subTest(division=division):
                self.assertCountEqual(placed, fine)
        self.assertCountEqual(cash_flow + ['cash'], fine)
        for division, rows in PROFIT_LOSS.items():
            placed = {category for row in rows if row[0] == 'line' for category in row[4][0]}
            with self.subTest(division=division):
                self.assertEqual(placed, set(CATEGORY_LABELS) - set(BS_CATEGORIES))

    def test_mapping_of_the_indian_chart(self):
        mapping = OmL10nInMapping(self.env, self.company)
        chart = self.env['account.chart.template'].with_company(self.company)
        cases = [
            ('p1111', 'share_capital'), ('p1112', 'other_equity'), ('p11222', 'st_borrowings'),
            ('p11211', 'trade_payables'), ('p11232', 'other_current_liab'), ('p300013', 'st_provisions'),
            ('p1013', 'ppe'), ('p1018', 'other_nc_assets'), ('p10031', 'inventories'),
            ('p10040', 'trade_receivables'), ('p10051', 'c_advances'), ('p10058', 'current_tax_assets'),
            ('p20011', 'revenue'), ('p2010', 'interest_income'), ('p2122', 'purchases_stock'),
            ('p2123', 'inventory_change'), ('p2101', 'employee'), ('p213300', 'depreciation'),
            ('p2102', 'other_expenses'),
        ]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(chart.ref(template)), (category, 'chart'))
        self.assertEqual(mapping.rule(self.company.account_journal_suspense_account_id)[0],
                         ('other_current_assets', 'other_current_liab'))

    def test_mapping_by_hand_by_tag_parent_prefix_and_type(self):
        Account = self.env['account.account'].with_company(self.company)
        tagged_account = Account.create({'code': '777001', 'name': 'Bonds', 'account_type': 'liability_non_current',
                                         'tag_ids': [Command.set(self.env.ref(
                                             'l10n_in.account_tag_long_term_borrowings').ids)]})
        prefixed = Account.create({'code': '880010', 'name': 'Fixed deposit', 'account_type': 'asset_current',
                                   'tag_ids': [Command.clear()]})
        plain = Account.create({'code': '890020', 'name': 'Sundry', 'account_type': 'asset_current',
                               'tag_ids': [Command.clear()]})
        self.env['om.l10n.in.account.map'].create({'company_id': self.company.id, 'code_prefix': '8800',
                                                   'category': 'other_bank_balances'})
        mapping = OmL10nInMapping(self.env, self.company)
        self.assertEqual(mapping.rule(tagged_account, '777001'), ('lt_borrowings', 'chart'))
        self.assertEqual(mapping.rule(prefixed, '880010'), ('other_bank_balances', 'map'))
        self.assertEqual(mapping.rule(plain, '890020'), (('other_current_assets', 'other_current_liab'), 'type'))
        self.assertEqual(mapping.rule(self.books['interest'], '610100'), ('finance', 'map'))

    def test_mapping_refuses_a_line_of_the_other_statement(self):
        with self.assertRaises(ValidationError):
            self.env['om.l10n.in.account.map'].create({
                'company_id': self.company.id, 'account_id': self.books['accumulated'].id, 'category': 'revenue'})
        with self.assertRaises(ValidationError):
            self.env['om.l10n.in.account.map'].create({'company_id': self.company.id, 'category': 'ppe'})

    def test_unmapped_accounts_check(self):
        report = self.report(BS)
        self.assertIn('Accumulated Depreciation - Equipment', report['notice'])
        unmapped = self.env['om.l10n.in.account.map']._om_in_unmapped_accounts(self.company)
        # the accumulated depreciation, and the copies of accounts of the test setup, have nothing but their type
        self.assertIn(self.books['accumulated'], unmapped)
        self.assertFalse(unmapped.filtered(lambda account: account.get_external_id()[account.id]))
        self.env['om.l10n.in.account.map'].with_company(self.company).action_add_unmapped()
        row = self.env['om.l10n.in.account.map'].search([('account_id', '=', self.books['accumulated'].id)])
        self.assertEqual(row.category, 'ppe')
        self.assertFalse(self.env['om.l10n.in.account.map']._om_in_unmapped_accounts(self.company))
        self.assertNotIn('Accumulated Depreciation', self.report(BS)['notice'])

    # ------------------------------------------------------------------
    # Balance sheet
    # ------------------------------------------------------------------

    def test_balance_sheet_balances(self):
        for division in ('div1', 'div2'):
            report = self.report(BS, division=division)
            assets, liabilities = self.line(report, 'total_assets'), self.line(report, 'total_liabilities')
            for column, amount in (('n', 2510000.0), ('n1', 1660000.0)):
                with self.subTest(division=division, column=column):
                    self.assertAlmostEqual(assets['values'][column], amount)
                    self.assertAlmostEqual(liabilities['values'][column], amount)
            self.assertNotIn('differ', report['notice'])

    def test_balance_sheet_lines(self):
        report = self.report(BS, division='div1')
        expected = {
            'share_capital': (1000000.0, 1000000.0), 'reserves': (515000.0, 160000.0),
            'st_borrowings': (800000.0, 500000.0), 'tp_msme': (80000.0, 0.0), 'tp_other': (50000.0, 0.0),
            'other_cl': (25000.0, 0.0), 'st_provisions': (40000.0, 0.0), 'ppe': (270000.0, 0.0),
            'inventories': (50000.0, 0.0), 'trade_receivables': (450000.0, 40000.0), 'cash': (1730000.0, 1620000.0),
            'st_loans': (10000.0, 0.0),
        }
        for key, (current, previous) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertAlmostEqual(line['values']['n'], current)
                self.assertAlmostEqual(line['values']['n1'], previous)
        report = self.report(BS, division='div2')
        self.assertAlmostEqual(self.line(report, 'ctl')['values']['n'], 40000.0)
        self.assertAlmostEqual(self.line(report, 'other_ca')['values']['n'], 10000.0)

    def test_balances_on_their_side(self):
        """A customer who paid in advance is a liability, a vendor paid in advance an asset, a bank account in
        overdraft a borrowing."""
        report = self.report(BS)
        customer_c, vendor_w = self.books['partners'][2], self.books['partners'][7]
        advances_received = self.items(self.env[BS].om_open_line(report['options'], 'l-other_cl'))
        self.assertEqual(advances_received.partner_id, customer_c)
        advances_paid = self.items(self.env[BS].om_open_line(report['options'], 'l-st_loans'))
        self.assertEqual(advances_paid.partner_id, vendor_w)
        borrowings = self.items(self.env[BS].om_open_line(report['options'], 'l-st_borrowings'))
        self.assertIn(self.books['second_bank'], borrowings.account_id)
        msme = self.items(self.env[BS].om_open_line(report['options'], 'l-tp_msme'))
        self.assertEqual(msme.partner_id, self.books['partners'][4])

    def test_amounts_in_lakhs(self):
        report = self.report(BS, amount_unit='lakhs')
        self.assertEqual(self.line(report, 'total_assets')['values']['n'], 25.1)
        self.assertEqual(self.line(report, 'reserves')['values']['n'], 5.15)
        column = next(column for column in report['columns'] if column['key'] == 'n')
        self.assertEqual((column['type'], column['digits']), ('float', 2))
        self.assertIn('lakhs', report['subtitle'])
        self.assertEqual(self.line(self.report(BS, amount_unit='crores'), 'total_assets')['values']['n'], 0.25)

    # ------------------------------------------------------------------
    # Statement of profit and loss
    # ------------------------------------------------------------------

    def test_profit_and_loss(self):
        report = self.report(PL)
        expected = {
            'revenue': (710000.0, 200000.0), 'other_income': (5000.0, 0.0), 'total_income': (715000.0, 200000.0),
            'purchases_stock': (200000.0, 80000.0), 'inventory_change': (-50000.0, 0.0),
            'employee': (60000.0, 0.0), 'finance': (30000.0, 0.0), 'depreciation': (30000.0, 0.0),
            'other_expenses': (50000.0, 0.0), 'total_expenses': (320000.0, 80000.0), 'pbt': (395000.0, 120000.0),
            'current_tax': (40000.0, 0.0), 'profit': (355000.0, 120000.0),
        }
        for key, (current, previous) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertAlmostEqual(line['values']['n'], current)
                self.assertAlmostEqual(line['values']['n1'], previous)
        self.assertFalse(self.line(report, 'eps_basic')['values'].get('n'))

    def test_profit_ties_to_the_balance_sheet(self):
        """The result of the statement is the surplus of the period in the reserves of the Balance Sheet, and
        the change of the reserves over the year."""
        for division, result in (('div1', 'profit'), ('div2', 'tci')):
            pl = self.line(self.report(PL, division=division), result)['values']
            options = self.env[BS]._om_normalize_options({**FY, 'division': division})
            data = self.env[BS]._om_prepare(options)._om_compute(options)
            surplus = data['periods'][0]['parts']['reserves' if division == 'div1' else 'other_equity'][
                'earnings-current']['amount']
            reserves = data['values']['reserves' if division == 'div1' else 'other_equity']
            with self.subTest(division=division):
                self.assertAlmostEqual(pl['n'], surplus)
                self.assertAlmostEqual(pl['n'], reserves['n'] - reserves['n1'])

    def test_note_numbers(self):
        bs = self.report(BS, first_note=3)
        self.assertEqual(self.line(bs, 'share_capital')['values']['note'], '3')
        self.assertEqual(self.line(bs, 'st_loans')['values']['note'], '14')
        self.assertNotIn('note', self.line(bs, 'total_assets')['values'])
        pl = self.report(PL, first_note=3)
        self.assertEqual(self.line(pl, 'revenue')['values']['note'], '15')

    def test_line_opens_its_journal_items(self):
        report = self.report(PL)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 710000.0)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-revenue', 'n1'))
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 200000.0)
        lines = self.items(self.env[PL].om_open_cell(report['options'], 'l-finance', 'n'))
        self.assertEqual(lines.account_id, self.books['interest'])

    # ------------------------------------------------------------------
    # Ageing schedules
    # ------------------------------------------------------------------

    def test_receivables_ageing(self):
        report = self.report(AR)
        good = self.line(report, 'd0-und_good')['values']
        self.assertEqual((good['not_due'], good['6m_1y'], good['gt_3y'], good['total']),
                         (60000.0, 200000.0, 40000.0, 300000.0))
        self.assertAlmostEqual(self.line(report, 'd0-dis_doubtful')['values']['6m_1y'], 150000.0)
        previous = self.line(report, 'd1-und_good')['values']
        self.assertEqual((previous['2_3y'], previous['total']), (40000.0, 40000.0))
        report = self.report(AR, division='div2')
        self.assertAlmostEqual(self.line(report, 'd0-dis_impaired')['values']['total'], 150000.0)
        action = self.env[AR].om_open_cell(report['options'], 'l-d0-und_good', 'gt_3y')
        self.assertEqual(self.items(action).move_id, self.books['old_invoice'])

    def test_payables_ageing(self):
        report = self.report(AP)
        self.assertAlmostEqual(self.line(report, 'd0-msme')['values']['lt_1y'], 80000.0)
        self.assertAlmostEqual(self.line(report, 'd0-dis_others')['values']['lt_1y'], 50000.0)
        self.assertAlmostEqual(self.line(report, 'd0-others')['values']['total'], 0.0)

    def test_ageing_ties_to_the_balance_sheet(self):
        bs = self.report(BS)
        receivables = self.report(AR)
        payables = self.report(AP)
        for index, column in ((0, 'n'), (1, 'n1')):
            with self.subTest(column=column):
                self.assertAlmostEqual(self.line(receivables, 'd%s-total' % index)['values']['total'],
                                       self.line(bs, 'trade_receivables')['values'][column])
                self.assertAlmostEqual(self.line(payables, 'd%s-total' % index)['values']['total'],
                                       self.line(bs, 'tp_msme')['values'][column]
                                       + self.line(bs, 'tp_other')['values'][column])
                self.assertAlmostEqual(
                    self.line(payables, 'd%s-msme' % index)['values']['total']
                    + self.line(payables, 'd%s-dis_msme' % index)['values']['total'],
                    self.line(bs, 'tp_msme')['values'][column])

    # ------------------------------------------------------------------
    # Cash flow
    # ------------------------------------------------------------------

    def test_cash_flow(self):
        report = self.report(CF)
        expected = {
            'cf_pbt': 395000.0, 'cf_before_wc': 450000.0, 'cf_receivables': -410000.0, 'cf_generated': 135000.0,
            'cf_taxes': 0.0, 'cf_net_operating': 135000.0, 'cf_capex': -300000.0, 'cf_net_investing': -295000.0,
            'cf_borrowings': 300000.0, 'cf_net_financing': 270000.0, 'cf_net_change': 110000.0,
            'cf_cash_start': 1620000.0, 'cf_cash_end': 1730000.0,
        }
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_cash_flow_ties_to_the_cash_movement(self):
        """The net change of the statement is the change of the cash and cash equivalents of the Balance Sheet,
        in both years and both Divisions."""
        bs = self.report(BS)
        for division in ('div1', 'div2'):
            report = self.report(CF, division=division)
            with self.subTest(division=division):
                self.assertAlmostEqual(self.line(report, 'cf_cash_end')['values']['n'],
                                       self.line(bs, 'cash')['values']['n'])
                self.assertAlmostEqual(self.line(report, 'cf_net_change')['values']['n'],
                                       self.line(bs, 'cash')['values']['n'] - self.line(bs, 'cash')['values']['n1'])
                self.assertAlmostEqual(self.line(report, 'cf_cash_end')['values']['n1'],
                                       self.line(bs, 'cash')['values']['n1'])
                self.assertNotIn('differs', report['notice'])
        cash = self.env['account.move.line'].search([
            ('account_id', '=', self.books['bank'].id), ('parent_state', '=', 'posted'),
            ('date', '>=', '2025-04-01'), ('date', '<=', '2026-03-31')])
        self.assertAlmostEqual(sum(cash.mapped('balance')), self.line(report, 'cf_net_change')['values']['n'])

    # ------------------------------------------------------------------
    # Companies and export
    # ------------------------------------------------------------------

    def test_company_without_indian_books(self):
        other = self.env['res.company'].create({'name': 'Other Co', 'country_id': self.env.ref('base.us').id})
        self.env.user.company_ids |= other
        self.env['account.chart.template'].try_loading('generic_coa', other, install_demo=False)
        env = self.env(context={**self.env.context, 'allowed_company_ids': [other.id]})
        report = env[BS].om_get_report(FY)
        self.assertIn('Other Co', report['notice'])
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, other.id]})
        report = env[BS].om_get_report(FY)
        self.assertIn('Left out', report['notice'])
        self.assertAlmostEqual(self.line(report, 'total_assets')['values']['n'], 2510000.0)

    def test_export(self):
        for model in (BS, PL, CF, AR, AP):
            with self.subTest(model=model):
                options = {**FY, 'amount_unit': 'lakhs'}
                export = self.env[model].om_export_data(options, expand_all=True)
                self.assertTrue(export['lines'])
                self.assertIn('lakhs', export['note'])
                html = self.env['ir.actions.report']._render_qweb_html(
                    'om_report_engine.action_report_dynamic', None,
                    data={'params': {'model': model, 'format': 'pdf', 'options': options, 'expand_all': True}})[0]
                self.assertIn(export['title'], html.decode())

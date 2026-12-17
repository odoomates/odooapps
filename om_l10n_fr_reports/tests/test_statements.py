from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_fr_reports.models.pcg import ASSET_LINES, bilan_target, income_target
from odoo.addons.om_l10n_fr_reports.models.pcg import CA3 as ROWS
from odoo.addons.om_l10n_fr_reports.tests.common import french_books

BILAN = 'om.l10n.fr.bilan'
INCOME = 'om.l10n.fr.income.statement'
CA3 = 'om.l10n.fr.ca3'
YEAR = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}
MARCH = {'date_preset': 'custom', 'date_from': '2026-03-01', 'date_to': '2026-03-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestFrenchStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('fr')
    @AccountTestInvoicingCommon.setup_chart_template('fr_comp')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly')
        cls.company = cls.company_data['company']
        cls.books = french_books(cls.env, cls.company, 2026)

    def report(self, model, options=YEAR, **extra):
        return self.env[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_mapping_of_the_classes(self):
        cases = [
            ('101300', -1, 'capital', 'amount'), ('109000', 1, 'capital_uncalled', 'gross'),
            ('106100', -1, 'legal_reserve', 'amount'), ('110000', -1, 'retained', 'amount'),
            ('120000', -1, 'result', 'amount'), ('151100', -1, 'provisions_risks', 'amount'),
            ('164000', -1, 'bank_debts', 'amount'), ('215400', 1, 'plant', 'gross'),
            ('281500', -1, 'plant', 'depreciation'), ('201100', 1, 'start_up', 'gross'),
            ('261000', 1, 'participations', 'gross'), ('310000', 1, 'raw_materials', 'gross'),
            ('370000', 1, 'merchandise', 'gross'), ('397000', -1, 'merchandise', 'depreciation'),
            ('486000', 1, 'prepaid', 'gross'), ('487000', -1, 'deferred_income', 'amount'),
            ('503100', 1, 'securities', 'gross'), ('530000', 1, 'cash', 'gross'),
        ]
        for code, balance, line, column in cases:
            with self.subTest(code=code):
                self.assertEqual(bilan_target(code, balance)[:2], (line, column))
        self.assertFalse(bilan_target('999999', 1)[2], "an account out of the chart is reported as such")

    def test_mixed_accounts_change_side_with_their_balance(self):
        cases = [
            ('512001', 1, 'cash'), ('512001', -1, 'bank_debts'),
            ('411100', 1, 'trade_receivables'), ('411100', -1, 'other_debts'),
            ('401100', -1, 'trade_payables'), ('401100', 1, 'other_receivables'),
            ('445660', 1, 'other_receivables'), ('445710', -1, 'tax_social'),
            ('421000', -1, 'tax_social'), ('467000', 1, 'other_receivables'), ('467000', -1, 'other_debts'),
        ]
        for code, balance, line in cases:
            with self.subTest(code=code, balance=balance):
                self.assertEqual(bilan_target(code, balance)[0], line)

    def test_mapping_of_income_and_expenses(self):
        cases = [
            ('707000', 'sales_goods'), ('701000', 'sales_products'), ('706000', 'sales_services'),
            ('713310', 'stored_production'), ('740000', 'operating_grants'), ('781100', 'operating_reversals'),
            ('607000', 'purchases_goods'), ('603700', 'stock_change_goods'), ('601000', 'purchases_materials'),
            ('606100', 'external_charges'), ('613200', 'external_charges'), ('635100', 'taxes'),
            ('641100', 'wages'), ('645100', 'social_charges'), ('681120', 'depreciation_fixed'),
            ('681500', 'operating_provisions'), ('658000', 'other_expenses'), ('761100', 'fin_participations'),
            ('766000', 'fin_exchange_gains'), ('661160', 'fin_interest_expense'), ('686500', 'fin_allowances'),
            ('778000', 'exc_capital'), ('678000', 'exc_capital_expense'), ('787500', 'exc_reversals'),
            ('691000', 'profit_sharing'), ('695100', 'income_tax'),
        ]
        for code, line in cases:
            with self.subTest(code=code):
                self.assertEqual(income_target(code), (line, True))
        # the fiscal years from 2025 (ANC regulation 2022-06): disposals and grants released are operating items,
        # no expense transfers, the exceptional items on one line each
        cases_2025 = [
            ('757000', 'other_income'), ('775000', 'other_income'), ('657000', 'other_expenses'),
            ('675000', 'other_expenses'), ('747000', 'operating_grants'), ('777000', 'operating_grants'),
            ('778000', 'exc_income'), ('771000', 'exc_income'), ('787250', 'exc_income'), ('678000', 'exc_expense'),
            ('687250', 'exc_expense'), ('781100', 'operating_reversals_2025'), ('791000', 'other_income'),
            ('786500', 'fin_reversals_2025'), ('707000', 'sales_goods'), ('695100', 'income_tax'),
        ]
        for code, line in cases_2025:
            with self.subTest(code=code, layout='2025'):
                self.assertEqual(income_target(code, '2025'), (line, True))

    # ------------------------------------------------------------------
    # Bilan
    # ------------------------------------------------------------------

    def test_bilan_balances(self):
        report = self.report(BILAN)
        assets, liabilities = self.line(report, 'total_assets'), self.line(report, 'total_liabilities')
        for column, amount in (('net', 114260.0), ('net_n1', 88000.0)):
            self.assertAlmostEqual(assets['values'][column], amount)
            self.assertAlmostEqual(liabilities['values'][column], amount)
        self.assertFalse(report['notice'])

    def test_bilan_lines(self):
        report = self.report(BILAN)
        expected = {
            'plant': {'gross': 12000.0, 'depreciation': 2000.0, 'net': 10000.0, 'net_n1': 0.0},
            'trade_receivables': {'net': 6510.0, 'net_n1': 0.0},
            'other_receivables': {'net': 4500.0, 'net_n1': 800.0},
            'cash': {'net': 92750.0, 'net_n1': 87200.0},
            'prepaid': {'net': 500.0},
            'capital': {'net': 50000.0, 'net_n1': 50000.0},
            'retained': {'net': 6000.0, 'net_n1': 0.0},
            'result': {'net': -4950.0, 'net_n1': 6000.0},
            'bank_debts': {'net': 44400.0, 'net_n1': 30000.0},
            'trade_payables': {'net': 7100.0, 'net_n1': 0.0},
            'tax_social': {'net': 11010.0, 'net_n1': 2000.0},
            'other_debts': {'net': 700.0, 'net_n1': 0.0},
        }
        for key, values in expected.items():
            line = self.line(report, key)
            for column, amount in values.items():
                with self.subTest(line=key, column=column):
                    self.assertAlmostEqual(line['values'][column], amount)

    def test_bilan_partner_balances_on_their_side(self):
        report = self.report(BILAN)
        customer_b, supplier_y = self.books['partners'][1], self.books['partners'][4]
        # the customer who paid too much is a debt, the supplier paid in advance a receivable
        other_debts = self.env[BILAN].om_open_line(report['options'], 'l-other_debts')
        lines = self.env['account.move.line'].search(other_debts['domain'])
        self.assertEqual(lines.partner_id, customer_b)
        self.assertAlmostEqual(sum(lines.mapped('balance')), -700.0)
        receivables = self.env['account.move.line'].search(
            self.env[BILAN].om_open_line(report['options'], 'l-other_receivables')['domain'])
        self.assertIn(supplier_y, receivables.partner_id)
        # the bank account in overdraft is a debt
        overdraft = self.env['account.move.line'].search(
            self.env[BILAN].om_open_line(report['options'], 'l-bank_debts')['domain'])
        self.assertIn(self.books['overdraft_account'], overdraft.account_id)

    def test_bilan_reconciles_with_the_trial_balance(self):
        """Every account of the trial balance lands once in the Bilan, with its balance."""
        options = self.env[BILAN]._om_normalize_options(YEAR)
        data = self.env[BILAN]._om_prepare(options)._om_compute(options)
        placed = {}
        earnings = 0.0
        for line_key, parts in data['periods'][0]['parts'].items():
            for part_key, part in parts.items():
                values = part['values']
                if line_key in ASSET_LINES:
                    amount = values.get('gross', 0.0) - values.get('depreciation', 0.0)
                else:
                    amount = -values.get('amount', 0.0)
                if part_key.startswith('earnings'):
                    earnings += amount
                else:
                    account_id = int(part_key.split('-')[1])
                    placed[account_id] = placed.get(account_id, 0.0) + amount
        balances = {}
        for account, balance in self.env['account.move.line']._read_group(
                [('company_id', '=', self.company.id), ('parent_state', '=', 'posted'), ('date', '<=', '2026-12-31')],
                ['account_id'], ['balance:sum']):
            balances[account] = balance
        for account, balance in balances.items():
            code = account.code
            if code[:1] in ('6', '7') or not account.include_initial_balance:
                continue
            with self.subTest(account=code):
                self.assertAlmostEqual(placed.pop(account.id, 0.0), balance)
        self.assertFalse({key: value for key, value in placed.items() if abs(value) > 0.001})
        self.assertAlmostEqual(earnings, sum(balance for account, balance in balances.items()
                                             if account.code[:1] in ('6', '7') or not account.include_initial_balance))

    # ------------------------------------------------------------------
    # Compte de resultat
    # ------------------------------------------------------------------

    def test_income_statement(self):
        report = self.report(INCOME)
        expected = {
            'turnover': (17000.0, 10000.0), 'total_r1': (17000.0, 10000.0), 'total_r2': (20800.0, 4000.0),
            'operating_result': (-3800.0, 6000.0), 'financial_result': (-450.0, 0.0),
            'exceptional_result': (700.0, 0.0), 'profit_sharing': (200.0, 0.0), 'income_tax': (1200.0, 0.0),
            'net_result': (-4950.0, 6000.0),
        }
        for key, (current, previous) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertAlmostEqual(line['values']['n'], current)
                self.assertAlmostEqual(line['values']['n1'], previous)

    def test_income_statement_layout_by_fiscal_year(self):
        """From the fiscal years beginning on 1 January 2025, the layout of ANC regulation 2022-06, the year before
        shown in it; the fiscal years before keep their layout."""
        def account(code, account_type):
            return self.env['account.account'].search([('code', '=', code), ('company_ids', 'in', self.company.id)]) \
                or self.env['account.account'].create({
                    'code': code, 'name': code, 'account_type': account_type, 'company_ids': [self.company.id]})

        bank = self.books['bank_account']
        misc = self.env['account.journal'].search([('company_id', '=', self.company.id), ('type', '=', 'general')],
                                                  limit=1)
        for day, debit, credit, amount in (
                ('2024-06-30', bank, account('775000', 'income_other'), 3000.0),
                ('2024-06-30', account('675000', 'expense_other'), account('218300', 'asset_fixed'), 2000.0),
                ('2024-12-31', account('131000', 'equity'), account('777000', 'income_other'), 500.0),
                ('2025-06-30', bank, account('757000', 'income'), 3500.0)):
            self.env['account.move'].create({'journal_id': misc.id, 'date': day, 'line_ids': [
                Command.create({'account_id': debit.id, 'debit': amount}),
                Command.create({'account_id': credit.id, 'credit': amount})]}).action_post()
        year_2024 = {'date_preset': 'custom', 'date_from': '2024-01-01', 'date_to': '2024-12-31'}
        year_2025 = {'date_preset': 'custom', 'date_from': '2025-01-01', 'date_to': '2025-12-31'}
        old = self.report(INCOME, year_2024)
        self.assertEqual(self.line(old, 'exc_capital')['values']['n'], 3500.0)
        self.assertEqual(self.line(old, 'exc_capital_expense')['values']['n'], 2000.0)
        self.assertFalse(any(line['id'] == 'l-exc_income' for line in old['lines']))
        new = self.report(INCOME, year_2025)
        self.assertFalse(any(line['id'] == 'l-exc_capital' for line in new['lines']))
        self.assertEqual(self.line(new, 'other_income')['values']['n1'], 3000.0, "2024 disposal as in 2025")
        self.assertEqual(self.line(new, 'other_expenses')['values']['n1'], 2000.0)
        self.assertEqual(self.line(new, 'operating_grants')['values']['n1'], 500.0)
        self.assertGreaterEqual(self.line(new, 'other_income')['values']['n'], 3500.0)
        # the result of each year does not depend on the layout
        self.assertAlmostEqual(self.line(new, 'net_result')['values']['n1'],
                               self.line(old, 'net_result')['values']['n'])

    def test_net_result_is_the_result_of_the_bilan(self):
        bilan = self.line(self.report(BILAN), 'result')['values']
        income = self.line(self.report(INCOME), 'net_result')['values']
        self.assertAlmostEqual(bilan['net'], income['n'])
        self.assertAlmostEqual(bilan['net_n1'], income['n1'])

    def test_income_line_opens_its_journal_items(self):
        report = self.report(INCOME)
        action = self.env[INCOME].om_open_cell(report['options'], 'l-sales_goods', 'n')
        lines = self.env['account.move.line'].search(action['domain'])
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 14000.0)
        action = self.env[INCOME].om_open_cell(report['options'], 'l-sales_goods', 'n1')
        lines = self.env['account.move.line'].search(action['domain'])
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 10000.0)

    # ------------------------------------------------------------------
    # CA3
    # ------------------------------------------------------------------

    def test_ca3_lines(self):
        report = self.report(CA3, MARCH)
        expected = {
            'A1': (17000.0, False), '08': (12000.0, 2400.0), '9B': (3000.0, 300.0), '09': (2000.0, 110.0),
            '16': (False, 2810.0), '19': (False, 2400.0), '20': (False, 1144.0), '23': (False, 3544.0),
            '25': (False, 734.0), 'TD': (False, 0.0),
        }
        for key, (base, tax) in expected.items():
            line = self.line(report, key)
            with self.subTest(line=key):
                self.assertEqual(line['values']['base'], base)
                self.assertEqual(line['values']['tax'], tax)

    def test_ca3_is_the_french_tax_report(self):
        """The CA3 shows the figures of the tax return of the localization, line by line."""
        tax_report = self.env.ref('l10n_fr_account.tax_report')
        grid = self.env['om.dynamic.report.tax.grid'].om_export_data(
            {**MARCH, 'tax_return': str(tax_report.id)}, expand_all=True)
        by_code = {}
        for line in grid['lines']:
            report_line = self.env['account.report.line'].browse(int(line['id'].rsplit('line-', 1)[1]))
            if report_line.code:
                by_code[report_line.code] = line['values'].get('c_balance')
        ca3 = self.env[CA3].om_export_data(MARCH)
        compared = 0
        values = {line['id'][2:]: line['values'] for line in ca3['lines']}
        for _kind, key, _label, _level, base_code, tax_code, _shown in ROWS:
            for code, column in ((base_code, 'base'), (tax_code, 'tax')):
                if code and key in values and code in by_code:
                    with self.subTest(code=code):
                        self.assertAlmostEqual(values[key][column] or 0.0, by_code[code] or 0.0)
                    compared += 1
        self.assertGreater(compared, 10)

    def test_ca3_closing_carries_the_credit_to_the_next_return(self):
        self.company.fr_fiscal_closing_enabled = True
        report = self.report(CA3, MARCH)
        self.assertEqual([button['key'] for button in report['buttons']], ['tax_closing'])
        self.assertEqual(self.line(report, '25')['values']['tax'], 734.0)
        action = self.env[CA3].om_report_button(report['options'], 'tax_closing')
        self.assertEqual(action['context']['default_company_id'], self.company.id)
        self.assertEqual(action['context']['default_date_to'], '2026-03-31')
        journal = self.env['account.journal'].search([('company_id', '=', self.company.id), ('type', '=', 'general')],
                                                     limit=1)
        wizard = self.env['account.tax.closing.wizard'].with_context(**action['context']).create({
            'journal_id': journal.id, 'carry_credit': True})
        # the French settings: 44551 / 44567, rounded to the euro on 758 / 658
        self.assertEqual(wizard.payable_account_id.code, '445510')
        self.assertEqual(wizard.receivable_account_id.code, '445670')
        self.assertEqual(wizard.rounding, 1.0)
        closing = self.env['account.move'].browse(wizard.action_close()['res_id'])
        closing.action_post()
        credit = sum(closing.line_ids.filtered(lambda line: line.account_id == wizard.receivable_account_id)
                     .mapped('balance'))
        self.assertEqual(credit, 734.0)
        # the next return brings the credit in on line 22; the return of March is unchanged
        april = {'date_preset': 'custom', 'date_from': '2026-04-01', 'date_to': '2026-04-30'}
        self.assertEqual(self.line(self.report(CA3, april), '22')['values']['tax'], 734.0)
        self.assertEqual(self.line(self.report(CA3, april), '27')['values']['tax'], 734.0)
        self.assertEqual(self.line(self.report(CA3, MARCH), '25')['values']['tax'], 734.0)
        march = self.report(CA3, MARCH)['lines']
        self.assertFalse(any(line['id'] == 'l-22' and line['values']['tax'] for line in march))
        # without carrying the credit, line 22 stays empty
        self.company.om_tax_carry_credit = False
        self.assertFalse(self.line(self.report(CA3, april, hide_zero=False), '22')['values']['tax'])

    def _ca3_closing_wizard(self):
        journal = self.env['account.journal'].search([
            ('company_id', '=', self.company.id),
            ('type', '=', 'general'),
        ], limit=1)
        return self.env['account.tax.closing.wizard'].create({
            'company_id': self.company.id,
            'date_from': '2026-03-01',
            'date_to': '2026-03-31',
            'journal_id': journal.id,
            'carry_credit': True,
        })

    def test_ca3_closing_rounding_difference(self):
        self.company.fr_fiscal_closing_enabled = True
        wizard = self._ca3_closing_wizard()

        # Exact agreement and legitimate fiscal rounding.
        wizard._fr_check_rounding_difference(
            545.0, 545.0, 545.0, 545.0)
        wizard._fr_check_rounding_difference(
            544.95, 545.0, 545.0, 544.95)

    def test_ca3_closing_rejects_unexplained_differences(self):
        self.company.fr_fiscal_closing_enabled = True
        wizard = self._ca3_closing_wizard()

        cases = [
            (1044.95, 545.0, 545.0, 544.95),
            (844.95, 545.0, 545.0, 544.95),
            (544.95, 1045.0, 545.0, 544.95),
        ]
        for net, declared, books, unrounded in cases:
            with self.subTest(net=net, declared=declared):
                with self.assertRaisesRegex(
                        UserError, 'not explained by rounding'):
                    wizard._fr_check_rounding_difference(
                        net, declared, books, unrounded)

    def test_ca3_closing_is_opt_in(self):
        self.assertFalse(self.company.fr_fiscal_closing_enabled)

        wizard = self._ca3_closing_wizard()
        self.assertFalse(wizard._om_uses_fiscal_rounding())

        self.company.fr_fiscal_closing_enabled = True
        self.assertTrue(wizard._om_uses_fiscal_rounding())

        self.company.fr_fiscal_closing_enabled = False
        self.assertFalse(wizard._om_uses_fiscal_rounding())

        closing = self.env['account.move'].browse(
            wizard.action_close()['res_id'])
        self.assertEqual(closing.state, 'draft')
        self.assertAlmostEqual(sum(closing.line_ids.mapped('balance')), 0.0)
        self.assertEqual(sum(closing.line_ids.filtered(
            lambda line: line.account_id == wizard.receivable_account_id
        ).mapped('balance')), 734.0)


    def test_french_settings_filled_from_the_chart(self):
        expected = {
            'om_tax_payable_account_id': '445510', 'om_tax_receivable_account_id': '445670',
            'om_tax_rounding_gain_account_id': '758000', 'om_tax_rounding_loss_account_id': '658000',
        }
        for name, code in expected.items():
            self.assertEqual(self.company[name].code, code)
        self.assertEqual(self.company.om_tax_closing_rounding, 1.0)
        if 'asset_disposal_gross' in self.company._fields:
            self.assertTrue(self.company.asset_disposal_gross)
            self.assertEqual(self.company.asset_disposal_proceeds_account_id.code, '757000')
            self.assertEqual(self.company.asset_disposal_cost_account_id.code, '657000')
        # a value the user set stays
        chosen = self.env['account.account'].search([('code', '=', '658100'), ('company_ids', 'in', self.company.id)])
        self.company.om_tax_rounding_loss_account_id = chosen
        self.company._om_prefill_settings()
        self.assertEqual(self.company.om_tax_rounding_loss_account_id, chosen)
        # a company on another chart: nothing
        other = self.env['res.company'].create({'name': 'Other Chart Co'})
        self.env['account.chart.template'].try_loading('generic_coa', other, install_demo=False)
        self.assertFalse(other.om_tax_payable_account_id)
        self.assertFalse(other.om_tax_closing_rounding)

    def test_ca3_opens_the_journal_items_of_a_grid(self):
        report = self.report(CA3, MARCH)
        action = self.env[CA3].om_open_cell(report['options'], 'l-08', 'tax')
        lines = self.env['account.move.line'].search(action['domain'])
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 2400.0)
        action = self.env[CA3].om_open_cell(report['options'], 'l-19', 'tax')
        lines = self.env['account.move.line'].search(action['domain'])
        self.assertEqual(lines.move_id, self.books['machine'])

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    def test_company_without_the_french_chart(self):
        other = self.env['res.company'].create({'name': 'Other Co'})
        self.env.user.company_ids |= other
        self.env['account.chart.template'].try_loading('generic_coa', other, install_demo=False)
        accounts = self.env['account.account'].with_company(other).search([('company_ids', 'in', other.id)])
        receivable = accounts.filtered(lambda account: account.account_type == 'asset_receivable')[:1]
        income = accounts.filtered(lambda account: account.account_type == 'income')[:1]
        move = self.env['account.move'].with_company(other).create({
            'move_type': 'entry', 'date': '2026-03-15', 'line_ids': [
                Command.create({'account_id': receivable.id, 'debit': 500.0}),
                Command.create({'account_id': income.id, 'credit': 500.0})]})
        move.action_post()
        env = self.env(context={**self.env.context, 'allowed_company_ids': [other.id]})
        for model in (BILAN, INCOME, CA3):
            report = env[model].om_get_report(YEAR)
            with self.subTest(model=model):
                self.assertIn('Other Co', report['notice'])
                amounts = [value for line in report['lines'] for value in line['values'].values()
                           if isinstance(value, float)]
                self.assertFalse(any(amounts))
        # with the French company: the other one is left out, the figures stay those of the French company
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, other.id]})
        report = env[BILAN].om_get_report(YEAR)
        self.assertIn('Other Co', report['notice'])
        self.assertAlmostEqual(self.line(report, 'total_assets')['values']['net'], 114260.0)
        report = env[CA3].om_get_report(MARCH)
        self.assertAlmostEqual(self.line(report, '08')['values']['tax'], 2400.0)

    def test_two_french_companies_add_up(self):
        second = self.setup_other_company(name='Second FR')['company']
        french_books(self.env, second, 2026)
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, second.id]})
        report = env[BILAN].om_get_report(YEAR)
        self.assertFalse(report['notice'])
        self.assertAlmostEqual(self.line(report, 'total_assets')['values']['net'], 2 * 114260.0)
        self.assertAlmostEqual(self.line(report, 'total_liabilities')['values']['net'], 2 * 114260.0)
        report = env[INCOME].om_get_report(YEAR)
        self.assertAlmostEqual(self.line(report, 'net_result')['values']['n'], 2 * -4950.0)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def test_export(self):
        for model, options in ((BILAN, YEAR), (INCOME, YEAR), (CA3, MARCH)):
            with self.subTest(model=model):
                export = self.env[model].om_export_data(options, expand_all=True)
                self.assertTrue(export['lines'])
                self.assertTrue(export['note'])
                html = self.env['ir.actions.report']._render_qweb_html(
                    'om_report_engine.action_report_dynamic', None,
                    data={'params': {'model': model, 'format': 'pdf', 'options': options, 'expand_all': True}})[0]
                self.assertIn(export['title'], html.decode())

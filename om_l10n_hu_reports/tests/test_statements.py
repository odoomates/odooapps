from datetime import date

from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_hu_reports.models import act_c

BALANCE = 'om.l10n.hu.balance.sheet'
INCOME = 'om.l10n.hu.income.statement'
YEAR = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}
END = {'date_preset': 'custom', 'date_to': '2026-12-31'}


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly')
        cls.company = cls.company_data['company']
        cls.journal = cls.company_data['default_journal_misc']

    def account(self, code):
        account = self.env['account.account'].search([
            ('code', '=', code.ljust(6, '0')), ('company_ids', 'in', self.company.id)])
        self.assertTrue(account, code)
        return account

    def entry(self, day, *lines):
        """An entry: (account code, balance[, partner])."""
        move = self.env['account.move'].create({
            'journal_id': self.journal.id, 'date': day,
            'line_ids': [Command.create({
                'account_id': self.account(code).id, 'balance': balance, 'name': code,
                'partner_id': partner and partner[0].id}) for code, balance, *partner in lines]})
        move.action_post()
        return move

    def values(self, model, options, column='current', **extra):
        report = self.env[model].om_get_report({**options, 'hide_zero': False, **extra})
        self.notice = report.get('notice') or ''
        return {line['id'][2:]: line['values'].get(column, 0.0) for line in report['lines']
                if '|' not in line['id'] and line.get('values')}

    def books(self):
        self.entry(date(2025, 6, 1), ('384', 5000000.0), ('411', -3000000.0), ('911', -2000000.0))
        self.entry(date(2026, 1, 10), ('131', 1000000.0), ('466', 270000.0), ('455', -1270000.0, self.partner_a))
        self.entry(date(2026, 2, 10), ('311', 1270000.0, self.partner_a), ('911', -1000000.0), ('467', -270000.0))
        self.entry(date(2026, 2, 11), ('311', -50000.0, self.partner_b), ('384', 50000.0))
        self.entry(date(2026, 3, 10), ('467', -30000.0), ('931', -500000.0), ('384', 530000.0))
        self.entry(date(2026, 4, 10), ('511', 200000.0), ('522', 100000.0), ('541', 300000.0), ('561', 39000.0),
                   ('471', -339000.0), ('454', -300000.0, self.partner_a))
        self.entry(date(2026, 5, 10), ('454', 20000.0, self.partner_b), ('384', -20000.0))
        self.entry(date(2026, 12, 31), ('571', 100000.0), ('139', -100000.0), ('866', 40000.0), ('319', -40000.0),
                   ('873', 10000.0), ('384', -10000.0), ('891', 60000.0), ('461', -60000.0), ('971', -25000.0),
                   ('392', 25000.0))
        self.entry(date(2026, 12, 31), ('323', 400000.0), ('411', -400000.0))

    def test_balance_sheet(self):
        self.books()
        values = self.values(BALANCE, END)
        expected = {
            'A.II.2': 900000,           # machine less its depreciation account
            'B.II.1': 1230000,          # customer A less the impairment
            'B.II.6': 20000,            # supplier B paid in advance
            'B.IV.2': 5550000, 'C.2': 25000, 'total_assets': 7725000,
            'D.I': 3400000, 'D.II': -400000, 'D.IV': 2000000, 'D.VII': 676000,
            'F.III.4': 1570000,         # 1,270,000 + 300,000
            'F.III.9': 479000,          # wages 339,000, corporate tax 60,000, VAT 30,000, customer B 50,000
            'total_sources': 7725000,
        }
        for key, amount in expected.items():
            self.assertAlmostEqual(values[key], amount, msg=key)
        previous = self.values(BALANCE, END, 'previous')
        self.assertEqual((previous['total_assets'], previous['D.VII'], previous['D.IV']), (5000000, 2000000, 0))
        simplified = self.values(BALANCE, END, form='simplified')
        self.assertNotIn('B.II.1', simplified)
        self.assertEqual((simplified['B.II'], simplified['C'], simplified['F.III'], simplified['total_assets']),
                         (1250000, 25000, 2049000, 7725000))

    def test_earnings_carried_forward(self):
        self.books()
        undistributed = self.company.get_unaffected_earnings_account()
        self.entry(date(2026, 5, 31), (undistributed.code, 2000000.0), ('413', -2000000.0))
        values = self.values(BALANCE, END)
        self.assertEqual((values['D.IV'], values['D.VII']), (2000000, 676000))
        self.assertEqual(values['D.VII'], self.values(INCOME, YEAR)['PD'])

    def test_income_statement(self):
        self.books()
        values = self.values(INCOME, YEAR)
        expected = {
            '01': 1000000, '02': 500000, 'I': 1500000, '05': 200000, '06': 100000, 'IV': 300000, '10': 300000,
            '12': 39000, 'V': 339000, 'VI': 100000, 'VII': 40000, 'VIIx': 40000, 'PA': 721000, '13': 25000,
            'VIII': 25000, '20': 10000, 'IX': 10000, 'PB': 15000, 'PC': 736000, 'X': 60000, 'PD': 676000}
        for key, amount in expected.items():
            self.assertAlmostEqual(values[key], amount, msg=key)
        self.assertAlmostEqual(self.values(INCOME, YEAR, 'previous')['PD'], 2000000)
        simplified = self.values(INCOME, YEAR, form='simplified')
        self.assertNotIn('05', simplified)
        self.assertEqual((simplified['IV'], simplified['PD']), (300000, 676000))

    def test_every_account_of_the_chart_on_one_line(self):
        accounts = self.env['account.account'].search([('company_ids', 'in', self.company.id)]).filtered(
            lambda account: account.get_external_id()[account.id].startswith('account.%s_l10n_hu' % self.company.id))
        self.assertGreater(len(accounts), 350)
        balance_lines = {row[1] for row in act_c.balance_rows(False) if row[0] == 'line'}
        income_lines = {row[1] for row in act_c.income_rows(False) if row[0] == 'line'}
        balance = income = 0
        lines = []
        for index, account in enumerate(accounts.sorted('code')):
            amount = float(1000 + index)
            earnings = account.internal_group in ('income', 'expense')
            line = act_c.line_of(account.code, act_c.INCOME_PREFIXES if earnings else act_c.BALANCE_PREFIXES)
            self.assertIn(line, income_lines if earnings else balance_lines, account.code)
            lines.append((account.code, amount))
            if earnings:
                income += amount
            else:
                balance += amount
        self.entry(date(2026, 6, 30), *lines, ('411', -balance - income))
        for form in ('annual', 'simplified'):
            values = self.values(BALANCE, END, form=form)
            self.assertAlmostEqual(values['total_assets'], values['total_sources'])
            self.assertFalse('differ' in self.notice, self.notice)
            self.assertAlmostEqual(values['D.VII'], -income)
            self.assertAlmostEqual(self.values(INCOME, YEAR, form=form)['PD'], -income)

    def test_shared_depreciation_account(self):
        self.entry(date(2026, 1, 1), ('113', 100000.0), ('114', 500000.0), ('119', -50000.0), ('384', -550000.0))
        values = self.values(BALANCE, END)
        self.assertEqual((values['A.I.3'], values['A.I.4']), (100000, 450000))
        self.assertIn('119000', self.notice)
        self.assertEqual((values['B.IV.2'], values['F.III.2']), (0, 550000))

    def test_accounts_outside_the_chart_and_functional_costs(self):
        self.env['account.account'].create({
            'code': 'X100', 'name': 'Other claim', 'account_type': 'asset_current',
            'company_ids': [Command.set(self.company.ids)]})
        move = self.env['account.move'].create({'journal_id': self.journal.id, 'date': date(2026, 1, 1), 'line_ids': [
            Command.create({'account_id': self.env['account.account'].search([('code', '=', 'X100')]).id,
                            'balance': 100.0}),
            Command.create({'account_id': self.account('851').id, 'balance': 50.0}),
            Command.create({'account_id': self.account('411').id, 'balance': -150.0})]})
        move.action_post()
        self.assertEqual(self.values(BALANCE, END)['B.II.6'], 100)
        self.assertIn('X100', self.notice)
        self.assertEqual(self.values(INCOME, YEAR)['VII'], 50)
        self.assertIn('851000', self.notice)

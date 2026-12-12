from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ohada_reports.models.syscohada import bilan_side, code_rule
from odoo.addons.om_l10n_ohada_reports.tests.common import ohada_books

BILAN = 'om.l10n.ohada.bilan'
INCOME = 'om.l10n.ohada.income.statement'
CASH_FLOW = 'om.l10n.ohada.cash.flow'
FIXED_ASSETS = 'om.l10n.ohada.fixed.asset.note'
MATURITY = 'om.l10n.ohada.maturity.note'
HAO = 'om.l10n.ohada.hao.note'
YEAR = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestOhadaStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cm')
    @AccountTestInvoicingCommon.setup_chart_template('cm')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly')
        cls.company = cls.company_data['company']
        cls.books = ohada_books(cls.env, cls.company, 2026)

    def report(self, model, options=YEAR, env=None, **extra):
        return (env or self.env)[model].om_get_report({**options, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def assertValues(self, report, expected):
        for key, values in expected.items():
            line = self.line(report, key)
            for column, amount in values.items():
                with self.subTest(line=key, column=column):
                    self.assertAlmostEqual(line['values'][column] or 0.0, amount)

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_mapping_of_the_chart(self):
        cases = [
            ('101300', -1, 'CA', 'amount'), ('109000', 1, 'CB', 'amount'), ('105100', -1, 'CD', 'amount'),
            ('111000', -1, 'CF', 'amount'), ('118100', -1, 'CG', 'amount'), ('121000', -1, 'CH', 'amount'),
            ('131000', -1, 'CJ', 'amount'), ('141100', -1, 'CL', 'amount'), ('151000', -1, 'CM', 'amount'),
            ('162000', -1, 'DA', 'amount'), ('172000', -1, 'DB', 'amount'), ('191000', -1, 'DC', 'amount'),
            ('211000', 1, 'AE', 'gross'), ('213000', 1, 'AF', 'gross'), ('215000', 1, 'AG', 'gross'),
            ('223000', 1, 'AJ', 'gross'), ('231100', 1, 'AK', 'gross'), ('235100', 1, 'AL', 'gross'),
            ('241100', 1, 'AM', 'gross'), ('245100', 1, 'AN', 'gross'), ('252000', 1, 'AP', 'gross'),
            ('261000', 1, 'AR', 'gross'), ('275000', 1, 'AS', 'gross'), ('284100', -1, 'AM', 'depreciation'),
            ('284510', -1, 'AN', 'depreciation'), ('283210', -1, 'AK', 'depreciation'),
            ('311100', 1, 'BB', 'gross'), ('391000', -1, 'BB', 'depreciation'), ('488000', 1, 'BA', 'gross'),
            ('481200', -1, 'DH', 'amount'), ('476000', 1, 'BJ', 'gross'), ('477000', -1, 'DM', 'amount'),
            ('478100', 1, 'BU', 'gross'), ('479400', -1, 'DV', 'amount'), ('491000', -1, 'BI', 'depreciation'),
            ('499100', -1, 'DN', 'amount'), ('503100', 1, 'BQ', 'gross'), ('511000', 1, 'BR', 'gross'),
            ('565000', -1, 'DQ', 'amount'), ('571100', 1, 'BS', 'gross'),
        ]
        for code, balance, line, column in cases:
            with self.subTest(code=code):
                rule, known = code_rule(code, False)
                self.assertTrue(known)
                self.assertEqual(bilan_side(rule, balance), (line, column))

    def test_accounts_change_side_with_their_balance(self):
        cases = [
            ('521400', 1, 'BS'), ('521400', -1, 'DR'), ('411100', 1, 'BI'), ('411100', -1, 'DI'),
            ('401100', -1, 'DJ'), ('401100', 1, 'BH'), ('409100', 1, 'BH'), ('419100', -1, 'DI'),
            ('445200', 1, 'BJ'), ('443100', -1, 'DK'), ('471100', 1, 'BJ'), ('471300', -1, 'DM'),
        ]
        for code, balance, line in cases:
            with self.subTest(code=code, balance=balance):
                self.assertEqual(bilan_side(code_rule(code, False)[0], balance)[0], line)

    def test_mapping_of_income_and_expenses(self):
        cases = [
            ('701100', 'TA'), ('601100', 'RA'), ('603100', 'RB'), ('702200', 'TB'), ('706100', 'TC'),
            ('707800', 'TD'), ('736000', 'TE'), ('722100', 'TF'), ('711000', 'TG'), ('758000', 'TH'),
            ('781000', 'TI'), ('602100', 'RC'), ('603201', 'RD'), ('605200', 'RE'), ('603302', 'RF'),
            ('612000', 'RG'), ('622200', 'RH'), ('631800', 'RH'), ('646100', 'RI'), ('651100', 'RJ'),
            ('661100', 'RK'), ('791000', 'TJ'), ('681300', 'RL'), ('691100', 'RL'), ('771000', 'TK'),
            ('797000', 'TL'), ('787000', 'TM'), ('671200', 'RM'), ('697000', 'RN'), ('822000', 'TN'),
            ('841000', 'TO'), ('812000', 'RO'), ('831000', 'RP'), ('871000', 'RQ'), ('891100', 'RS'),
        ]
        for code, line in cases:
            with self.subTest(code=code):
                self.assertEqual(code_rule(code, True), (line, True))

    def test_own_accounts_are_reported_and_can_be_mapped(self):
        own = self.env['account.account'].create({
            'code': 'STK01', 'name': 'Stock in consignment', 'account_type': 'asset_current',
            'company_ids': [Command.set(self.company.ids)], 'tag_ids': [Command.clear()]})
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2026-11-30', 'line_ids': [
                Command.create({'account_id': own.id, 'debit': 70000.0}),
                Command.create({'account_id': self.books['bank_account'].id, 'credit': 70000.0})]})
        move.action_post()
        report = self.report(BILAN)
        self.assertIn('STK01', report['notice'])
        self.assertAlmostEqual(self.line(report, 'BJ')['values']['net'], 519750.0 + 70000.0)
        Map = self.env['om.l10n.ohada.account.map']
        Map.action_add_unmapped()
        row = Map.search([('account_id', '=', own.id)])
        self.assertEqual(row.line, 'BJ')
        row.line = 'BB'
        report = self.report(BILAN)
        self.assertNotIn('STK01', report['notice'])
        self.assertValues(report, {'BB': {'net': 370000.0}, 'BJ': {'net': 519750.0}})
        self.assertAlmostEqual(self.line(report, 'BZ')['values']['net'], self.line(report, 'DZ')['values']['net'])

    # ------------------------------------------------------------------
    # Bilan and Compte de resultat
    # ------------------------------------------------------------------

    def test_bilan_balances(self):
        report = self.report(BILAN)
        self.assertValues(report, {
            'BZ': {'net': 24927500.0, 'net_n1': 15785000.0},
            'DZ': {'net': 24927500.0, 'net_n1': 15785000.0},
        })
        self.assertFalse(report['notice'])

    def test_bilan_lines(self):
        self.assertValues(self.report(BILAN), {
            'AN': {'gross': 6000000.0, 'depreciation': 1200000.0, 'net': 4800000.0, 'net_n1': 0.0},
            'AM': {'gross': 0.0, 'net': 0.0, 'net_n1': 1600000.0},
            'BB': {'net': 300000.0},
            'BI': {'net': 500000.0},
            'BJ': {'net': 519750.0, 'net_n1': 231000.0},
            'BS': {'net': 18807750.0, 'net_n1': 13954000.0},
            'CA': {'net': 10000000.0, 'net_n1': 10000000.0},
            'CH': {'net': 400000.0, 'net_n1': 0.0},
            'CJ': {'net': 300000.0, 'net_n1': 400000.0},
            'CL': {'net': 500000.0},
            'DA': {'net': 5000000.0, 'net_n1': 5000000.0},
            # the customer who paid too much is an advance received, the bank in overdraft a short-term credit
            'DI': {'net': 661000.0},
            'DJ': {'net': 600000.0},
            'DK': {'net': 1466500.0, 'net_n1': 385000.0},
            'DR': {'net': 6000000.0},
        })

    def test_bilan_partner_and_bank_on_their_side(self):
        report = self.report(BILAN)
        customer_a = self.books['partners'][0]
        advances = self.env['account.move.line'].search(
            self.env[BILAN].om_open_line(report['options'], 'l-DI')['domain'])
        self.assertEqual(advances.partner_id, customer_a)
        self.assertAlmostEqual(sum(advances.mapped('balance')), -661000.0)
        overdraft = self.env['account.move.line'].search(
            self.env[BILAN].om_open_line(report['options'], 'l-DR')['domain'])
        self.assertEqual(overdraft.account_id, self.books['overdraft_account'])

    def test_income_statement(self):
        self.assertValues(self.report(INCOME), {
            'XA': {'n': 1600000.0, 'n1': 800000.0},
            'XB': {'n': 4300000.0, 'n1': 2000000.0},
            'XC': {'n': 2500000.0, 'n1': 800000.0},
            'XD': {'n': 1700000.0, 'n1': 800000.0},
            'XE': {'n': 500000.0, 'n1': 400000.0},
            'XF': {'n': -150000.0, 'n1': 0.0},
            'XG': {'n': 350000.0, 'n1': 400000.0},
            'XH': {'n': 200000.0, 'n1': 0.0},
            'RS': {'n': -250000.0},
            'XI': {'n': 300000.0, 'n1': 400000.0},
        })

    def test_net_result_is_the_result_of_the_bilan(self):
        bilan = self.line(self.report(BILAN), 'CJ')['values']
        income = self.line(self.report(INCOME), 'XI')['values']
        self.assertAlmostEqual(bilan['net'], income['n'])
        self.assertAlmostEqual(bilan['net_n1'], income['n1'])

    def test_income_line_opens_its_journal_items(self):
        report = self.report(INCOME)
        action = self.env[INCOME].om_open_cell(report['options'], 'l-TA', 'n')
        lines = self.env['account.move.line'].search(action['domain'])
        self.assertAlmostEqual(-sum(lines.mapped('balance')), 2800000.0)
        self.assertIn(self.books['credit_note'], lines.move_id)

    # ------------------------------------------------------------------
    # Tableau des flux de tresorerie
    # ------------------------------------------------------------------

    def test_cash_flow_ties_to_the_cash_of_the_bilan(self):
        bilan = self.report(BILAN)
        cash_flow = self.report(CASH_FLOW)
        net_cash = self.line(bilan, 'BT')['values']['net'] - self.line(bilan, 'DT')['values']['net']
        opening_cash = self.line(bilan, 'BT')['values']['net_n1'] - self.line(bilan, 'DT')['values']['net_n1']
        self.assertAlmostEqual(self.line(cash_flow, 'ZH')['values']['n'], net_cash)
        self.assertAlmostEqual(self.line(cash_flow, 'ZA')['values']['n'], opening_cash)
        self.assertAlmostEqual(self.line(cash_flow, 'ZH')['values']['n1'], opening_cash)
        self.assertFalse(cash_flow['notice'])

    def test_cash_flow_lines(self):
        self.assertValues(self.report(CASH_FLOW), {
            # net result + depreciation + book value of the machine sold - its proceeds
            'FA': {'n': 300000.0 + 1200000.0 + 1600000.0 - 1800000.0, 'n1': 800000.0},
            'FC': {'n': -300000.0},
            'FG': {'n': -6000000.0, 'n1': -2000000.0},
            'FI': {'n': 1800000.0},
            'FK': {'n': 0.0, 'n1': 10000000.0},
            'FL': {'n': 500000.0},
            'FO': {'n': 0.0, 'n1': 5000000.0},
            'ZG': {'n': -1146250.0, 'n1': 13954000.0},
        })

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------

    def test_fixed_asset_note(self):
        note = self.report(FIXED_ASSETS)
        self.assertValues(note, {
            'AM': {'gross_open': 2000000.0, 'gross_out': 2000000.0, 'dep_open': 400000.0, 'dep_out': 400000.0},
            'AN': {'gross_add': 6000000.0, 'dep_add': 1200000.0, 'net': 4800000.0},
        })
        bilan = self.line(self.report(BILAN), 'AZ')['values']
        total = self.line(note, 'AZ')['values']
        self.assertAlmostEqual(total['gross_close'], bilan['gross'])
        self.assertAlmostEqual(total['dep_close'], bilan['depreciation'])

    def test_maturity_note(self):
        note = self.report(MATURITY, date_preset='custom', date_to='2026-12-31')
        self.assertValues(note, {
            'BI': {'total': 500000.0, 'lt1': 0.0, 'y1_2': 500000.0},
            'DI': {'total': 661000.0, 'lt1': 661000.0},
        })
        bilan = self.report(BILAN)
        self.assertAlmostEqual(self.line(note, 'T_receivables')['values']['total'],
                               self.line(bilan, 'BG')['values']['gross'])

    def test_hao_note(self):
        self.assertValues(self.report(HAO), {
            'TN': {'n': 1800000.0}, 'RO': {'n': -1600000.0}, 'X_gain': {'n': 200000.0}, 'XH': {'n': 200000.0},
        })

    # ------------------------------------------------------------------
    # Companies and export
    # ------------------------------------------------------------------

    def test_syscebnl_company_is_left_out(self):
        other = self.env['res.company'].create({'name': 'Association Wouri', 'country_id': self.env.ref('base.cm').id})
        self.env.user.company_ids |= other
        self.env['account.chart.template'].try_loading('cm_syscebnl', other, install_demo=False)
        env = self.env(context={**self.env.context, 'allowed_company_ids': [other.id]})
        report = self.report(BILAN, env=env)
        self.assertIn('SYSCEBNL', report['notice'])
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.company.id, other.id]})
        report = self.report(BILAN, env=env)
        self.assertIn('Association Wouri', report['notice'])
        self.assertAlmostEqual(self.line(report, 'BZ')['values']['net'], 24927500.0)

    def test_export(self):
        for model in (BILAN, INCOME, CASH_FLOW, FIXED_ASSETS, MATURITY, HAO):
            with self.subTest(model=model):
                export = self.env[model].om_export_data(YEAR, expand_all=True)
                self.assertTrue(export['lines'])
                self.assertTrue(export['note'])
                html = self.env['ir.actions.report']._render_qweb_html(
                    'om_report_engine.action_report_dynamic', None,
                    data={'params': {'model': model, 'format': 'pdf', 'options': YEAR, 'expand_all': True}})[0]
                self.assertIn(export['title'], html.decode())

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_uk_reports.models.report_uk import OmL10nUkMapping

BS = 'om.l10n.uk.balance.sheet'
MICRO_BS = 'om.l10n.uk.micro.balance.sheet'
PL1 = 'om.l10n.uk.profit.loss'
PL2 = 'om.l10n.uk.profit.loss.nature'
MICRO_PL = 'om.l10n.uk.micro.profit.loss'
AS_AT = {'date_preset': 'custom', 'date_from': '2025-04-01', 'date_to': '2026-03-31'}
YEAR = {'date_preset': 'custom', 'date_from': '2025-04-01', 'date_to': '2026-03-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUkStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly')
        cls.company = cls.company_data['company']
        cls.company.write({'fiscalyear_last_month': '3', 'fiscalyear_last_day': 31})
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        # some accounts of the UK chart are archived until used
        for code in ('701000', '701200', '880000'):
            cls.account(code).active = True
        # the previous fiscal year: capital paid in, a sale and rent
        cls.entry('2024-04-01', [('bank', 1000), ('300000', -1000)])
        cls.entry('2024-06-30', [('bank', 2000), ('400000', -2000)])
        cls.entry('2024-09-30', [('710000', 500), ('bank', -500)])
        # the fiscal year April 2025 - March 2026
        cls.entry('2025-05-10', [('110000', 12000, cls.partner_a), ('400000', -10000), ('220000', -2000)])
        cls.entry('2025-05-20', [('bank', 300), ('110000', -300, cls.partner_b)])           # customer pays ahead
        cls.entry('2025-06-01', [('500000', 4000), ('220100', 800), ('210000', -4800, cls.partner_b)])
        cls.entry('2025-06-15', [('210000', 200, cls.partner_a), ('bank', -200)])           # vendor paid ahead
        cls.entry('2025-07-31', [('701000', 1500), ('701200', 200), ('221000', -1700)])
        cls.entry('2025-08-01', [('007000', 3000), ('230000', -3000)])
        cls.entry('2026-03-31', [('800100', 300), ('007100', -300)])
        cls.entry('2025-09-01', [('600000', 250), ('bank', -250)])
        cls.entry('2025-10-01', [('790000', 50), ('bank', -50)])
        cls.entry('2026-03-31', [('880000', 400), ('232000', -400)])

    @classmethod
    def account(cls, code):
        if code == 'bank':
            return cls.bank
        return cls.env['account.chart.template'].with_company(cls.company).ref(code)

    @classmethod
    def entry(cls, day, lines):
        move = cls.env['account.move'].create({
            'move_type': 'entry', 'date': day, 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'line_ids': [Command.create({
                'name': 'line', 'account_id': cls.account(line[0]).id, 'balance': line[1],
                'partner_id': line[2].id if len(line) > 2 else False,
            }) for line in lines],
        })
        move.action_post()
        return move

    def report(self, model, options=YEAR):
        return self.env[model].om_get_report(dict(options))

    def values(self, report, column='n'):
        return {line['id'][2:]: line['values'].get(column) for line in report['lines']
                if line['id'].startswith('l-') and '|' not in line['id']}

    # ------------------------------------------------------------------
    # Mapping
    # ------------------------------------------------------------------

    def test_mapping_of_the_uk_chart(self):
        mapping = OmL10nUkMapping(self.env, self.company)
        cases = {
            '400000': ('turnover', None), '701200': ('social_security', 'administrative'),
            '600000': ('external_charges', 'distribution'), '500000': ('raw_materials', 'cost_of_sales'),
            '880000': ('tax', None), '790000': ('interest_payable', None),
            '007100': 'b2_plant', '002000': 'b1_other_intangible', '004001': 'b2_land_buildings',
            '110300': 'd_prepayments', '210900': 'j_accruals', '220200': ('c2_other_debtors', 'e4_other_creditors'),
            '300000': 'k1_share_capital', '999999': 'k5_profit_loss',
        }
        for code, expected in cases.items():
            rule, source = mapping.rule(self.account(code), code)
            if isinstance(expected, tuple) and expected[1] is None:
                self.assertEqual(rule[0], expected[0], code)
            else:
                self.assertEqual(rule, expected, code)
            self.assertEqual(source, 'chart', code)

    def test_unknown_account_reported(self):
        account = self.env['account.account'].create({
            'code': '119900', 'name': 'Odd asset', 'account_type': 'asset_current',
            'company_ids': [Command.set(self.company.ids)], 'tag_ids': [Command.clear()]})
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2025-12-02', 'company_id': self.company.id,
            'journal_id': self.company_data['default_journal_misc'].id,
            'line_ids': [Command.create({'name': 'odd', 'account_id': account.id, 'balance': 5}),
                         Command.create({'name': 'odd', 'account_id': self.bank.id, 'balance': -5})]})
        move.action_post()
        self.assertEqual(OmL10nUkMapping(self.env, self.company).rule(account, '119900')[1], 'type')
        report = self.report(BS, AS_AT)
        self.assertIn('Odd asset', report['notice'])
        self.assertIn(account, self.env['om.l10n.uk.account.map']._uk_unmapped_accounts(self.company))

    # ------------------------------------------------------------------
    # Balance sheet
    # ------------------------------------------------------------------

    def test_balance_sheet_format_1(self):
        values = self.values(self.report(BS, AS_AT))
        self.assertEqual(values['b2_plant'], 2700.0)
        self.assertEqual(values['c2_trade_debtors'], 12000.0)
        # the vendor paid ahead is another debtor; the input VAT too
        self.assertEqual(values['c2_other_debtors'], 1000.0)
        # bank: 1000 + 2000 - 500 + 300 - 200 - 250 - 50
        self.assertEqual(values['c4_cash'], 2300.0)
        self.assertEqual(values['e2_trade_creditors'], 4800.0)
        # the customer who paid ahead is another creditor, with the output VAT, PAYE and corporation tax
        self.assertEqual(values['e4_other_creditors'], 300.0 + 2000.0 + 1700.0 + 400.0)
        self.assertEqual(values['e1_bank'], 3000.0)
        self.assertEqual(values['k1_share_capital'], 1000.0)
        # profit of the year 3,300 + 1,500 of the year before, not closed
        self.assertEqual(values['k5_profit_loss'], 4800.0)
        self.assertEqual(values['net_assets'], values['k_total'])
        self.assertEqual(values['k_total'], 5800.0)
        previous = self.values(self.report(BS, AS_AT), 'n1')
        self.assertEqual(previous['c4_cash'], 2500.0)
        self.assertEqual(previous['net_assets'], 2500.0)
        self.assertEqual(previous['k_total'], 2500.0)

    def test_bank_overdraft_is_a_creditor(self):
        self.entry('2026-01-15', [('760100', 5000), ('bank', -5000)])
        values = self.values(self.report(BS, AS_AT))
        self.assertFalse(values.get('c4_cash'))
        self.assertEqual(values['e1_bank'], 3000.0 + 2700.0)
        self.assertEqual(values['net_assets'], values['k_total'])

    def test_micro_balance_sheet_adds_up_the_letters(self):
        full = self.values(self.report(BS, AS_AT))
        micro = self.values(self.report(MICRO_BS, AS_AT))
        self.assertEqual(micro['m_b'], full['b_total'])
        self.assertEqual(micro['m_c'], full['c_total'])
        self.assertEqual(micro['m_e'], full['e_total'])
        self.assertEqual(micro['m_net_assets'], full['net_assets'])
        self.assertEqual(micro['m_k'], full['k_total'])

    def test_drill_down_follows_the_side(self):
        report = self.report(BS, AS_AT)
        action = self.env[BS].om_open_cell(report['options'], 'l-c2_trade_debtors', 'n')
        items = self.env['account.move.line'].search(action['domain'])
        self.assertEqual(items.partner_id, self.partner_a)
        self.assertEqual(sum(items.mapped('balance')), 12000.0)

    def test_mapping_moves_an_account(self):
        loans = self.account('230000')
        self.env['om.l10n.uk.account.map'].create({'account_id': loans.id, 'category': 'h1_bank'})
        values = self.values(self.report(BS, AS_AT))
        self.assertFalse(values.get('e1_bank'))
        self.assertEqual(values['h1_bank'], 3000.0)
        self.assertEqual(values['net_assets'], values['k_total'])
        with self.assertRaises(ValidationError):
            self.env['om.l10n.uk.account.map'].create({'account_id': self.account('231000').id,
                                                       'category': 'turnover'})

    # ------------------------------------------------------------------
    # Profit and loss account
    # ------------------------------------------------------------------

    def test_profit_and_loss_format_1(self):
        values = self.values(self.report(PL1))
        self.assertEqual(values['p1_1'], 10000.0)
        self.assertEqual(values['p1_2'], 4000.0)
        self.assertEqual(values['p1_3'], 6000.0)
        self.assertEqual(values['p1_4'], 250.0)
        self.assertEqual(values['p1_5'], 2000.0)
        self.assertEqual(values['p1_12'], 50.0)
        self.assertEqual(values['p1_13'], 400.0)
        self.assertEqual(values['p1_20'], 3300.0)
        previous = self.values(self.report(PL1), 'n1')
        self.assertEqual(previous['p1_20'], 1500.0)

    def test_profit_and_loss_format_2(self):
        values = self.values(self.report(PL2))
        self.assertEqual((values['p2_1'], values['p2_5a'], values['p2_5b']), (10000.0, 4000.0, 250.0))
        self.assertEqual((values['p2_6a'], values['p2_6b'], values['p2_7a']), (1500.0, 200.0, 300.0))
        self.assertEqual((values['p2_14'], values['p2_15']), (50.0, 400.0))
        self.assertEqual(values['p2_22'], 3300.0)

    def test_micro_profit_and_loss(self):
        values = self.values(self.report(MICRO_PL))
        self.assertEqual(values, {**values, 'pm_a': 10000.0, 'pm_c': 4000.0, 'pm_d': 1700.0, 'pm_e': 300.0,
                                  'pm_f': 300.0, 'pm_g': 400.0, 'pm_h': 3300.0})

    def test_function_mapping_changes_format_1_only(self):
        self.env['om.l10n.uk.account.map'].create({'account_id': self.account('600000').id,
                                                   'category': 'external_charges', 'function': 'administrative'})
        format_1 = self.values(self.report(PL1))
        self.assertFalse(format_1.get('p1_4'))
        self.assertEqual(format_1['p1_5'], 2250.0)
        self.assertEqual(self.values(self.report(PL2))['p2_5b'], 250.0)

    def test_statements_agree(self):
        """The profit of the three profit and loss formats is the profit of the year in the balance sheet."""
        profit = self.values(self.report(PL1))['p1_20']
        self.assertEqual(self.values(self.report(PL2))['p2_22'], profit)
        self.assertEqual(self.values(self.report(MICRO_PL))['pm_h'], profit)
        options = self.env[BS]._om_normalize_options(dict(AS_AT))
        data = self.env[BS]._om_prepare(options)._om_compute(options)
        part = data['periods'][0]['parts']['k5_profit_loss']['earnings-current']
        self.assertEqual(part['amount'], profit)

    # ------------------------------------------------------------------
    # Identifiers
    # ------------------------------------------------------------------

    def test_company_number_and_utr(self):
        partner = self.company.partner_id
        partner.additional_identifiers = {'GB_CRN': '1234567', 'GB_UTR': '12345 67890'}
        self.assertEqual(partner.additional_identifiers['GB_CRN'], '01234567')
        self.assertEqual(partner.additional_identifiers['GB_UTR'], '1234567890')
        self.assertIn('01234567', self.report(BS, AS_AT)['subtitle'])
        with self.assertRaises(ValidationError):
            partner.additional_identifiers = {'GB_CRN': 'ABC'}
        person = self.env['res.partner'].create({'name': 'Dan Fixer', 'country_id': self.env.ref('base.uk').id})
        person.additional_identifiers = {'GB_NINO': 'ab 12 34 56 c'}
        self.assertEqual(person.additional_identifiers['GB_NINO'], 'AB123456C')
        with self.assertRaises(ValidationError):
            person.additional_identifiers = {'GB_NINO': 'GB123456A'}

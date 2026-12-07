from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_id_reports.models.ifrs_id import IndonesiaLayout

FP = 'om.ifrs.financial.position'
PL = 'om.ifrs.profit.loss'
CF = 'om.ifrs.cash.flow'
FY = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31'}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestIndonesiaStatements(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('id')
    @AccountTestInvoicingCommon.setup_chart_template('id')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_readonly') | cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        misc = cls.company_data['default_journal_misc']
        customer, vendor = cls.env['res.partner'].create([{'name': 'PT Sinar Jaya'}, {'name': 'CV Maju Bersama'}])

        def entry(date, label, lines):
            move = cls.env['account.move'].create({
                'move_type': 'entry', 'journal_id': misc.id, 'date': fields.Date.to_date(date), 'ref': label,
                'line_ids': [Command.create({'account_id': account.id, 'debit': debit, 'credit': credit,
                                             'partner_id': partner.id if partner else False, 'name': label})
                             for account, debit, credit, partner in lines],
            })
            move.action_post()
            return move

        entry('2026-01-02', 'Paid capital', [(cls.bank, 1000000000.0, 0.0, None),
                                             (ref('l10n_id_31100020'), 0.0, 1000000000.0, None)])
        entry('2026-01-10', 'Bank loan', [(cls.bank, 200000000.0, 0.0, None),
                                          (ref('l10n_id_22110010'), 0.0, 200000000.0, None)])
        entry('2026-02-01', 'Vehicle', [(ref('l10n_id_12210310'), 300000000.0, 0.0, None),
                                        (cls.bank, 0.0, 300000000.0, None)])
        entry('2026-03-01', 'Sale', [(ref('l10n_id_11210010'), 555000000.0, 0.0, customer),
                                     (ref('l10n_id_41000010'), 0.0, 500000000.0, None),
                                     (ref('l10n_id_21221010'), 0.0, 55000000.0, None)])
        entry('2026-03-05', 'Purchase', [(ref('l10n_id_51000010'), 300000000.0, 0.0, None),
                                         (ref('l10n_id_11210030'), 33000000.0, 0.0, None),
                                         (ref('l10n_id_21100010'), 0.0, 333000000.0, vendor)])
        entry('2026-12-31', 'Electricity accrued', [(ref('l10n_id_63110020'), 10000000.0, 0.0, None),
                                                    (ref('l10n_id_25110010'), 0.0, 10000000.0, None)])
        entry('2026-12-31', 'Depreciation', [(ref('l10n_id_67100040'), 37500000.0, 0.0, None),
                                             (ref('l10n_id_12281310'), 0.0, 37500000.0, None)])
        entry('2026-12-31', 'Interest', [(ref('l10n_id_91100010'), 12000000.0, 0.0, None),
                                         (cls.bank, 0.0, 12000000.0, None)])
        entry('2026-12-31', 'Income tax', [(ref('l10n_id_65110070'), 30000000.0, 0.0, None),
                                           (ref('l10n_id_21100014'), 0.0, 30000000.0, None)])

    def report(self, model, **extra):
        return self.env[model].om_get_report({**FY, **extra})

    def line(self, report, key):
        return next(line for line in report['lines'] if line['id'] == 'l-%s' % key)

    def test_layout_is_sound(self):
        """Each category sits on one line of each statement, each row has a label, and a company on the chart
        'id' gets the Indonesian layout."""
        self.assertEqual(IndonesiaLayout.problems(), [])
        self.assertIs(self.env['om.ifrs.report']._ifrs_layout_of(self.company), IndonesiaLayout)

    def test_mapping_of_the_indonesian_chart(self):
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(self.company)
        cases = [
            ('l10n_id_11110001', 'cash'), ('l10n_id_11210010', 'trade_receivables'),
            ('l10n_id_11210030', 'vat_assets'), ('l10n_id_11510030', 'current_tax_assets'),
            ('l10n_id_11410020', 'prepayments'), ('l10n_id_11300180', 'inventories'),
            ('l10n_id_12210200', 'ppe'), ('l10n_id_12281310', 'ppe'), ('l10n_id_12210700', 'intangibles'),
            ('l10n_id_21100010', 'trade_payables'), ('l10n_id_21210030', 'vat_liab'),
            ('l10n_id_21221010', 'vat_liab'), ('l10n_id_21100014', 'current_tax_liab'),
            ('l10n_id_25110120', 'accrued_expenses'),
            ('l10n_id_28110030', 'contract_liabilities'), ('l10n_id_22110010', 'c_borrowings'),
            ('l10n_id_31100020', 'share_capital'), ('l10n_id_31210010', 'statutory_reserve'),
            ('l10n_id_31510010', 'retained_earnings'), ('l10n_id_41000010', 'revenue'),
            ('l10n_id_61100010', 'employee'), ('l10n_id_65110070', 'income_tax'),
            ('l10n_id_91100010', 'finance_costs'), ('l10n_id_81100010', 'finance_income'),
            ('l10n_id_81100030', 'other_income'),
        ]
        for template, category in cases:
            with self.subTest(template=template):
                self.assertEqual(mapping.rule(self.chart.ref(template)), (category, 'chart'))
        # an account added with a code of the chart goes with the accounts of that code
        added = self.env['account.account'].with_company(self.company).create({
            'code': '25110130', 'name': 'Accrued Payable Audit Fee', 'account_type': 'liability_current'})
        self.assertEqual(mapping.rule(added, '25110130'), ('accrued_expenses', 'chart'))
        selling = self.chart.ref('l10n_id_66110250')
        self.assertEqual(mapping.function(selling, selling.code, 'other_expenses'), 'distribution')

    def test_financial_position(self):
        report = self.report(FP)
        expected = {
            'trade_receivables': 555000000.0, 'cta': 33000000.0, 'ppe': 262500000.0, 'cash': 888000000.0,
            'total_assets': 1738500000.0, 'trade_payables': 333000000.0, 'accrued_expenses': 10000000.0,
            'c_borrowings': 200000000.0, 'ctl': 85000000.0, 'share_capital': 1000000000.0,
            'retained_earnings': 110500000.0, 'total_el': 1738500000.0,
        }
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)
        self.assertEqual(self.line(report, 'cta')['name'], 'Prepaid taxes')
        self.assertIn('SAK', report['subtitle'])
        # current assets come first, equity last
        keys = [line['id'] for line in report['lines']]
        self.assertLess(keys.index('l-total_ca'), keys.index('l-total_nca'))
        self.assertLess(keys.index('l-total_cl'), keys.index('l-total_equity'))

    def test_bilingual_labels(self):
        """Printed in two languages, the lines carry the English and the Indonesian label."""
        self.env['res.lang']._activate_lang('id_ID')
        report = self.report(FP, labels='bilingual')
        self.assertEqual(self.line(report, 'cta')['name'], 'Prepaid taxes / Pajak dibayar di muka')
        self.assertIn('Laporan Posisi Keuangan', report['subtitle'])

    def test_profit_or_loss(self):
        report = self.report(PL)
        expected = {'revenue': 500000000.0, 'finance_costs': -12000000.0, 'pbt': 140500000.0,
                    'income_tax': -30000000.0, 'profit': 110500000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_cash_flow(self):
        """Accrued expenses and VAT are changes of the working capital, the income tax payable is no tax paid, and
        the cash at the end is the cash of the Statement of Financial Position."""
        report = self.report(CF)
        expected = {'cf_payables': 398000000.0, 'cf_prepayments': -33000000.0, 'cf_taxes': 0.0,
                    'cf_capex': -300000000.0, 'cf_borrowings': 200000000.0,
                    'cf_cash_end': 888000000.0}
        for key, amount in expected.items():
            with self.subTest(line=key):
                self.assertAlmostEqual(self.line(report, key)['values']['n'], amount)

    def test_rupiah_units(self):
        report = self.report(FP, amount_unit='units')
        self.assertIn('rounded to the rupiah', report['subtitle'])
        unit = self.env[FP]._ifrs_unit_choice()
        self.assertIn(['units', 'In rupiah'], unit['choices'])

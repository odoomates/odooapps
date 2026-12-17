from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_fr_reports.tests.common import french_books

MARCH = {
    'date_preset': 'custom',
    'date_from': '2026-03-01',
    'date_to': '2026-03-31',
    'target_move': 'posted',
}

APRIL = {
    'date_preset': 'custom',
    'date_from': '2026-04-01',
    'date_to': '2026-04-30',
    'target_move': 'posted',
}


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestFrenchTaxReturn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('fr')
    @AccountTestInvoicingCommon.setup_chart_template('fr_comp')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref(
            'account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.write({
            'vat': 'FR40303265045',
            'om_tax_return_period': 'monthly',
            'om_tax_return_first_month': '1',
            'om_tax_carry_credit': True,
            'fr_fiscal_closing_enabled': True,
        })
        cls.tax_report = cls.env.ref('l10n_fr_account.tax_report')
        french_books(cls.env, cls.company, 2026)

    def _new_return(self):
        return self.env['om.tax.return'].create({
            'company_id': self.company.id,
            'report_id': self.tax_report.id,
            'period_type': 'monthly',
            'date_from': '2026-03-01',
        })

    def _accountant(self):
        return self.env['res.users'].create({
            'name': 'French Tax Return Accountant',
            'login': 'french_tax_return_accountant',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('account.group_account_user').id,
            ])],
        })

    def _report(self, options=MARCH, source='auto'):
        return self.env['om.l10n.fr.ca3'].om_get_report({
            **options,
            'ca3_source': source,
            'hide_zero': False,
        })

    def _amount(self, report, box):
        return next(
            line['values']['tax']
            for line in report['lines']
            if line['id'] == 'l-%s' % box
        ) or 0.0

    def _prepare_return(self, tax_return):
        tax_return.action_compute()
        refund = tax_return.line_ids.filtered(
            lambda line: line.report_line_id.code == 'box_26_external')
        self.assertEqual(len(refund), 1)
        refund.base = 100.0
        tax_return.write({
            'reference': 'CA3-TEST-202603',
            'filing_date': '2026-04-20',
        })
        return tax_return

    def test_accountant_files_and_publishes_credit(self):
        accountant = self._accountant()
        self.assertTrue(accountant.has_group(
            'account.group_account_user'))
        self.assertFalse(accountant.has_group(
            'account.group_account_manager'))

        tax_return = self._prepare_return(
            self._new_return().with_user(accountant))

        lock_date = self.company.tax_lock_date

        self.assertIs(tax_return.action_file(), True)
        self.assertEqual(tax_return.state, 'filed')
        self.assertEqual(self.company.tax_lock_date, lock_date)
        self.assertFalse(tax_return.closing_move_ids)

        external = self.env['account.report.external.value'].search([
            ('om_tax_return_id', '=', tax_return.id),
            ('target_report_expression_id.report_line_id.code',
             '=', 'box_22'),
        ])
        self.assertEqual(len(external), 1)
        self.assertEqual(external.value, 634.0)
        self.assertEqual(external.date,
                         fields.Date.to_date('2026-04-01'))

        april = self._report(APRIL)
        self.assertEqual(self._amount(april, '22'), 634.0)
        self.assertEqual(self._amount(april, '27'), 634.0)

    def test_closed_credit_is_kept_with_a_draft_return(self):
        # March is closed and posted, its return is still a draft.
        self._new_return().action_compute()
        wizard = self.env['account.tax.closing.wizard'].create({
            'company_id': self.company.id,
            'date_from': '2026-03-01',
            'date_to': '2026-03-31',
            'journal_id': self.company_data['default_journal_misc'].id,
        })
        self.env['account.move'].browse(
            wizard.action_close()['res_id']).action_post()

        for enabled in (False, True):
            with self.subTest(french_closing=enabled):
                self.company.fr_fiscal_closing_enabled = enabled
                self.assertEqual(
                    self._amount(self._report(APRIL), '22'), 734.0)

    def test_ca3_data_sources(self):
        # Without a return, automatic mode reads the books.
        self.assertEqual(self._amount(self._report(), '27'), 734.0)

        with self.assertRaises(UserError):
            self._report(source='return')

        tax_return = self._prepare_return(self._new_return())

        books = self._report(source='books')
        automatic = self._report(source='auto')
        stored = self._report(source='return')

        self.assertEqual(self._amount(books, '26'), 0.0)
        self.assertEqual(self._amount(books, '27'), 734.0)

        for report in (automatic, stored):
            self.assertEqual(self._amount(report, '26'), 100.0)
            self.assertEqual(self._amount(report, '27'), 634.0)
            self.assertIn(tax_return.display_name, report['notice'])

        tax_return.action_file()

        automatic = self._report(source='auto')
        stored = self._report(source='return')

        for report in (automatic, stored):
            self.assertEqual(self._amount(report, '26'), 100.0)
            self.assertEqual(self._amount(report, '27'), 634.0)

        self.assertEqual(
            self._amount(self._report(source='books'), '27'), 734.0)

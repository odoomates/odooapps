from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAccountantBundle(TransactionCase):
    """What the bundle itself adds on top of the modules it installs."""

    def test_the_bundle_installs_the_accounting_modules(self):
        expected = {
            'accounting_pdf_reports', 'om_account_asset', 'om_account_budget', 'om_fiscal_year',
            'om_recurring_payments', 'om_account_daily_reports', 'om_account_followup', 'om_account_reconcile',
            'om_account_cash_forecast', 'om_account_check_printing', 'om_currency_rate_update',
            'om_currency_revaluation', 'om_account_bank_statement_import', 'om_spreadsheet_account',
            'om_spreadsheet_account_asset', 'om_spreadsheet_account_budget', 'om_spreadsheet_account_followup',
        }
        installed = set(self.env['ir.module.module'].search([
            ('name', 'in', list(expected)), ('state', '=', 'installed'),
        ]).mapped('name'))
        self.assertEqual(installed, expected)

    def test_the_accounting_groups_are_renamed(self):
        self.assertEqual(self.env.ref('account.group_account_user').name, 'Accountant')
        self.assertEqual(self.env.ref('account.group_account_manager').name, 'Advisor')
        self.assertEqual(self.env.ref('account.group_account_readonly').name, 'Auditor')
        # an advisor is an accountant, which the standard groups do not say
        self.assertIn(self.env.ref('account.group_account_user'),
                      self.env.ref('account.group_account_manager').implied_ids)

    def test_invoices_can_be_in_payment(self):
        self.assertEqual(self.env['account.move']._get_invoice_in_payment_state(), 'in_payment')

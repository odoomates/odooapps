from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestMenus(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Dynamic Reports may hide the PDF report menus (setting "Show Classic PDF Reports")
        cls.env['ir.config_parameter'].sudo().set_bool('om_dynamic_reports.show_pdf_reports', True)

    def test_accountant_sees_the_daily_work(self):
        accountant = new_test_user(
            self.env, login='menu_accountant', groups='account.group_account_user',
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
        visible = self.env['ir.ui.menu'].with_user(accountant)._visible_menu_ids()
        for xmlid in ('om_account_reconcile.menu_bank_reconciliation',
                      'om_account_reconcile.menu_open_items_reconciliation',
                      'om_account_reconcile.menu_move_line_match',
                      'om_account_budget.menu_account_budget',
                      'om_recurring_payments.menu_recurring_payment',
                      'om_account_cash_forecast.menu_cash_forecast_item',
                      'accounting_pdf_reports.menu_action_account_moves_ledger_general',
                      'accounting_pdf_reports.menu_account_report_bs',
                      'accounting_pdf_reports.menu_account_report'):
            self.assertIn(self.env.ref(xmlid).id, visible, xmlid)

    def test_bank_user_sees_the_bank_work(self):
        """Invoicing and Bank is a role of the user form: its menus are within reach, the journal entries are not."""
        bank_user = new_test_user(
            self.env, login='menu_bank_user', groups='account.group_account_basic',
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
        visible = self.env['ir.ui.menu'].with_user(bank_user)._visible_menu_ids()
        for xmlid in ('account.menu_finance_entries', 'om_account_reconcile.menu_bank_reconciliation'):
            self.assertIn(self.env.ref(xmlid).id, visible, xmlid)
        self.assertNotIn(self.env.ref('account.account_transactions_menu').id, visible)

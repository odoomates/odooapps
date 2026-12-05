from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestMenus(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Dynamic Reports may hide the PDF report menus (setting "Show Classic PDF Reports")
        cls.env['ir.config_parameter'].sudo().set_bool('om_dynamic_reports.show_pdf_reports', True)

    def test_no_two_menus_share_a_place(self):
        """ Menus with the same sequence under the same parent come in no given order. """
        roots = self.env.ref('account.menu_finance')
        menus = self.env['ir.ui.menu'].search([('id', 'child_of', roots.ids)])
        # the menus of our modules only: Odoo's own (e.g. the reports of two localizations) are not ours to order
        modules = self.env['ir.module.module'].search([('state', '=', 'installed'), ('author', 'ilike', 'Odoo Mates')])
        ours = self.env['ir.model.data'].search([
            ('model', '=', 'ir.ui.menu'), ('res_id', 'in', menus.ids), ('module', 'in', modules.mapped('name')),
        ])
        for menu in self.env['ir.ui.menu'].browse(ours.mapped('res_id')):
            clashes = menu.parent_id.child_id.filtered(lambda other: other != menu and other.sequence == menu.sequence)
            self.assertFalse(clashes, '%s shares its place with %s' % (menu.complete_name, clashes.mapped('name')))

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

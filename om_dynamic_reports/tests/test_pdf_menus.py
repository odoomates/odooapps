import importlib.util
from unittest.mock import patch

from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import file_path

from odoo.addons.base.models.ir_ui_menu import IrUiMenu as BaseIrUiMenu

PARAM = 'om_dynamic_reports.show_pdf_reports'
PDF_MENUS = (
    'accounting_pdf_reports.menu_account_report_bs',
    'accounting_pdf_reports.menu_account_report_pl',
    'accounting_pdf_reports.menu_account_report_cash_flow',
    'accounting_pdf_reports.menu_account_report',
    'accounting_pdf_reports.menu_general_ledger',
    'accounting_pdf_reports.menu_general_balance_report',
    'accounting_pdf_reports.menu_print_journal',
    'accounting_pdf_reports.menu_partner_ledger',
    'accounting_pdf_reports.menu_aged_trial_balance',
    'accounting_pdf_reports.menu_aged_receivable',
    'accounting_pdf_reports.menu_aged_payable',
)
PARTNER_PDF_MENUS = PDF_MENUS[7:]


@tagged('post_install', '-at_install')
class TestPdfReportMenus(TransactionCase):
    """ "Show Classic PDF Reports" off: the Reporting menu shows the dynamic reports, not the PDF reports doing
    the same. Only the menus go: the actions and the reports stay. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.auditor = new_test_user(cls.env, login='pdf_menu_auditor', groups='account.group_account_readonly',
                                    company_id=company.id, company_ids=[Command.set(company.ids)])
        cls.billing = new_test_user(cls.env, login='pdf_menu_billing', groups='account.group_account_invoice',
                                    company_id=company.id, company_ids=[Command.set(company.ids)])

    def _set(self, show):
        settings = self.env['res.config.settings'].create({})
        settings.om_show_pdf_reports = show
        settings.execute()

    def _visible(self, user, xmlids):
        visible = self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()
        return {xmlid for xmlid in xmlids if self.env.ref(xmlid).id in visible}

    def test_setting_off_hides_the_pdf_menus(self):
        self._set(False)
        self.assertFalse(self.env['ir.config_parameter'].get_bool(PARAM))
        self.assertFalse(self._visible(self.auditor, PDF_MENUS))
        self.assertEqual(self._visible(self.auditor, ('om_dynamic_reports.menu_balance_sheet',
                                                      'om_dynamic_reports.menu_general_ledger',
                                                      'account.account_reports_legal_statements_menu',
                                                      'accounting_pdf_reports.menu_account_report_annual')),
                         {'om_dynamic_reports.menu_balance_sheet', 'om_dynamic_reports.menu_general_ledger',
                          'account.account_reports_legal_statements_menu',
                          'accounting_pdf_reports.menu_account_report_annual'},
                         "a report without a dynamic one keeps its menu and its folder")
        self.assertFalse(self._visible(self.auditor, ('accounting_pdf_reports.menu_finance_audit_reports',)),
                         "a folder left empty goes too")
        # the groups of the menus still apply: the invoicing user sees the dynamic partner reports only
        self.assertFalse(self._visible(self.billing, PARTNER_PDF_MENUS))
        self.assertEqual(self._visible(self.billing, ('om_dynamic_reports.menu_partner_ledger',
                                                      'om_dynamic_reports.menu_balance_sheet')),
                         {'om_dynamic_reports.menu_partner_ledger'})
        # the reports themselves still open
        action = self.env.ref('accounting_pdf_reports.menu_general_ledger').action
        wizard = self.env[action.res_model].with_user(self.auditor).with_context(active_model=action.res_model).create({})
        self.assertEqual(wizard.check_report()['type'], 'ir.actions.report')

    def test_setting_on_shows_the_pdf_menus(self):
        self._set(True)
        self.assertEqual(self._visible(self.auditor, PDF_MENUS), set(PDF_MENUS))
        self.assertEqual(self._visible(self.billing, PDF_MENUS), set(PARTNER_PDF_MENUS))

    def test_menus_follow_the_setting_at_once(self):
        """ The visible menus are cached: changing the setting must not leave the old menus. """
        self._set(True)
        self.assertEqual(self._visible(self.auditor, PDF_MENUS), set(PDF_MENUS))
        self._set(False)
        self.assertFalse(self._visible(self.auditor, PDF_MENUS))
        self._set(True)
        self.assertEqual(self._visible(self.auditor, PDF_MENUS), set(PDF_MENUS))

    def test_menus_of_a_user_are_not_shared_with_the_same_groups(self):
        """ A module below this one may hide a menu for some users only: another user with the same groups still
        sees it, whoever asks first. """
        self._set(False)
        company = self.env.company
        restricted, other = (
            new_test_user(self.env, login=login, groups='account.group_account_readonly',
                          company_id=company.id, company_ids=[Command.set(company.ids)])
            for login in ('pdf_menu_restricted', 'pdf_menu_other'))
        self.assertEqual(restricted._get_group_ids(), other._get_group_ids())
        menu = self.env.ref('om_dynamic_reports.menu_balance_sheet')
        visible_menu_ids = BaseIrUiMenu._visible_menu_ids

        def _visible_menu_ids(menus, debug=False):
            # a module hiding a menu for one user, as a restriction of menus by user does
            visible = visible_menu_ids(menus, debug)
            return visible - {menu.id} if menus.env.user == restricted else visible

        Menu = self.env['ir.ui.menu']
        self.addCleanup(self.env.transaction.invalidate_ormcache)
        with patch.object(BaseIrUiMenu, '_visible_menu_ids', _visible_menu_ids):
            for first, second in ((restricted, other), (other, restricted)):
                self.env.transaction.invalidate_ormcache()
                visible = {user: Menu.with_user(user)._visible_menu_ids() for user in (first, second)}
                self.assertNotIn(menu.id, visible[restricted], "the menu is hidden for the restricted user")
                self.assertIn(menu.id, visible[other], "the other user keeps the menu")

    def test_dynamic_reports_come_first(self):
        reporting = self.env.ref('account.menu_finance_reports')
        # Odoo hides an empty folder, e.g. the one of a localization whose reports are not installed
        visible = self.env['ir.ui.menu']._visible_menu_ids()
        shown = reporting.child_id.filtered(lambda menu: menu.id in visible)
        first = shown.sorted(lambda menu: (menu.sequence, menu.id))[:1]
        self.assertEqual(first, self.env.ref('om_dynamic_reports.menu_dynamic_reports'))

    def test_upgrade_keeps_the_pdf_menus(self):
        """ A database using the module before the setting keeps its menus: the migration turns it on, once. """
        spec = importlib.util.spec_from_file_location(
            'om_dynamic_reports_migration_1_3_8', file_path('om_dynamic_reports/migrations/1.3.8/post-migrate.py'))
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        params = self.env['ir.config_parameter'].sudo()
        params.search([('key', '=', PARAM)]).unlink()
        migration.migrate(self.env.cr, '20.0.1.3.7')
        self.env.invalidate_all()
        self.assertTrue(params.get_bool(PARAM))
        self.assertEqual(self._visible(self.auditor, PDF_MENUS), set(PDF_MENUS))
        # run again after the user turned it off: the choice stays
        self._set(False)
        migration.migrate(self.env.cr, '20.0.1.3.7')
        self.env.invalidate_all()
        self.assertFalse(params.get_bool(PARAM))
        self.assertFalse(self._visible(self.auditor, PDF_MENUS))

from odoo import api, models, tools
from odoo.tools import str2bool

SHOW_PDF_REPORTS_PARAM = 'om_dynamic_reports.show_pdf_reports'

# The classic (PDF) report menus of the Reporting menu that have a dynamic report doing the same, by xml id:
# {PDF report menu: dynamic report menus}. A PDF menu is hidden only when the user sees all its dynamic menus,
# so a module that is not installed, or a report the user may not open, never takes a report away.
PDF_REPORT_MENUS = {
    'accounting_pdf_reports.menu_account_report_bs': ('om_dynamic_reports.menu_balance_sheet',),
    'accounting_pdf_reports.menu_account_report_pl': ('om_dynamic_reports.menu_profit_loss',),
    'accounting_pdf_reports.menu_account_report_cash_flow': ('om_dynamic_reports.menu_cash_flow',),
    'accounting_pdf_reports.menu_account_report': ('om_dynamic_reports.menu_tax_report',),
    'accounting_pdf_reports.menu_general_ledger': ('om_dynamic_reports.menu_general_ledger',),
    'accounting_pdf_reports.menu_general_balance_report': ('om_dynamic_reports.menu_trial_balance',),
    'accounting_pdf_reports.menu_print_journal': ('om_dynamic_reports.menu_journal_audit',),
    'accounting_pdf_reports.menu_partner_ledger': ('om_dynamic_reports.menu_partner_ledger',),
    'accounting_pdf_reports.menu_aged_trial_balance': (
        'om_dynamic_reports.menu_aged_receivable', 'om_dynamic_reports.menu_aged_payable',
    ),
    'accounting_pdf_reports.menu_aged_receivable': ('om_dynamic_reports.menu_aged_receivable',),
    'accounting_pdf_reports.menu_aged_payable': ('om_dynamic_reports.menu_aged_payable',),
    'om_account_daily_reports.menu_daybook': ('om_dynamic_reports.menu_day_book',),
    'om_account_daily_reports.menu_cashbook': ('om_dynamic_reports.menu_cash_book',),
    'om_account_daily_reports.menu_bankbook': ('om_dynamic_reports.menu_bank_book',),
    'om_account_asset.menu_asset_depreciation_schedule': ('om_dynamic_reports_asset.menu_depreciation_schedule',),
}


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    @tools.ormcache('frozenset(self.env.user._get_group_ids())', 'debug')
    def _visible_menu_ids(self, debug=False):
        """ Without "Show Classic PDF Reports", the PDF report menus that have a dynamic report are hidden, and
        a folder left without a menu goes too. Only the menus: the reports and their actions stay. The setting
        is a config parameter: writing it clears the cache of this method. """
        visible = super()._visible_menu_ids(debug)
        if str2bool(self.env['ir.config_parameter'].sudo().get_param(SHOW_PDF_REPORTS_PARAM, 'False'), False):
            return visible
        hidden = self._om_hidden_pdf_report_menu_ids(visible)
        if not hidden:
            return visible
        visible = visible - hidden
        # rebuild the folders: a menu with an action and its ancestors, as the core does
        kept = set()
        for menu in self.sudo().browse(visible):
            if not menu.action:
                continue
            while menu and menu.id in visible and menu.id not in kept:
                kept.add(menu.id)
                menu = menu.parent_id
        return frozenset(kept)

    @api.model
    def _om_hidden_pdf_report_menu_ids(self, visible):
        to_id = self.env['ir.model.data']._xmlid_to_res_id
        hidden = set()
        for pdf_menu, dynamic_menus in PDF_REPORT_MENUS.items():
            pdf_id = to_id(pdf_menu, raise_if_not_found=False)
            if pdf_id not in visible:
                continue
            if all(to_id(menu, raise_if_not_found=False) in visible for menu in dynamic_menus):
                hidden.add(pdf_id)
        return hidden

import json

from odoo import models

PDF_SCHEDULE_MENU = 'om_account_asset.menu_asset_depreciation_schedule'
DYNAMIC_SCHEDULE_MENU = 'om_dynamic_reports_asset.menu_depreciation_schedule'


class SpreadsheetDashboard(models.Model):
    _inherit = 'spreadsheet.dashboard'

    def _om_asset_schedule_menu(self):
        """ The Depreciation Schedule menu a figure linked to the PDF schedule opens: the dynamic report when the
        user sees its menu (the PDF menu is hidden without "Show Classic PDF Reports"), else the PDF one. """
        menu_id = self.env['ir.model.data']._xmlid_to_res_id(DYNAMIC_SCHEDULE_MENU, raise_if_not_found=False)
        if menu_id and menu_id in self.env['ir.ui.menu']._visible_menu_ids():
            return DYNAMIC_SCHEDULE_MENU
        return PDF_SCHEDULE_MENU

    def _om_link_asset_schedule(self, snapshot):
        menu = self._om_asset_schedule_menu()
        if menu != PDF_SCHEDULE_MENU:
            for link in (snapshot.get('odooLinkReferences') or {}).values():
                if isinstance(link, dict) and link.get('odooMenuId') == PDF_SCHEDULE_MENU:
                    link['odooMenuId'] = menu
        return snapshot

    def _get_serialized_readonly_dashboard(self):
        body = super()._get_serialized_readonly_dashboard()
        if PDF_SCHEDULE_MENU not in body:
            return body
        data = json.loads(body)
        self._om_link_asset_schedule(data['snapshot'])
        return json.dumps(data)

    def _get_sample_dashboard(self):
        sample = super()._get_sample_dashboard()
        if sample:
            self._om_link_asset_schedule(sample)
        return sample

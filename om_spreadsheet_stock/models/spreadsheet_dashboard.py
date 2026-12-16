import json

from odoo import models
from odoo.tools import file_open

EXPIRY_FILE = 'om_spreadsheet_stock/data/files/expiring_lots.json'


class SpreadsheetDashboard(models.Model):
    _inherit = 'spreadsheet.dashboard'

    def _get_serialized_readonly_dashboard(self):
        data = super()._get_serialized_readonly_dashboard()
        if self._om_show_expiring_lots():
            data = json.loads(data)
            self._om_add_expiring_lots(data['snapshot'])
            data = json.dumps(data)
        return data

    def _om_show_expiring_lots(self):
        """ The expiration dates are an option of the Inventory app: without it, the lots have no such field and the
        dashboard has no card for it """
        return (
            self == self.env.ref('om_spreadsheet_stock.dashboard_warehouse_operations', raise_if_not_found=False)
            and 'expiration_date' in self.env['stock.quant']._fields
        )

    def _om_add_expiring_lots(self, snapshot):
        """ Add the card of the expiring lots, with the sheet and the data sources it reads """
        with file_open(EXPIRY_FILE) as file:
            expiry = json.load(file)
        snapshot['sheets'][0]['figures'] += expiry['figures']
        snapshot['sheets'] += expiry['sheets']
        for key in ('pivots', 'lists', 'odooLinkReferences'):
            snapshot[key].update(expiry[key])

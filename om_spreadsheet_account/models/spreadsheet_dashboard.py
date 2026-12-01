import json

from odoo import fields, models


class SpreadsheetDashboard(models.Model):
    _inherit = 'spreadsheet.dashboard'

    def _get_serialized_readonly_dashboard(self):
        """ The dashboard with the current fiscal year of the company, which the Fiscal Year option of the date
        filters reads. """
        data = json.loads(super()._get_serialized_readonly_dashboard())
        dates = self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self))
        data['current_fiscal_year_start'] = fields.Date.to_string(dates['date_from'])
        data['current_fiscal_year_end'] = fields.Date.to_string(dates['date_to'])
        return json.dumps(data)

from odoo import fields, models

from odoo.addons.om_cost_sheet.models.om_cost_sheet import COST_TYPES


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    om_cost_type = fields.Selection(
        COST_TYPES, string="Kind of Cost",
        help="Where the cost counts against the estimate. Empty follows what it is: timesheets are labour, services "
             "bought are subcontracting, goods are material and work orders are machine.")

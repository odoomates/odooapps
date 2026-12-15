from odoo import fields, models

from .om_stock_negative import POLICIES


class StockLocation(models.Model):
    _inherit = 'stock.location'

    om_negative_policy = fields.Selection(
        POLICIES, 'Negative Stock',
        help="For the location and the locations inside it, when the product and its category have no policy.\n"
             "Empty: the policy of the parent location, the warehouse or the company.")

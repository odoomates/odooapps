from odoo import fields, models

from .om_stock_negative import POLICIES


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    om_negative_policy = fields.Selection(
        POLICIES, 'Negative Stock',
        help="Used when the product, its category and the location have no policy.\n"
             "Empty: the policy of the company.")

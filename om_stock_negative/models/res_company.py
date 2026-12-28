from odoo import fields, models

from .om_stock_negative import POLICIES


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_negative_policy = fields.Selection(
        POLICIES, 'Negative Stock', default='warn', required=True,
        help="Used when the product, its category, the location and the warehouse have no policy.")

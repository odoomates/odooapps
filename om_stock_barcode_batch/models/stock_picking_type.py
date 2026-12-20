from odoo import fields, models


class StockPickingType(models.Model):
    _inherit = 'stock.picking.type'

    om_barcode_cluster = fields.Boolean(
        string="Cluster Picking",
        help="When a batch is picked in the Barcode app, each order has its own box: the box is scanned after each "
             "product, so the products are sorted by order while picking.")

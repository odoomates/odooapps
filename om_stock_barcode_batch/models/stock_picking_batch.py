from odoo import fields, models


class StockPickingBatch(models.Model):
    _inherit = 'stock.picking.batch'

    om_barcode_box_count = fields.Integer(
        string="New Picking Boxes", copy=False, readonly=True, help="Boxes made by scanning a new label.")

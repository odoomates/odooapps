from odoo import fields, models


class StockPackage(models.Model):
    _inherit = 'stock.quant.package'

    # On the box and not only on the order: two pickers who give one box to two orders write the same row, so the
    # second one is refused.
    om_barcode_picking_id = fields.Many2one(
        'stock.picking', string="Picked For", copy=False, readonly=True, index='btree_not_null',
        help="The order this box is filled for in a cluster picking.")

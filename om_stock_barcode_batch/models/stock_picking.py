from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    om_barcode_box_id = fields.Many2one(
        'stock.quant.package', string="Picking Box", copy=False, readonly=True, index='btree_not_null',
        help="The box that takes the products of this order in a cluster picking.")

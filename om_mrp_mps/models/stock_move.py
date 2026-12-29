from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    om_mps_order_id = fields.Many2one(
        'om.mps.order', 'Order of the Material Plan', index='btree_not_null', readonly=True)

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        return [*super()._prepare_merge_moves_distinct_fields(), 'om_mps_order_id']

from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    om_mps_order_id = fields.Many2one(
        'om.mps.order', 'Order of the Material Plan', index='btree_not_null', readonly=True, copy=False)

    def _get_backorder_mo_vals(self):
        return {**super()._get_backorder_mo_vals(), 'om_mps_order_id': self.om_mps_order_id.id}

    def _get_move_finished_values(
            self, product_id, product_uom_qty, product_uom, operation_id=False, byproduct_id=False, cost_share=0):
        vals = super()._get_move_finished_values(
            product_id, product_uom_qty, product_uom, operation_id=operation_id, byproduct_id=byproduct_id,
            cost_share=cost_share)
        # a by-product is not what the order was made for
        if not byproduct_id:
            vals['om_mps_order_id'] = self.om_mps_order_id.id
        return vals

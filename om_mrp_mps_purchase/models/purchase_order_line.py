from odoo import fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    om_mps_order_id = fields.Many2one(
        'om.mps.order', 'Order of the Material Plan', index='btree_not_null', readonly=True, copy=False)

    def _find_candidate(self, product_id, product_qty, product_uom, location_id, name, origin, company_id, values):
        """ Each order of the plan has its own line, with its own date. """
        if values.get('om_mps_order_id'):
            return self.browse()
        lines = self.filtered(lambda line: not line.om_mps_order_id)
        return super(PurchaseOrderLine, lines)._find_candidate(
            product_id, product_qty, product_uom, location_id, name, origin, company_id, values)

    def _prepare_purchase_order_line_from_procurement(
            self, product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values, po):
        vals = super()._prepare_purchase_order_line_from_procurement(
            product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values, po)
        if values.get('om_mps_order_id'):
            vals['om_mps_order_id'] = values['om_mps_order_id'].id
        return vals

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        vals = super()._prepare_stock_move_vals(picking, price_unit, product_uom_qty, product_uom)
        vals['om_mps_order_id'] = self.om_mps_order_id.id
        return vals

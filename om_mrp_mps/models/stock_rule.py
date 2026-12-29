from odoo import models


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_custom_move_fields(self):
        return [*super()._get_custom_move_fields(), 'om_mps_order_id']

    def _prepare_mo_vals(
            self, product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values, bom):
        vals = super()._prepare_mo_vals(
            product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values, bom)
        if values.get('om_mps_order_id'):
            vals['om_mps_order_id'] = values['om_mps_order_id'].id
        return vals

from odoo import models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def write(self, vals):
        res = super().write(vals)
        if not vals.keys().isdisjoint({'state', 'qty_producing', 'product_qty', 'priority', 'lot_producing_ids'}):
            self.env['om.mrp.shop.floor']._notify(self.workorder_ids.workcenter_id)
        return res

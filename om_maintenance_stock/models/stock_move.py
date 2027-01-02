from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    maintenance_request_id = fields.Many2one('maintenance.request', readonly=True,
                                             index='btree_not_null', ondelete='set null')
    maintenance_part_id = fields.Many2one('om.maintenance.request.part', readonly=True,
                                          index='btree_not_null', ondelete='set null')
    maintenance_unit_cost = fields.Float(string="Part Cost", digits='Product Price', readonly=True, copy=False,
                                         aggregator=None, groups="maintenance.group_equipment_manager")

    @api.depends('maintenance_request_id.name')
    def _compute_reference(self):
        res = super()._compute_reference()
        for move in self:
            if move.maintenance_request_id and not move.reference:
                move.reference = move.maintenance_request_id.name
        return res

    def _maintenance_cost(self):
        """ Cost of the parts of these moves, returns deducted. With inventory valuation it is the value of the
        moves, otherwise the cost of the product when the part was used. """
        cost = 0.0
        for move in self.sudo():
            if move.state != 'done':
                continue
            if 'value' in move._fields and move.product_id.is_storable:
                amount = abs(move.value)
            else:
                amount = move.maintenance_unit_cost * move.quantity_product_uom
            cost += -amount if move.origin_returned_move_id else amount
        return cost

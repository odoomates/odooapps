from odoo import api, fields, models


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    om_reservation_sharing = fields.Selection([
        ('first', 'First Come, First Served'),
        ('priority', 'By Priority Rules'),
        ('proportion', 'In Proportion to the Demand'),
    ], 'Short Stock', default='first', required=True,
        help="Who gets the stock when there is not enough for the waiting orders.\n"
             "First Come, First Served: the order of Odoo, starred first, then by date.\n"
             "By Priority Rules: the orders with the most points first.\n"
             "In Proportion to the Demand: each order gets its share; the points decide who gets the units left "
             "by the rounding.")
    om_reservation_used = fields.Boolean(
        'Uses Advanced Reservation', readonly=True, copy=False,
        help="Set by itself with the first hold, kept-back quantity or rule to share the stock. Until then, the "
             "reservation of Odoo is not changed.")

    @api.model_create_multi
    def create(self, vals_list):
        warehouses = super().create(vals_list)
        warehouses.filtered(lambda wh: wh.om_reservation_sharing != 'first')._om_reservation_set_used()
        return warehouses

    def write(self, vals):
        res = super().write(vals)
        if vals.get('om_reservation_sharing', 'first') != 'first':
            self._om_reservation_set_used()
        return res

    def _om_reservation_set_used(self):
        self.sudo().filtered(lambda wh: not wh.om_reservation_used).om_reservation_used = True

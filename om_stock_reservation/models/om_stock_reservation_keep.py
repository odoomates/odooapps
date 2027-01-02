from odoo import api, fields, models


class OmStockReservationKeep(models.Model):
    _name = 'om.stock.reservation.keep'
    _description = 'Kept-back Quantity'
    _order = 'warehouse_id, product_id, id'
    _rec_name = 'product_id'
    _check_company_auto = True

    product_id = fields.Many2one(
        'product.product', required=True, index=True, ondelete='cascade', check_company=True,
        domain="[('is_storable', '=', True)]")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.user._get_default_warehouse_id())
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True)
    location_id = fields.Many2one(related='warehouse_id.lot_stock_id', string='Stock Location', store=True)
    quantity = fields.Float(
        digits='Product Unit', required=True,
        help="This quantity stays free in the warehouse: an order that may not use it only reserves what is above.")
    picking_type_ids = fields.Many2many(
        'stock.picking.type', string='Only for Operations', check_company=True,
        domain="[('warehouse_id', '=', warehouse_id)]",
        help="Operation types that may reserve this quantity. In a delivery in several steps, choose the first step.")
    is_restricted = fields.Boolean(compute='_compute_is_restricted', store=True)
    note = fields.Char()

    _quantity_positive = models.Constraint('CHECK(quantity > 0)', "The quantity to keep back must be positive.")

    @api.model
    def _get_channel_fields(self):
        """ The fields that say who may use the quantity. Nobody when they are all empty. """
        return ['picking_type_ids']

    @api.depends(lambda self: self._get_channel_fields())
    def _compute_is_restricted(self):
        for keep in self:
            keep.is_restricted = any(keep[name] for name in self._get_channel_fields())

    @api.model_create_multi
    def create(self, vals_list):
        keeps = super().create(vals_list)
        keeps.warehouse_id._om_reservation_set_used()
        self.env['product.product'].invalidate_model(['free_qty'])
        return keeps

    def write(self, vals):
        res = super().write(vals)
        if 'warehouse_id' in vals:
            self.warehouse_id._om_reservation_set_used()
        self.env['product.product'].invalidate_model(['free_qty'])
        return res

    def _is_for(self, move):
        """ Whether the move belongs to a channel this quantity is kept for. """
        self.ensure_one()
        return move.picking_type_id in self.picking_type_ids

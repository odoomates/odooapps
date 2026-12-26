from odoo import api, fields, models


class OmStockReservationLog(models.Model):
    _name = 'om.stock.reservation.log'
    _description = 'Reservation Log'
    _order = 'id desc'
    _rec_name = 'product_id'

    date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True, index=True)
    user_id = fields.Many2one('res.users', readonly=True)
    action = fields.Selection([
        ('move', 'Reservation Moved'),
        ('share', 'Stock Shared Again'),
        ('kept', 'Kept-back Stock Used'),
        ('by_hand', 'Promised Stock Taken by Hand'),
        ('hold', 'Stock Held'),
        ('used', 'Hold Used by an Order'),
        ('released', 'Hold Released'),
        ('expired', 'Hold Expired'),
        ('lost', 'Hold Lowered: Stock Gone'),
    ], required=True, readonly=True)
    product_id = fields.Many2one('product.product', required=True, readonly=True, index=True, ondelete='cascade')
    quantity = fields.Float(digits='Product Unit', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    warehouse_id = fields.Many2one('stock.warehouse', readonly=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    source = fields.Char('From', readonly=True)
    target = fields.Char('To', readonly=True)
    reason = fields.Char(readonly=True)

    @api.model
    def _log(self, action, product, warehouse, quantity, source=None, target=None, reason=None):
        """ `source` and `target` are moves or holds. """
        return self.sudo().create({
            'action': action,
            'user_id': self.env.uid,
            'product_id': product.id,
            'warehouse_id': warehouse.id,
            'company_id': warehouse.sudo().company_id.id,
            'quantity': quantity,
            'source': source._om_reservation_label() if source else False,
            'target': target._om_reservation_label() if target else False,
            'reason': reason,
        })

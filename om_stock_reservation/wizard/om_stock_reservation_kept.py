from odoo import fields, models


class OmStockReservationKept(models.TransientModel):
    _name = 'om.stock.reservation.kept'
    _description = 'Use Kept-back Stock'

    picking_id = fields.Many2one('stock.picking', 'Transfer', required=True, readonly=True)
    reason = fields.Char(required=True)

    def action_confirm(self):
        self.ensure_one()
        self.picking_id._om_reservation_use_kept(self.reason)
        return {'type': 'ir.actions.act_window_close'}

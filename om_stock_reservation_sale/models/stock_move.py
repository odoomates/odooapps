from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _om_reservation_sale_orders(self):
        """ The sales orders these goods are for, also for the first step of a delivery. """
        self.ensure_one()
        move = self.sudo()
        return move.sale_line_id.order_id or move.reference_ids.sale_ids

    def _om_reservation_partner(self):
        return super()._om_reservation_partner() or self._om_reservation_sale_orders().partner_shipping_id[:1]

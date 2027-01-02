from odoo import models


class OmStockReservationKeep(models.Model):
    _inherit = 'om.stock.reservation.keep'

    def _is_for_website(self, website):
        """ Whether the orders of the website may reserve this quantity: see `_is_for`. """
        self.ensure_one()
        warehouse = self.warehouse_id
        first_step = warehouse.out_type_id if warehouse.delivery_steps == 'ship_only' else warehouse.pick_type_id
        return first_step in self.picking_type_ids or website.salesteam_id in self.team_ids

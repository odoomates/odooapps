from odoo import api, models


class PosPrepOrder(models.Model):
    _inherit = 'pos.prep.order'

    @api.model
    def update_last_order_change(self, order):
        result = super().update_last_order_change(order)
        order._om_kitchen_touch()
        return result

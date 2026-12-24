from odoo import models


class OmPosKitchenTicket(models.Model):
    _inherit = 'om.pos.kitchen.ticket'

    def _kitchen_changed(self, ready_lines=None):
        result = super()._kitchen_changed(ready_lines)
        self.order_id._om_board_sync()
        return result


class OmPosKitchenLine(models.Model):
    _inherit = 'om.pos.kitchen.line'

    def _om_board_state(self):
        """ What the stage of a dish means for the customer. A screen without a ready stage has only one end:
        its dish is then ready, and the counter hands it out. """
        self.ensure_one()
        ready = self.screen_id.stage_ids.filtered('is_ready')[:1]
        if self.done:
            return 'collected' if ready and ready != self.screen_id.stage_ids[-1:] else 'ready'
        if ready and (self.stage_id == ready or ready._is_before(self.stage_id)):
            return 'ready'
        return 'preparing'

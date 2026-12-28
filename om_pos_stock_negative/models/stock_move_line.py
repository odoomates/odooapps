from odoo import models


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    def _om_negative_get_policy(self, company):
        self.ensure_one()
        config = self.picking_id.sudo().pos_session_id.config_id
        if config:
            return config._om_negative_get_policy(self.product_id, self.location_id, company)
        return super()._om_negative_get_policy(company)

from odoo import api, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _om_pos_stock_location(self, config):
        """The stock location whose quantities the product cards show, or nothing.

        Only when the config shows stock on cards: the source location of the
        operation type of the Point of Sale.
        """
        if not config or len(config) != 1 or 'qty_available' not in self._fields:
            return None
        if config.om_ui_style != 'modern' or not config.om_ui_card_stock:
            return None
        return config.picking_type_id.default_location_src_id or None

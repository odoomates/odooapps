from odoo import api, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _om_pos_config(self, config):
        if isinstance(config, int) and config:
            config = self.env['pos.config'].browse(config)
        if not isinstance(config, models.BaseModel) or config._name != 'pos.config' or len(config) != 1:
            return None
        return config

    @api.model
    def _om_pos_stock_location(self, config):
        """The stock location whose quantities the product cards show, or nothing.

        Only when the config shows stock on cards: the source location of the
        operation type of the Point of Sale.
        """
        config = self._om_pos_config(config)
        if not config or 'qty_available' not in self._fields:
            return None
        if config.om_ui_style != 'modern' or not config.om_ui_card_stock:
            return None
        return config.picking_type_id.default_location_src_id or None

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields_list = super()._load_pos_data_fields(config_id)
        config = self._om_pos_config(config_id)
        if fields_list and config and config.om_ui_style != 'stock':
            # favourite star and favourites row of the product screen
            fields_list.append('is_favorite')
            if self._om_pos_stock_location(config):
                fields_list.append('qty_available')
        return fields_list

    def _load_pos_data(self, data):
        records = self
        location = self._om_pos_stock_location(data['pos.config']['data'][0]['id'])
        if location:
            # qty_available is computed for all the products at once (one grouped
            # query on the quants), in the location of the POS.
            records = self.with_context(location=location.id)
        return super(ProductProduct, records)._load_pos_data(data)

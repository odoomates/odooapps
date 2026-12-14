from odoo import api, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _om_pos_stock_location(self, config):
        """The stock location whose quantities the product cards show, or nothing.

        Only when the config shows stock on cards and Inventory is linked to the
        Point of Sale (pos_stock): the source location of the POS operation type.
        """
        if isinstance(config, int):
            config = self.env['pos.config'].browse(config)
        if not isinstance(config, models.BaseModel) or config._name != 'pos.config' or len(config) != 1:
            return None
        if 'qty_available' not in self._fields or 'picking_type_id' not in config._fields:
            return None
        if config.om_ui_style != 'modern' or not config.om_ui_card_stock:
            return None
        return config.picking_type_id.default_location_src_id or None

    @api.model
    def _load_pos_data_fields(self, config):
        fields_list = super()._load_pos_data_fields(config)
        if fields_list and self._om_pos_stock_location(config):
            fields_list.append('qty_available')
        return fields_list

    @api.model
    def _load_pos_data_read(self, records, config):
        location = self._om_pos_stock_location(config)
        if location:
            # qty_available is computed for the whole recordset at once (one grouped
            # query on the quants), in the location of the POS.
            records = records.with_context(location=location.id)
        return super()._load_pos_data_read(records, config)

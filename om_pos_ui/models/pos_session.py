from odoo import models


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _loader_params_pos_category(self):
        params = super()._loader_params_pos_category()
        fields_list = params['search_params']['fields']
        for name in ('om_icon', 'sequence'):
            if name not in fields_list:
                fields_list.append(name)
        return params

    def _loader_params_product_product(self):
        params = super()._loader_params_product_product()
        config = self.config_id
        if config.om_ui_style == 'stock':
            return params
        fields_list = params['search_params']['fields']
        # favourite star and favourites row of the product screen
        if 'priority' not in fields_list:
            fields_list.append('priority')
        location = self.env['product.product']._om_pos_stock_location(config)
        if location:
            # qty_available is computed for all the loaded products at once, in
            # the stock location of the POS.
            params['context'] = {**params.get('context', {}), 'location': location.id}
            for name in ('qty_available', 'type'):
                if name not in fields_list:
                    fields_list.append(name)
        return params

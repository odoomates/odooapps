from odoo import api, fields, models
from odoo.fields import Domain


class PosConfig(models.Model):
    _inherit = 'pos.config'

    om_kitchen_screen_ids = fields.Many2many(
        'om.pos.kitchen.screen', 'om_pos_kitchen_screen_config_rel', 'config_id', 'screen_id',
        string="Kitchen Screens", groups='point_of_sale.group_pos_manager')

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if read_records:
            # empty without a kitchen screen: the Point of Sale then works as if this module was not there
            read_records[0]['_om_kitchen_category_ids'] = config.sudo()._om_kitchen_category_ids()
        return read_records

    def _om_kitchen_category_ids(self):
        """ The categories that are sent to the kitchen screens of this Point of Sale. """
        self.ensure_one()
        category_ids = set()
        for screen in self.om_kitchen_screen_ids:
            shown = screen._shown_category_ids()
            if shown is None:
                return self.env['pos.category'].search(Domain.TRUE).ids
            category_ids |= shown
        return sorted(category_ids)

    def om_kitchen_order_states(self):
        """ The state in the kitchen of the open orders, when the Point of Sale starts or is back online. """
        self.ensure_one()
        self.check_access('read')
        orders = self.env['om.pos.kitchen.ticket'].sudo().search(
            [('config_id', '=', self.id), ('is_open', '=', True)]).order_id
        return orders._om_kitchen_states()

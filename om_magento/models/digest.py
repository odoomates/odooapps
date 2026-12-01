from odoo import fields, models


class DigestDigest(models.Model):
    _inherit = 'digest.digest'

    kpi_om_magento_orders = fields.Boolean(string='Magento Orders')
    kpi_om_magento_orders_value = fields.Integer(compute='_compute_kpi_om_magento_orders_value')

    def _compute_kpi_om_magento_orders_value(self):
        self._calculate_kpi('sale.order', 'kpi_om_magento_orders_value', date_field='date_order',
                            additional_domain=[('mag_store_id', '!=', False), ('state', '=', 'sale')])

    def _get_kpi_custom_settings(self, company, user):
        res = super()._get_kpi_custom_settings(company, user)
        menu = self.env.ref('om_magento.om_magento_menu_root', raise_if_not_found=False)
        res['kpi_action']['kpi_om_magento_orders'] = 'om_magento.om_magento_sale_order_action' + (
            f'?menu_id={menu.id}' if menu else '')
        res['kpi_sequence']['kpi_om_magento_orders'] = 2620
        return res

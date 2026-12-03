from odoo import api, fields, models


class OmMagentoShipping(models.Model):
    """ A shipping method of a Magento store (flatrate_flatrate, freeshipping_freeshipping…), and the
    Odoo carrier of the orders shipped with it. Made when Odoo meets a new one in an order. """
    _name = 'om.magento.shipping'
    _description = 'Magento Shipping Method'
    _order = 'store_id, title, name'
    _check_company_auto = True

    name = fields.Char(string='Method', required=True, readonly=True,
                       help="The shipping method of Magento: <carrier>_<method>, e.g. flatrate_flatrate.")
    title = fields.Char(readonly=True, help="The description of the method in the order.")
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    carrier_id = fields.Many2one('delivery.carrier', string='Carrier', check_company=True,
                                 help="The carrier of the orders shipped with this method: the shipping line gets its "
                                      "product, and the deliveries its name. Empty: the shipping product of the store.")
    carrier_code = fields.Char(string='Magento Carrier Code', default='custom',
                               help="The carrier of the tracking numbers sent to Magento: custom, ups, usps, fedex, "
                                    "dhl…")

    _sql_constraints = [
        ('store_name_unique', 'unique (store_id, name)',
         "A shipping method is listed once per store."),
    ]

    @api.depends('name', 'title')
    def _compute_display_name(self):
        for method in self:
            method.display_name = f'{method.title} ({method.name})' if method.title else method.name

    @api.model
    def _mag_get(self, store, name, title=None):
        name = name or 'other'
        method = self.search([('store_id', '=', store.id), ('name', '=', name)], limit=1)
        if method:
            if title and not method.title:
                method.title = title
            return method
        return self.create({'store_id': store.id, 'name': name, 'title': (title or '').strip() or False})

from odoo import api, fields, models


class OmMagentoWebsiteMixin(models.AbstractModel):
    _name = 'om.magento.website.mixin'
    _description = 'Magento Website or Store View'

    name = fields.Char(readonly=True)
    code = fields.Char(readonly=True)
    external_id = fields.Char(string='Magento ID', required=True, readonly=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)

    @api.model
    def _mag_sync(self, store, external_id, vals):
        """ The record of ``external_id`` for ``store``, created or updated with ``vals``. """
        record = self.search([('store_id', '=', store.id), ('external_id', '=', str(external_id))], limit=1)
        if record:
            record.write(vals)
            return record
        return self.create({'store_id': store.id, 'external_id': str(external_id), **vals})


class OmMagentoWebsite(models.Model):
    """ A website of a Magento store, read when connecting. """
    _name = 'om.magento.website'
    _description = 'Magento Website'
    _inherit = ['om.magento.website.mixin']
    _order = 'store_id, name'

    storeview_ids = fields.One2many('om.magento.storeview', 'website_id', string='Store Views')
    pricelist_id = fields.Many2one('product.pricelist', string='Price List',
                                   help="The prices of this website, sent with Send Prices. Empty: the base price.")

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento website is listed once per store.")


class OmMagentoStoreview(models.Model):
    """ A store view of a Magento store (a language or a shop of a website), read when connecting. """
    _name = 'om.magento.storeview'
    _description = 'Magento Store View'
    _inherit = ['om.magento.website.mixin']
    _order = 'store_id, website_id, name'

    website_id = fields.Many2one('om.magento.website', string='Website', ondelete='cascade', readonly=True)
    is_active = fields.Boolean(string='Active in Magento', readonly=True)
    currency_code = fields.Char(string='Currency', readonly=True)

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento store view is listed once per store.")

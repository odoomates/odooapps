from odoo import _, api, fields, models


class OmMagentoCompany(models.Model):
    """ A company of Adobe Commerce B2B, linked to a company contact of Odoo. """
    _name = 'om.magento.company'
    _description = 'Magento Company'
    _inherit = ['om.connector.binding.mixin']
    _order = 'store_id, id desc'
    _connector_backend_field = 'store_id'
    _connector_record_field = 'partner_id'

    name = fields.Char(readonly=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    partner_id = fields.Many2one('res.partner', string='Contact', required=True, ondelete='cascade', index=True)

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento company is linked once per store.")

    @api.model
    def _mag_company_of(self, store, customer):
        """ The company contact of the B2B company of a Magento customer, found or made; an empty
        recordset without one (Magento Open Source, or a customer of no company). """
        company_id = (((customer.get('extension_attributes') or {}).get('company_attributes') or {})
                      .get('company_id'))
        if not store.b2b_companies or not company_id:
            return self.env['res.partner']
        binding = self._connector_find(store, company_id)
        if binding:
            return binding.partner_id
        data = store._mag_get(f'company/{company_id}')
        if not data:
            return self.env['res.partner']
        Customer = self.env['om.magento.customer']
        address = Customer._mag_address({
            'company': data.get('company_name'), 'street': data.get('street'), 'city': data.get('city'),
            'postcode': data.get('postcode'), 'country_id': data.get('country_id'),
            'region_code': (data.get('region') or {}).get('region_code') if isinstance(data.get('region'), dict)
            else data.get('region'), 'telephone': data.get('telephone')}, data.get('company_email'))
        Partner = self.env['res.partner']
        partner = Partner.search([('is_company', '=', True), ('vat', '=', data['vat_tax_id'])], limit=1) \
            if data.get('vat_tax_id') else Partner
        if not partner:
            partner = Partner.create({
                'name': data.get('company_name') or data.get('legal_name') or _("Company %(id)s", id=company_id),
                'is_company': True, 'email': data.get('company_email') or False, 'vat': data.get('vat_tax_id') or False,
                'phone': data.get('telephone') or False, **Partner._connector_address_vals(address)})
        self._connector_bind(store, company_id, partner, {'name': partner.name})
        return partner

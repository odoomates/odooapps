from odoo import _, api, fields, models


class OmMagentoCustomer(models.Model):
    """ A Magento customer (a registered account), linked to an Odoo contact. """
    _name = 'om.magento.customer'
    _description = 'Magento Customer'
    _inherit = ['om.connector.binding.mixin']
    _order = 'store_id, id desc'
    _connector_backend_field = 'store_id'
    _connector_record_field = 'partner_id'

    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    partner_id = fields.Many2one('res.partner', string='Contact', required=True, ondelete='cascade', index=True)

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento customer is linked once per store.")

    @api.model
    def _connector_job_mag_import_customer(self, job):
        return self._mag_import_customer(job.backend, job.payload['id'], data=job.payload.get('data'))

    @api.model
    def _mag_import_customer(self, store, mag_id, data=None):
        """ Create or update the contact of the Magento customer ``mag_id``, with its default billing
        and shipping addresses. Gives the contact. """
        customer = store._connector_receive('customer', mag_id, lambda: store._mag_get(f'customers/{mag_id}'),
                                            reference=lambda d: d.get('email'), data=data or None)
        if not customer:
            return _("Customer %(id)s does not exist anymore", id=mag_id)
        addresses = {str(a.get('id')): a for a in customer.get('addresses') or []}
        billing_data = next((a for a in addresses.values() if a.get('default_billing')), None) \
            or addresses.get(str(customer.get('default_billing'))) or {}
        shipping_data = next((a for a in addresses.values() if a.get('default_shipping')), None) \
            or addresses.get(str(customer.get('default_shipping'))) or {}
        billing = self._mag_address(billing_data, customer.get('email'))
        shipping = self._mag_address(shipping_data)
        name = self._mag_name(customer.get('firstname'), customer.get('lastname')) or billing.get('name')
        email = customer.get('email')
        partner = self._connector_find(store, mag_id).partner_id
        new = not partner
        if partner:
            # an existing contact gets the blanks filled, never its data replaced
            partner._connector_fill_blanks({
                'name': name, 'email': email, 'phone': billing.get('phone'),
                **self.env['res.partner']._connector_address_vals(billing),
            })
        else:
            partner = self.env['res.partner']._connector_find_or_create(store.company_id, email, name, billing)
            self._connector_bind(store, mag_id, partner)
        company = self.env['om.magento.company']._mag_company_of(store, customer)
        if company and not partner.parent_id and partner != company and not partner.is_company:
            partner.parent_id = company
        if billing.get('company') and not partner.company_name and not partner.parent_id:
            partner.company_name = billing['company']
        store._mag_apply_fields('customer', partner, customer)
        addresses = partner.browse()
        if billing:
            addresses |= partner._connector_address('invoice', billing)
        if shipping:
            addresses |= partner._connector_address('delivery', shipping)
        store._connector_customer_imported(partner, mag_id, new=new, addresses=addresses)
        return partner

    @api.model
    def _mag_name(self, first_name, last_name):
        return ' '.join(filter(None, [(first_name or '').strip(), (last_name or '').strip()]))

    @api.model
    def _mag_address(self, address, email=None):
        """ A Magento address (of a customer or an order) in the format of ``om_connector_base``;
        empty when it has no street, city nor name. """
        address = address or {}
        name = self._mag_name(address.get('firstname'), address.get('lastname')) or address.get('company')
        street = address.get('street') or []
        if isinstance(street, str):
            street = [street]
        if not any(street) and not address.get('city') and not name:
            return {}
        region = address.get('region')
        region_code = address.get('region_code') or (region.get('region_code') if isinstance(region, dict) else None)
        return {
            'name': name,
            'company': address.get('company') or False,
            'street': street[0] if street else False,
            'street2': ' '.join(s for s in street[1:] if s) or False,
            'city': address.get('city'),
            'zip': address.get('postcode'),
            'state_code': region_code,
            'state_name': region.get('region') if isinstance(region, dict) else region,
            'country_code': address.get('country_id'),
            'phone': address.get('telephone'),
            'email': address.get('email') or email,
        }

    @api.model
    def _mag_partner(self, store, order):
        """ The contact, invoice address and delivery address of a Magento order:
        ``(partner, invoice, delivery)``. Guests are found by email. """
        email = (order.get('customer_email') or '').strip()
        billing = self._mag_address(order.get('billing_address'), email)
        assignments = (order.get('extension_attributes') or {}).get('shipping_assignments') or []
        shipping = self._mag_address(((assignments[:1] or [{}])[0].get('shipping') or {}).get('address'))
        customer_id = None if order.get('customer_is_guest') else order.get('customer_id')
        partner = self._connector_find(store, customer_id).partner_id if customer_id else None
        new = bool(customer_id) and not partner
        if not partner:
            name = self._mag_name(order.get('customer_firstname'), order.get('customer_lastname')) \
                or billing.get('name') or email or _("Magento order %(number)s", number=order.get('increment_id'))
            partner = self.env['res.partner']._connector_find_or_create(
                store.company_id, email, name, billing or shipping, billing.get('phone'))
            if billing.get('company') and not partner.company_name and not partner.parent_id:
                partner.company_name = billing['company']
            if customer_id:
                self._connector_bind(store, customer_id, partner)
        invoice = partner._connector_address('invoice', billing) if billing else partner
        delivery = partner._connector_address('delivery', shipping) if shipping else invoice
        if customer_id:
            store._connector_customer_imported(partner, customer_id, new=new, addresses=invoice | delivery)
        return partner, invoice, delivery

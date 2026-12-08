from odoo import api, models
from odoo.tools import email_normalize
from odoo.tools.sql import escape_like_value


class ResPartner(models.Model):
    """ Contacts and addresses of the customers of a shop or a marketplace.

    The connectors give an address as a dict with the keys ``name``, ``company``, ``street``,
    ``street2``, ``city``, ``zip``, ``state_code``, ``country_code``, ``phone`` and ``email``
    (all optional), whatever the format of their own API, and ``state_name`` (the name of the state,
    used when a missing state is created). """
    _inherit = 'res.partner'

    @api.model
    def _connector_address_vals(self, address):
        """ The address fields of a contact for ``address``. """
        if not address:
            return {}
        country_code = (address.get('country_code') or '').strip().upper()
        country = self.env['res.country'].search([('code', '=', country_code)], limit=1) \
            if country_code else self.env['res.country']
        state = self.env['res.country.state']
        if country and address.get('state_code'):
            state = state.search([('country_id', '=', country.id), ('code', '=ilike', self._connector_exact(
                address['state_code']))], limit=1)
            if not state and self.env.context.get('connector_create_state'):
                state = self._connector_create_state(country, address['state_code'], address.get('state_name'))
        return {
            'street': address.get('street') or False,
            'street2': address.get('street2') or False,
            'city': address.get('city') or False,
            'zip': address.get('zip') or False,
            'country_id': country.id,
            'state_id': state.id,
        }

    @api.model
    def _connector_create_state(self, country, code, name=None):
        """ The state ``code`` of ``country`` missing in Odoo, created with ``name`` (else its code); the
        state of this name when there is one: a state is never created twice. """
        code, name = (code or '').strip(), (name or '').strip() or (code or '').strip()
        State = self.env['res.country.state'].sudo()
        if not code:
            return State.browse()
        return State.search([('country_id', '=', country.id), '|', ('code', '=ilike', self._connector_exact(code)),
                             ('name', '=ilike', self._connector_exact(name))],
                            limit=1) or State.create({'country_id': country.id, 'code': code, 'name': name})

    @api.model
    def _connector_exact(self, value):
        """ ``value`` for an ``=ilike`` search that matches this text only, whatever its case: the wildcards
        of SQL (``%``, ``_``) and the backslash of the shop data are plain characters. """
        return escape_like_value((value or '').strip())

    @api.model
    def _connector_email_domain(self, email):
        """ The domain of the contacts with the email ``email``: compared normalized (lower case, the
        address only), else, for a text that is not an email address, the same text whatever its case. """
        normalized = email_normalize(email)
        if normalized:
            return [('email_normalized', '=', normalized)]
        return [('email', '=ilike', self._connector_exact(email))]

    @api.model
    def _connector_find_or_create(self, company, email, name, address=None, phone=None):
        """ The contact of a customer: the one with this email (a company or a person without a
        parent), else a new one with ``address``. """
        email = (email or '').strip()
        partner = self.browse()
        if email:
            partner = self.search([
                *self._connector_email_domain(email), ('parent_id', '=', False),
                ('company_id', 'in', [False, company.id]),
            ], limit=1)
        if partner:
            return partner
        return self.create({
            'name': name or email or '?',
            'email': email or False,
            'phone': phone or (address or {}).get('phone') or False,
            **self._connector_address_vals(address),
        })

    def _connector_set_company(self, company, name):
        """ Link this contact, just created by an import, to the company ``name`` given with its
        address: the one company of this name, else a new one. A contact made before (whose
        accounting follows it), a company, a contact with a parent, or a name shared by several
        companies: left as it is. """
        self.ensure_one()
        name = (name or '').strip()
        if not name or self.is_company or self.parent_id or self.name == name \
                or self.create_date != self.env.cr.now():
            return
        # a company: a contact without parent that is a company (it has a VAT number) or has people
        companies = self.search([
            ('parent_id', '=', False), ('name', '=ilike', self._connector_exact(name)),
            ('company_id', 'in', [False, company.id]), ('id', '!=', self.id),
            '|', ('is_company', '=', True), ('child_ids.type', '=', 'contact'),
        ], limit=2)
        if len(companies) == 1:
            self.parent_id = companies
        elif not companies:
            self._create_parent_from_name(name)

    def _connector_fill_blanks(self, vals):
        """ Fill the empty fields of this contact with ``vals``; never replace what is set. """
        self.ensure_one()
        self.write({key: value for key, value in vals.items() if value and not self[key]})

    def _connector_address(self, address_type, address):
        """ The ``address_type`` address (invoice, delivery) of this contact for ``address``:
        itself when it is the same, else one of its own addresses of this type, found or created.
        Never the address of another contact. """
        self.ensure_one()
        if not address:
            return self
        vals = self._connector_address_vals(address)
        name = address.get('name') or self.name

        def same(record):
            return all((record[key].id if hasattr(record[key], 'id') else record[key] or False) == value
                       for key, value in vals.items())

        if same(self) and name == self.name:
            return self
        child = self.child_ids.filtered(lambda c: c.type == address_type and c.name == name and same(c))[:1]
        if child:
            return child
        return self.create({
            'parent_id': self.id,
            'type': address_type,
            'name': name,
            'phone': address.get('phone') or False,
            **vals,
        })

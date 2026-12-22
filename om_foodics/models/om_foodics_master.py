import logging

import requests

from odoo import Command, fields, models
from odoo.tools import BinaryBytes

_logger = logging.getLogger(__name__)

IMAGE_MAX_BYTES = 5 * 1024 * 1024
# Foodics payment method types that are a cash drawer, a customer account
CASH_TYPES = {'1'}
CUSTOMER_ACCOUNT_TYPES = {'5'}


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    # ------------------------------------------------------------------
    # Branches -> points of sale
    # ------------------------------------------------------------------

    def _fdk_import_branches(self):
        self.ensure_one()
        Branch = self.env['om.foodics.branch'].with_context(active_test=False)
        for data in self._fdk_client().list('branches', self._fdk_branch_params()):
            binding = Branch._connector_find(self, data['id'])
            vals = {'name': data.get('name') or data.get('reference') or data['id'],
                    'reference': data.get('reference'), 'deleted': bool(data.get('deleted_at'))}
            if binding:
                binding.write(vals)
            else:
                binding = Branch.create({'backend_id': self.id, 'external_id': data['id'],
                                         'import_orders': not data.get('deleted_at'), **vals})
            self._fdk_branch_imported(binding, data)
        return True

    def _fdk_branch_params(self):
        """ The query of the branches; the restaurant bridge adds its sections and tables. """
        return {}

    def _fdk_branch_imported(self, binding, data):
        """ Hook: a branch was read from Foodics. """

    def _fdk_branch_config(self, branch):
        """ The point of sale of ``branch``: the linked one, else a new one in its warehouse. """
        if branch.record_id:
            return branch.record_id
        warehouse = branch.warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1)
        config = self.env['pos.config'].sudo().with_company(self.company_id).create(
            self._fdk_branch_config_vals(branch, warehouse))
        branch.record_id = config
        return config

    def _fdk_branch_config_vals(self, branch, warehouse):
        vals = {
            'name': branch.name,
            'company_id': self.company_id.id,
            'payment_method_ids': [Command.set(self._fdk_branch_methods(branch).ids)],
        }
        if warehouse.pos_type_id:
            vals['picking_type_id'] = warehouse.pos_type_id.id
        if branch.pricelist_id:
            vals.update(pricelist_id=branch.pricelist_id.id,
                        available_pricelist_ids=[Command.set(branch.pricelist_id.ids)])
        return vals

    def action_create_points_of_sale(self):
        """ A point of sale for each imported branch without one. """
        for backend in self:
            backend._fdk_check_payment_methods()
            for branch in backend.branch_ids.filtered(lambda b: b.import_orders and not b.record_id):
                backend._fdk_branch_config(branch)
        return True

    # ------------------------------------------------------------------
    # Payment methods
    # ------------------------------------------------------------------

    def _fdk_import_payment_methods(self):
        self.ensure_one()
        Method = self.env['om.foodics.payment.method'].with_context(active_test=False)
        for data in self._fdk_client().list('payment_methods'):
            vals = {'name': data.get('name') or data.get('code') or data['id'],
                    'method_type': str(data.get('type') or '3')}
            binding = Method._connector_find(self, data['id'])
            if binding:
                binding.write(vals)
            elif not data.get('deleted_at'):
                Method.create({'backend_id': self.id, 'external_id': data['id'], **vals})
        return True

    def action_create_payment_methods(self):
        """ An Odoo payment method for each Foodics method not mapped: house account on the customer
        account, the others in a bank journal. Cash goes to the cash method of each branch. """
        for backend in self:
            for binding in backend.payment_method_ids.filtered(
                    lambda b: not b.record_id and b.method_type not in CASH_TYPES):
                binding.record_id = backend._fdk_new_payment_method(binding)
        return True

    def _fdk_branch_cash_method(self, branch):
        """ The cash method of the point of sale of ``branch``: its own, with its own cash journal (Odoo
        needs both per point of sale); the cash method of a linked point of sale when it has one. """
        if branch.cash_method_id:
            return branch.cash_method_id
        method = branch.record_id.payment_method_ids.filtered(lambda m: m.type == 'cash')[:1]
        if not method:
            Journal = self.env['account.journal'].sudo()
            codes = set(Journal.search([('company_id', '=', self.company_id.id)]).mapped('code'))
            number = 1
            while f'FDC{number}' in codes:
                number += 1
            journal = Journal.create({'name': self.env._("Cash %(branch)s", branch=branch.name), 'type': 'cash',
                                      'code': f'FDC{number}', 'company_id': self.company_id.id})
            method = self.env['pos.payment.method'].sudo().create({
                'name': self.env._("Cash %(branch)s", branch=branch.name), 'company_id': self.company_id.id,
                'journal_id': journal.id, 'type': 'cash'})
        branch.cash_method_id = method
        return method

    def _fdk_branch_methods(self, branch):
        """ The Odoo payment methods of the point of sale of ``branch``. """
        methods = self.payment_method_ids.filtered(lambda b: b.method_type not in CASH_TYPES).record_id
        if self.payment_method_ids.filtered(lambda b: b.method_type in CASH_TYPES):
            methods |= self._fdk_branch_cash_method(branch)
        return methods

    def _fdk_payment_method(self, branch, foodics_id):
        """ The Odoo payment method of the Foodics payment method ``foodics_id`` in ``branch``. """
        binding = self.env['om.foodics.payment.method']._connector_find(self, foodics_id)
        if binding.method_type in CASH_TYPES:
            return self._fdk_branch_cash_method(branch)
        return binding.record_id

    def _fdk_new_payment_method(self, binding):
        Journal = self.env['account.journal'].sudo()
        vals = {'name': binding.name, 'company_id': self.company_id.id}
        if binding.method_type in CUSTOMER_ACCOUNT_TYPES:
            vals.update(journal_id=False, type='pay_later')
        else:
            journal = Journal.search([('type', '=', 'bank'), ('company_id', '=', self.company_id.id)], limit=1)
            if not journal:
                journal = Journal.create({'name': self.env._("Bank"), 'type': 'bank', 'code': 'FDKB',
                                          'company_id': self.company_id.id})
            vals.update(journal_id=journal.id, type='bank')
        return self.env['pos.payment.method'].sudo().create(vals)

    def _fdk_check_payment_methods(self):
        missing = self.payment_method_ids.filtered(lambda b: not b.record_id and b.method_type not in CASH_TYPES)
        if missing:
            self.action_create_payment_methods()

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _connector_job_import_menu(self, job):
        return job.backend._fdk_import_menu()

    def _fdk_import_menu(self):
        self.ensure_one()
        self._fdk_check_active()
        self._fdk_import_taxes()
        self._fdk_import_categories()
        self._fdk_import_products()
        self._fdk_import_options()
        self._fdk_import_combos()
        self._fdk_import_charges()
        self._fdk_import_branch_prices()
        self.last_menu_import = fields.Datetime.now()
        return self.env._("Menu imported")

    def _fdk_import_taxes(self):
        self.ensure_one()
        client = self._fdk_client()
        TaxBinding = self.env['om.foodics.tax']
        for data in client.list('taxes'):
            if data.get('deleted_at'):
                continue
            rate = float(data.get('rate') or 0.0)
            tax = self._connector_taxes([(rate, data.get('name'))], self.tax_included)
            if not tax and not rate:
                continue
            TaxBinding._connector_bind(self, data['id'], tax[:1], {'name': data.get('name'), 'rate': rate})
        Group = self.env['om.foodics.tax.group']
        for data in client.list('tax_groups', {'include': 'taxes'}):
            if data.get('deleted_at'):
                continue
            taxes = self._fdk_taxes_of(data.get('taxes') or [])
            Group._connector_bind(self, data['id'], taxes, {'name': data.get('name')})

    def _fdk_taxes_of(self, taxes):
        """ The Odoo taxes of Foodics taxes (objects with an id, and a rate or a pivot rate). """
        result = self.env['account.tax']
        TaxBinding = self.env['om.foodics.tax']
        for tax in taxes or []:
            odoo_tax = TaxBinding._fdk_record(self, tax.get('id'))
            if not odoo_tax:
                rate = (tax.get('pivot') or {}).get('rate', tax.get('rate'))
                odoo_tax = self._connector_taxes([(rate, tax.get('name'))], self.tax_included)
                if odoo_tax and tax.get('id'):
                    TaxBinding._connector_bind(self, tax['id'], odoo_tax[:1],
                                               {'name': tax.get('name'), 'rate': float(rate or 0.0)})
            result |= odoo_tax
        return result

    def _fdk_tax_group_taxes(self, tax_group):
        if not tax_group:
            return self.env['account.tax']
        binding = self.env['om.foodics.tax.group']._connector_find(self, tax_group.get('id'))
        if binding:
            return binding.tax_ids
        return self._fdk_taxes_of(tax_group.get('taxes') or [])

    def _fdk_import_categories(self):
        self.ensure_one()
        for data in self._fdk_client().list('categories'):
            if data.get('deleted_at'):
                continue
            self._fdk_category(data)

    def _fdk_category(self, data):
        if not data or not data.get('id'):
            return self.env['pos.category']
        Binding = self.env['om.foodics.category']
        category = Binding._fdk_record(self, data['id'])
        name = data.get('name')
        if category:
            if name and category.name != name:
                category.name = name
            return category
        if not name:
            data = self._fdk_client().get(f"categories/{data['id']}") or {}
            name = data.get('name')
        if not name:
            return self.env['pos.category']
        category = self.env['pos.category'].sudo().search([('name', '=', name)], limit=1) \
            or self.env['pos.category'].sudo().create({'name': name})
        Binding._connector_bind(self, data['id'], category, {'name': name})
        return category

    def _fdk_import_products(self):
        self.ensure_one()
        params = {'include': 'category,tax_group,tax_group.taxes,branches'}
        for data in self._fdk_client().list('products', params):
            self._fdk_product(data, kind='product')

    def _fdk_import_options(self):
        self.ensure_one()
        params = {'include': 'modifier,tax_group,tax_group.taxes'}
        for data in self._fdk_client().list('modifier_options', params):
            self._fdk_product(data, kind='option')

    def _fdk_import_charges(self):
        self.ensure_one()
        for data in self._fdk_client().list('charges', {'include': 'tax_group,tax_group.taxes'}):
            if not data.get('deleted_at'):
                self._fdk_charge_product(data)

    def _fdk_product(self, data, kind='product', fetch=False):
        """ The Odoo product of the Foodics product or modifier option ``data``: linked, found by SKU or
        barcode, or created. ``fetch``: ``data`` holds only the id, read the rest from Foodics. """
        Binding = self.env['om.foodics.product']
        binding = Binding._connector_find(self, data.get('id'))
        if binding and binding.record_id and not fetch and not data.get('name'):
            return binding.record_id
        if fetch or not data.get('name'):
            data = self._fdk_product_read(data, kind)
        if data.get('deleted_at') and not binding:
            return self.env['product.product']
        values = self._fdk_product_values(data, kind)
        extra = self._fdk_product_extra(data, kind, values['name'])
        product = binding.record_id
        if product:
            if binding.owned:
                product.sudo().write(values)
            Binding._connector_bind(self, data['id'], product, extra)
            return product
        product = self._fdk_find_product(data)
        if product:
            # an Odoo product of the user: linked, only made available in the point of sale
            if not product.available_in_pos:
                product.sudo().available_in_pos = True
            Binding._connector_bind(self, data['id'], product, extra)
            return product
        if not self.product_auto_create:
            return self.env['product.product']
        product = self._fdk_product_create(data, values)
        Binding._connector_bind(self, data['id'], product, {**extra, 'owned': True})
        return product

    def _fdk_product_read(self, data, kind):
        path = 'products' if kind == 'product' else 'modifier_options'
        include = 'category,tax_group,tax_group.taxes,branches' if kind == 'product' \
            else 'modifier,tax_group,tax_group.taxes'
        return self._fdk_client().get(f"{path}/{data['id']}", {'include': include}) or data

    def _fdk_product_values(self, data, kind):
        """ The values of the Odoo product of a Foodics product or modifier option, kept up to date on the
        products the import made. """
        taxes = self._fdk_tax_group_taxes(data.get('tax_group'))
        values = {
            'name': data.get('name') or data.get('sku') or data['id'],
            'list_price': float(data.get('price') or 0.0),
            'taxes_id': [Command.set(taxes.ids)],
            'available_in_pos': True,
            'sale_ok': True,
        }
        category = self._fdk_category(data['category']) if kind == 'product' and data.get('category') else None
        if category:
            values['pos_categ_ids'] = [Command.set(category.ids)]
        if data.get('cost') is not None:
            values['standard_price'] = float(data.get('cost') or 0.0)
        return values

    @staticmethod
    def _fdk_product_extra(data, kind, name):
        """ The values of the link of a Foodics product or modifier option. """
        extra = {'name': name, 'kind': kind, 'sku': data.get('sku'),
                 'group': (data.get('modifier') or {}).get('name') if kind == 'option' else False}
        if kind == 'product':
            prices = {branch['id']: (branch.get('pivot') or {}).get('price') for branch in data.get('branches') or []}
            extra['branch_prices'] = {key: price for key, price in prices.items() if price is not None} or False
        return extra

    def _fdk_product_create(self, data, values):
        """ A new product for a Foodics product or modifier option: its SKU, its barcode when no other
        product has it, its image. """
        values = {**values, 'default_code': data.get('sku') or False, 'type': 'consu'}
        Product = self.env['product.product'].sudo()
        if data.get('barcode') and not Product.with_context(active_test=False).search_count(
                [('barcode', '=', data['barcode'])], limit=1):
            values['barcode'] = data['barcode']
        image = self._fdk_image(data.get('image'))
        if image:
            values['image_1920'] = image
        return Product.with_company(self.company_id).create(values)

    def _fdk_find_product(self, data):
        Product = self.env['product.product'].sudo()
        company = [('company_id', 'in', [False, self.company_id.id])]
        for field, value in (('default_code', data.get('sku')), ('barcode', data.get('barcode'))):
            if value:
                product = Product.search([(field, '=', value)] + company, limit=1)
                if product:
                    return product
        return Product

    def _fdk_image(self, url):
        if not url or not self.import_images or not str(url).startswith('https://'):
            return False
        try:
            response = requests.get(url, timeout=20)
        except requests.RequestException:
            _logger.info("Foodics image %s not read", url)
            return False
        content_type = response.headers.get('Content-Type') or ''
        if response.status_code != 200 or not content_type.startswith('image/') \
                or len(response.content) > IMAGE_MAX_BYTES:
            return False
        return BinaryBytes(response.content)

    def _fdk_charge_product(self, data):
        """ The service product of a Foodics charge (delivery fee, service charge…). """
        Binding = self.env['om.foodics.product']
        binding = Binding._connector_find(self, data.get('id'))
        if binding and binding.record_id and not data.get('name'):
            return binding.record_id
        if not data.get('name'):
            data = self._fdk_client().get(f"charges/{data['id']}", {'include': 'tax_group,tax_group.taxes'}) or data
        if not data.get('name'):
            return self._fdk_service_product('charge')
        taxes = self._fdk_tax_group_taxes(data.get('tax_group'))
        values = {'name': data['name'], 'type': 'service', 'available_in_pos': True,
                  'taxes_id': [Command.set(taxes.ids)],
                  'list_price': float(data.get('value') or 0.0) if data.get('type') == 1 else 0.0}
        if binding.record_id:
            binding.record_id.sudo().write(values)
            return binding.record_id
        product = self.env['product.product'].sudo().with_company(self.company_id).create(values)
        Binding._connector_bind(self, data['id'], product, {'name': data['name'], 'kind': 'charge', 'owned': True})
        return product

    def _fdk_import_combos(self):
        self.ensure_one()
        for data in self._fdk_client().list('combos', {'include': 'category,sizes,items,items.options'}):
            if not data.get('deleted_at'):
                self._fdk_combo(data)

    def _fdk_combo(self, data):
        """ An Odoo combo product per size of a Foodics combo: its items become the choices (product.combo)
        with the products of the size, the cheapest one in the price of the combo, the others as extra. """
        products = self.env['product.product']
        sizes = data.get('sizes') or [{'id': 'default', 'name': ''}]
        for size in sizes:
            choices = []
            base_price = 0.0
            for item in data.get('items') or []:
                options = []
                for option in item.get('options') or []:
                    by_size = (option.get('sizes') or {}).get(size['id']) or {}
                    product_data = by_size.get('product') or {}
                    if not product_data.get('id'):
                        continue
                    product = self._fdk_product(product_data, kind='product')
                    if product:
                        options.append((product, float(by_size.get('price') or 0.0)))
                if not options:
                    continue
                cheapest = min(price for _product, price in options)
                base_price += cheapest
                choices.append((item.get('name') or data.get('name'), options, cheapest))
            if not choices:
                continue
            products |= self._fdk_combo_product(data, size, choices, base_price, len(sizes) > 1)
        return products

    def _fdk_combo_product(self, data, size, choices, base_price, several_sizes):
        Binding = self.env['om.foodics.product']
        external_id = f"{data['id']}:{size['id']}"
        name = f"{data.get('name')} ({size.get('name')})" if several_sizes and size.get('name') else data.get('name')
        binding = Binding._connector_find(self, external_id)
        existing = binding.record_id.combo_ids.sorted('id') if binding.record_id else self.env['product.combo']
        combos = self.env['product.combo']
        for index, (choice_name, options, cheapest) in enumerate(choices):
            vals = {
                'name': f"{name} - {choice_name}" if choice_name != name else name,
                'combo_item_ids': [Command.clear()] + [
                    Command.create({'product_id': product.id, 'extra_price': price - cheapest})
                    for product, price in options],
            }
            if index < len(existing):
                existing[index].sudo().write(vals)
                combos |= existing[index]
            else:
                combos |= self.env['product.combo'].sudo().create(vals)
        values = {'name': name, 'type': 'combo', 'list_price': base_price, 'available_in_pos': True,
                  'combo_ids': [Command.set(combos.ids)]}
        category = self._fdk_category(data.get('category') or {})
        if category:
            values['pos_categ_ids'] = [Command.set(category.ids)]
        if binding.record_id:
            binding.record_id.sudo().write(values)
            return binding.record_id
        product = self.env['product.product'].sudo().with_company(self.company_id).create(
            {**values, 'default_code': data.get('sku') or False})
        Binding._connector_bind(self, external_id, product, {'name': name, 'kind': 'combo', 'sku': data.get('sku'),
                                                             'owned': True})
        return product

    def _fdk_import_branch_prices(self):
        """ A pricelist per branch with the prices of its products set in Foodics. """
        self.ensure_one()
        products = self.env['om.foodics.product'].search([('backend_id', '=', self.id), ('kind', '=', 'product'),
                                                          ('branch_prices', '!=', False)])
        Pricelist = self.env['product.pricelist'].sudo()
        for branch in self.branch_ids:
            prices = {binding.record_id: binding.branch_prices.get(branch.external_id)
                      for binding in products if binding.record_id and binding.branch_prices
                      and binding.branch_prices.get(branch.external_id) is not None}
            if not prices:
                continue
            pricelist = branch.pricelist_id or Pricelist.create({
                'name': self.env._("%(branch)s (Foodics)", branch=branch.name),
                'company_id': self.company_id.id, 'currency_id': self.company_id.currency_id.id})
            pricelist.item_ids = [Command.clear()] + [Command.create({
                'applied_on': '0_product_variant', 'product_id': product.id,
                'product_tmpl_id': product.product_tmpl_id.id, 'compute_price': 'fixed',
                'fixed_price': float(price)}) for product, price in prices.items()]
            branch.pricelist_id = pricelist
            if branch.record_id and not branch.record_id.has_active_session:
                config = branch.record_id.sudo()
                config.write({'available_pricelist_ids': [Command.link(pricelist.id)], 'pricelist_id': pricelist.id})

    # ------------------------------------------------------------------
    # Customers
    # ------------------------------------------------------------------

    def _connector_job_import_customers(self, job):
        return job.backend._fdk_import_customers()

    def _fdk_import_customers(self):
        self.ensure_one()
        self._fdk_check_active()
        count = 0
        for data in self._fdk_client().list('customers', {'include': 'addresses'}):
            if not data.get('deleted_at'):
                self._fdk_customer(data)
                count += 1
        self.last_customer_import = fields.Datetime.now()
        return self.env._("%(count)s customers imported", count=count)

    def _fdk_customer(self, data):
        """ The contact of the Foodics customer ``data``: linked, found by email or phone, or created. """
        if not data or not data.get('id'):
            return self.env['res.partner']
        Binding = self.env['om.foodics.customer']
        binding = Binding._connector_find(self, data['id'])
        if binding.record_id and not data.get('name'):
            return binding.record_id
        if not data.get('name'):
            data = self._fdk_client().get(f"customers/{data['id']}", {'include': 'addresses'}) or data
        values = self._fdk_customer_values(data)
        extra = {'name': values['name']}
        if 'house_account_balance' in data:
            extra['house_balance'] = float(data.get('house_account_balance') or 0.0)
        partner = binding.record_id
        new = False
        if partner:
            partner.sudo().write(values)
        else:
            partner = self._fdk_find_partner(values)
            if not partner:
                partner = self.env['res.partner'].sudo().create({**values, 'customer_rank': 1})
            new = True
        Binding._connector_bind(self, data['id'], partner, extra)
        addresses = self._fdk_addresses(partner, data.get('addresses') or [])
        self._connector_customer_imported(partner, data['id'], new=new, addresses=addresses)
        return partner

    @staticmethod
    def _fdk_customer_values(data):
        """ Name, phone (with its dial code) and e-mail of a Foodics customer. """
        phone = data.get('phone')
        if phone and data.get('dial_code'):
            phone = f"+{data['dial_code']} {phone}"
        values = {'name': data.get('name') or phone or data.get('email') or data['id']}
        if phone:
            values['phone'] = phone
        if data.get('email'):
            values['email'] = data['email']
        return values

    def _fdk_find_partner(self, values):
        Partner = self.env['res.partner'].sudo()
        company = [('company_id', 'in', [False, self.company_id.id])]
        if values.get('email'):
            partner = Partner.search([('email', '=ilike', values['email'])] + company, limit=1)
            if partner:
                return partner
        if values.get('phone'):
            return Partner.search([('phone', '=', values['phone'])] + company, limit=1)
        return Partner

    def _fdk_addresses(self, partner, addresses):
        result = self.env['res.partner']
        for address in addresses:
            street = address.get('description') or address.get('name')
            if not street:
                continue
            existing = partner.child_ids.filtered(lambda c, s=street: c.type == 'delivery' and c.street == s)
            result |= existing[:1] or self.env['res.partner'].sudo().create({
                'parent_id': partner.id, 'type': 'delivery', 'name': address.get('name') or False,
                'street': street})
        return result

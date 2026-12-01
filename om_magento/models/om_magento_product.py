import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.client import quote_sku

_logger = logging.getLogger(__name__)

IMPORTED_TYPES = ('simple', 'virtual', 'configurable', 'bundle', 'downloadable')
SERVICE_TYPES = ('virtual', 'downloadable')
# visibility of the simple products that are only the variants of a configurable product
NOT_VISIBLE_INDIVIDUALLY = 1


def _custom_attributes(data):
    return {a.get('attribute_code'): a.get('value') for a in data.get('custom_attributes') or []}


class OmMagentoProductTemplate(models.Model):
    """ A Magento product (simple, virtual, downloadable, configurable or bundle), linked to an Odoo
    product template. A grouped product of Magento is only a set of simple products: they are linked
    one by one. """
    _name = 'om.magento.product.template'
    _description = 'Magento Product'
    _inherit = ['om.connector.binding.mixin']
    _order = 'store_id, name'
    _connector_backend_field = 'store_id'
    _connector_record_field = 'product_tmpl_id'

    name = fields.Char(readonly=True)
    sku = fields.Char(string='SKU', readonly=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    product_tmpl_id = fields.Many2one('product.template', string='Product', required=True, ondelete='cascade',
                                      index=True)
    mag_type = fields.Selection([('simple', 'Simple'), ('virtual', 'Virtual'), ('downloadable', 'Downloadable'),
                                 ('configurable', 'Configurable'), ('bundle', 'Bundle')], string='Type', readonly=True)
    mag_status = fields.Selection([('1', 'Enabled'), ('2', 'Disabled'), ('deleted', 'Deleted')],
                                  string='Status in Magento', readonly=True)
    url_key = fields.Char(readonly=True)
    variant_ids = fields.One2many('om.magento.product', 'template_binding_id', string='Variants')
    active = fields.Boolean(default=True)
    bundle_options = fields.Text(readonly=True, help="The options of a bundle product and their products.")
    image_checksum = fields.Char(readonly=True, copy=False, help="Checksum of the last image sent to Magento.")
    image_entry_id = fields.Char(readonly=True, copy=False, help="The media gallery entry of that image.")

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento product is linked once per store.")

    def action_open_in_magento(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'target': 'new',
                'url': f'{self.store_id.base_url}/{self.url_key}.html' if self.url_key else self.store_id.base_url}

    def action_mag_import_again(self):
        for binding in self:
            binding.store_id._connector_enqueue(
                '_connector_job_mag_import_product', {'sku': binding.sku}, model_name=self._name,
                name=_("Product %(name)s", name=binding.name), dedupe_key=f'product:{binding.external_id}',
                priority=20)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': _("Import queued."), 'type': 'info'}}

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------

    @api.model
    def _connector_job_mag_import_product(self, job):
        return self._mag_import_product(job.backend, job.payload['sku'], force=job.payload.get('force'))

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    @api.model
    def _mag_import_product(self, store, sku, data=None, force=False):
        """ Import or update the Magento product ``sku``: find (by SKU) or create the Odoo product of
        each variant, and link them. ``force``: a simple product that is only the variant of a
        configurable product is imported anyway (an order line of it). Gives the linked template, or
        a text when skipped. """
        data = data or store._mag_get(f'products/{quote_sku(sku)}')
        if not data:
            bindings = self.with_context(active_test=False).search([('store_id', '=', store.id), ('sku', '=', sku)])
            if bindings:
                bindings.write({'mag_status': 'deleted', 'active': False})
                bindings.variant_ids.write({'active': False})
            return _("Product %(sku)s does not exist anymore in Magento", sku=sku)
        kind = data.get('type_id')
        if kind == 'grouped':
            return self._mag_import_grouped(store, data)
        if kind not in IMPORTED_TYPES:
            return _("%(name)s is a %(type)s product: not imported", name=data.get('name'), type=kind)
        binding = self.with_context(active_test=False)._connector_find(store, data['id'])
        Variant = self.env['om.magento.product']
        if kind not in ('configurable', 'bundle') and not binding and not force:
            if Variant._connector_find(store, data['id']).filtered('active'):
                return _("%(sku)s is a variant of a configurable product: imported with it", sku=data['sku'])
            if data.get('visibility') == NOT_VISIBLE_INDIVIDUALLY:
                return _("%(sku)s is not visible individually: imported with its configurable product, or with the "
                         "first order of it", sku=data['sku'])
        websites = (data.get('extension_attributes') or {}).get('website_ids')
        if store.website_id and websites is not None and int(store.website_id.external_id) not in websites:
            return _("%(sku)s is not in the website %(website)s: not imported", sku=data['sku'],
                     website=store.website_id.name)
        variants = self._mag_variants(store, data)
        if not variants:
            return _("%(name)s has no variant yet: not imported", name=data.get('name'))
        variant_bindings = {b.external_id: b for b in binding.with_context(active_test=False).variant_ids}
        products = {}
        for variant in variants:
            product = variant_bindings[variant['id']].product_id if variant['id'] in variant_bindings else None
            products[variant['id']] = product or Variant._mag_match(store, variant['sku'])
        missing = [v for v in variants if not products[v['id']]]
        if missing:
            if not store.product_auto_create:
                raise UserError(_(
                    "No Odoo product has the SKU of these variants of %(name)s: %(variants)s. Create them, or allow "
                    "the store to create the products.", name=data.get('name'),
                    variants=', '.join(v['sku'] for v in missing)))
            template = next((p.product_tmpl_id for p in products.values() if p), None) or binding.product_tmpl_id
            products.update(self._mag_create_products(store, data, missing, template or None))
        templates = self.env['product.template'].union(p.product_tmpl_id for p in products.values())
        template = binding.product_tmpl_id if binding.product_tmpl_id in templates else templates[:1]
        attributes = _custom_attributes(data)
        binding = self._connector_bind(store, str(data['id']), template, {
            'name': data.get('name'),
            'sku': data['sku'],
            'mag_type': kind,
            'mag_status': str(data.get('status') or '1') if str(data.get('status') or '1') in ('1', '2') else False,
            'url_key': attributes.get('url_key') or False,
            'active': True,
        })
        for variant in variants:
            Variant._mag_bind_variant(store, binding, variant, products[variant['id']])
            store._mag_apply_fields('variant', products[variant['id']], variant.get('data'))
        store._mag_apply_fields('product', template, data)
        stale = binding.with_context(active_test=False).variant_ids.filtered(
            lambda b: b.external_id not in {v['id'] for v in variants})
        stale.write({'active': False})
        if kind == 'bundle':
            binding.bundle_options = self._mag_import_bundle_children(store, data)
        return binding

    @api.model
    def _mag_import_grouped(self, store, data):
        """ A grouped product is a set of simple products, each ordered on its own line: they are
        imported one by one. """
        skus = [link.get('linked_product_sku') for link in data.get('product_links') or []
                if link.get('link_type') == 'associated' and link.get('linked_product_sku')]
        for sku in skus:
            self._mag_import_product(store, sku, force=True)
        return _("%(name)s is a grouped product: its %(count)s product(s) are linked one by one",
                 name=data.get('name'), count=len(skus))

    @api.model
    def _mag_import_bundle_children(self, store, data):
        """ Import the products of the options of a bundle (each ordered as a line of its own), and
        give the options as a text. """
        lines = []
        options = (data.get('extension_attributes') or {}).get('bundle_product_options') or []
        for option in options:
            links = option.get('product_links') or []
            names = []
            for link in links:
                if link.get('sku'):
                    self._mag_import_product(store, link['sku'], force=True)
                    names.append(f"{link['sku']} x {link.get('qty') or 1:g}")
            lines.append(f"{option.get('title') or option.get('option_id')}: {', '.join(names)}")
        return '\n'.join(lines) or False

    @api.model
    def _mag_variants(self, store, data):
        """ The variants of the Magento product ``data``, in one format: the product itself when it is
        simple or virtual, the children of a configurable product with their options. """
        if data.get('type_id') != 'configurable':
            return [self._mag_variant_values(data)]
        options = (data.get('extension_attributes') or {}).get('configurable_product_options') or []
        attributes, cache = [], {}
        Mapping = self.env['om.magento.attribute']
        for option in sorted(options, key=lambda o: o.get('position') or 0):
            info = self._mag_attribute(store, option.get('attribute_id'), cache)
            attribute = Mapping._mag_odoo_attribute(store, info['code'], option.get('label') or info['label'],
                                                    option.get('attribute_id'))
            attributes.append({'code': info['code'], 'label': attribute.name, 'options': info['options']})
        children = store._mag_get(f"configurable-products/{quote_sku(data['sku'])}/children") or []
        variants = []
        for child in children:
            values = _custom_attributes(child)
            variant = self._mag_variant_values(child, parent=data)
            variant['options'] = [(attribute['label'], attribute['options'].get(str(values.get(attribute['code'])),
                                                                               str(values.get(attribute['code']) or '')))
                                  for attribute in attributes if values.get(attribute['code']) not in (None, '')]
            variants.append(variant)
        return variants

    @api.model
    def _mag_attribute(self, store, attribute_id, cache):
        """ ``{code, label, options: {value: label}}`` of a product attribute of Magento. """
        key = str(attribute_id)
        if key not in cache:
            items = list(store._mag_search('products/attributes', [('attribute_id', attribute_id, 'eq')]))
            item = items[0] if items else {}
            cache[key] = {
                'code': item.get('attribute_code') or str(attribute_id),
                'label': item.get('default_frontend_label') or item.get('attribute_code') or str(attribute_id),
                'options': {str(o.get('value')): o.get('label') for o in item.get('options') or []
                            if o.get('value') not in (None, '')},
            }
        return cache[key]

    @api.model
    def _mag_variant_values(self, item, parent=None):
        stock = (item.get('extension_attributes') or {}).get('stock_item') or {}
        return {
            'id': str(item['id']),
            'parent_id': str(parent['id']) if parent else False,
            'sku': (item.get('sku') or '').strip(),
            'name': item.get('name') or (parent or {}).get('name'),
            'price': item.get('price') or 0.0,
            'weight': item.get('weight'),
            'type': item.get('type_id'),
            'manage_stock': stock.get('manage_stock', True) is not False,
            'stock_item_id': stock.get('item_id') or False,
            'options': [],
            'data': item,
        }

    @api.model
    def _mag_create_products(self, store, data, variants, template=None):
        """ Create the Odoo products of ``variants`` of the Magento product ``data``; in ``template``
        when given. Gives ``{variant id: product.product}``. """
        first = variants[0]
        new_template = template is None
        Template = self.env['product.template'].with_context(tracking_disable=True)
        configurable = data.get('type_id') == 'configurable'
        if new_template:
            vals = {
                'name': data.get('name') or first['name'],
                'list_price': float(first['price'] or 0.0),
                'company_id': False,
                'default_code': first['sku'] or False if not configurable else False,
            }
            if data.get('type_id') in SERVICE_TYPES:
                vals['type'] = 'service'
            elif data.get('type_id') == 'bundle':
                # the bundle is the priced line of the order; its products are delivered on lines of their own
                vals['type'] = 'service'
            else:
                vals.update(type='consu', is_storable=any(v['manage_stock'] for v in variants))
            if store.category_import and (category := self.env['om.magento.category']._mag_category(store, data)):
                vals['categ_id'] = category.id
            template = Template.create(vals)
        template = template.with_context(tracking_disable=True)
        Variant = self.env['om.magento.product']
        if not configurable:
            product = template.product_variant_ids[:1]
            Variant._mag_update_variant(store, product, first)
            return {first['id']: product}
        variants_before = template.product_variant_ids if not new_template else self.env['product.product']
        # one attribute of Odoo per configurable attribute; a new attribute only makes the variants asked for
        Attribute = self.env['product.attribute']
        attribute_values = {}
        for variant in variants:
            for name, option in variant['options']:
                info = attribute_values.get(name)
                if not info:
                    attribute = self.env['om.magento.attribute'].search(
                        [('store_id', '=', store.id), ('attribute_id.name', '=', name)], limit=1).attribute_id or \
                        Attribute.search([('name', '=ilike', name), ('create_variant', '!=', 'no_variant')],
                                                 limit=1) or Attribute.create({'name': name,
                                                                               'create_variant': 'dynamic'})
                    info = attribute_values[name] = {'attribute': attribute, 'values': {}}
                key = (option or '').lower()
                if key and key not in info['values']:
                    attribute = info['attribute']
                    info['values'][key] = attribute.value_ids.filtered(lambda v: v.name.lower() == key)[:1] or \
                        self.env['product.attribute.value'].create({'attribute_id': attribute.id, 'name': option})
        for info in attribute_values.values():
            line = template.attribute_line_ids.filtered(lambda l: l.attribute_id == info['attribute'])
            wanted = self.env['product.attribute.value'].union(info['values'].values())
            if line:
                line.value_ids = [fields.Command.link(v.id) for v in wanted]
            else:
                template.attribute_line_ids = [fields.Command.create({
                    'attribute_id': info['attribute'].id,
                    'value_ids': [fields.Command.set(wanted.ids)],
                })]
        result = {}
        for variant in variants:
            ptavs = self.env['product.template.attribute.value']
            for name, option in variant['options']:
                info = attribute_values.get(name)
                value = info and info['values'].get((option or '').lower())
                if value:
                    ptavs |= template.attribute_line_ids.product_template_value_ids.filtered(
                        lambda v, value=value: v.product_attribute_value_id == value)
            product = template._create_product_variant(ptavs) if ptavs else template.product_variant_ids[:1]
            if not product:
                raise UserError(_("The variant %(variant)s of %(product)s cannot be created in Odoo.",
                                  variant=variant['sku'], product=data.get('name')))
            Variant._mag_update_variant(store, product, variant)
            result[variant['id']] = product
        # the combinations Magento does not have: removed, as long as they were just made here
        made = self.env['product.product'].union(result.values())
        bound = Variant.with_context(active_test=False).search(
            [('product_id', 'in', template.with_context(active_test=False).product_variant_ids.ids)]).product_id
        (template.product_variant_ids - variants_before - made - bound).unlink()
        return result


class OmMagentoProduct(models.Model):
    """ A Magento simple or virtual product (alone, or a variant of a configurable product), linked
    to an Odoo product. """
    _name = 'om.magento.product'
    _description = 'Magento Variant'
    _inherit = ['om.connector.binding.mixin']
    _order = 'store_id, template_binding_id, id'
    _connector_backend_field = 'store_id'
    _connector_record_field = 'product_id'

    name = fields.Char(readonly=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    template_binding_id = fields.Many2one('om.magento.product.template', string='Magento Product',
                                          ondelete='cascade', index=True)
    parent_mag_id = fields.Char(string='Configurable Product', readonly=True,
                                help="For a variant: the ID of its configurable product in Magento.")
    product_id = fields.Many2one('product.product', string='Product', required=True, ondelete='cascade', index=True)
    sku = fields.Char(string='SKU', readonly=True, index=True)
    stock_item_id = fields.Char(string='Stock Item', readonly=True,
                                help="The stock item of the product in Magento, for the single-source stock.")
    manage_stock = fields.Boolean(string='Stock Managed in Magento', readonly=True)
    active = fields.Boolean(default=True)

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento variant is linked once per store.")

    @api.model
    def _mag_match(self, store, sku):
        """ The Odoo product whose Internal Reference is ``sku``, when there is one only. """
        if not sku:
            return None
        products = self.env['product.product'].with_context(active_test=False).search(
            [('default_code', '=', sku), ('company_id', 'in', [False, store.company_id.id])], limit=2)
        return products if len(products) == 1 else None

    @api.model
    def _mag_update_variant(self, store, product, variant):
        """ Fill the reference and weight of a product made from ``variant``. """
        vals = {}
        if variant.get('sku') and not product.default_code:
            vals['default_code'] = variant['sku']
        if weight := store._mag_weight_kg(variant.get('weight')):
            vals['weight'] = weight
        if vals:
            product.write(vals)

    @api.model
    def _mag_bind_variant(self, store, template_binding, variant, product):
        vals = {
            'template_binding_id': template_binding.id,
            'parent_mag_id': variant.get('parent_id') or False,
            'name': ' / '.join(option for _name, option in variant['options']) or template_binding.name,
            'sku': variant.get('sku') or False,
            'manage_stock': variant.get('manage_stock'),
            'active': True,
        }
        if variant.get('stock_item_id'):
            vals['stock_item_id'] = str(variant['stock_item_id'])
        return self._connector_bind(store, variant['id'], product, vals)

    def _mag_send_stock_item(self, quantity):
        """ The quantity of this product in the single-source stock of Magento. Gives 1 when sent. """
        self.ensure_one()
        store = self.store_id
        item_id = self.stock_item_id
        if not item_id:
            item = store._mag_get(f'stockItems/{quote_sku(self.sku)}') or {}
            if not item.get('item_id'):
                return 0
            item_id = self.stock_item_id = str(item['item_id'])
        store._mag_put(f'products/{quote_sku(self.sku)}/stockItems/{item_id}',
                       {'stockItem': {'qty': quantity, 'is_in_stock': quantity > 0}})
        return 1

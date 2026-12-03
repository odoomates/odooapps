import base64
import hashlib
import logging
import re

from odoo import _, api, models
from odoo.exceptions import UserError

from ..tools.client import quote_sku

_logger = logging.getLogger(__name__)


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')[:120] or 'product'


class OmMagentoProductTemplateExport(models.Model):
    """ Products of Odoo sent to Magento: simple products, and configurable products with a child
    per variant. Odoo is the master of the products it exports: their name, description, weight,
    attributes and image replace those of Magento. The SKU is the Internal Reference. """
    _inherit = 'om.magento.product.template'

    def action_mag_export(self):
        for binding in self:
            binding.store_id._mag_enqueue_export(binding.product_tmpl_id)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': _("Export queued."), 'type': 'info'}}

    @api.model
    def _connector_job_mag_export_product(self, job):
        template = self.env['product.template'].browse(job.payload['template_id']).exists()
        if not template:
            return _("The product does not exist anymore")
        return self._mag_export_product(job.backend, template, job.payload.get('images', True))

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------

    @api.model
    def _mag_category_links(self, store, template, cache):
        """ ``[{category_id, position}]``: the Magento category of the Odoo category of ``template``,
        with its parents, found among the linked categories or made under the root category. """
        category = template.categ_id
        if not store.export_category or not category.parent_id:
            return []
        path = []
        while category.parent_id:
            path.insert(0, category)
            category = category.parent_id
        Category = self.env['om.magento.category']
        parent_id = str(store.export_root_category_id or 2)
        for odoo_category in path:
            key = (odoo_category.id, parent_id)
            if key not in cache:
                binding = Category.search([('store_id', '=', store.id), ('category_id', '=', odoo_category.id)],
                                          limit=1)
                if not binding:
                    data = store._mag_post('categories', {'category': {
                        'parent_id': int(parent_id), 'name': odoo_category.name, 'is_active': True}}) or {}
                    binding = Category._connector_bind(store, data['id'], odoo_category, {
                        'name': odoo_category.name, 'parent_external_id': parent_id})
                cache[key] = binding.external_id
            parent_id = cache[key]
        return [{'category_id': parent_id, 'position': 0}]

    @api.model
    def _mag_product_values(self, store, product, kind, name, visibility, extra_attributes=()):
        """ The values of a simple or virtual product of Magento for ``product``. """
        if not product.default_code:
            raise UserError(_("%(product)s has no Internal Reference: it is its SKU in Magento.",
                              product=product.display_name))
        attributes = [
            {'attribute_code': 'description', 'value': str(product.description_sale or '').replace('\n', '<br/>')},
            {'attribute_code': 'url_key', 'value': _slug(f'{name} {product.default_code}')},
            *store._mag_custom_attributes('variant', product),
            *extra_attributes,
        ]
        vals = {
            'sku': product.default_code,
            'name': name,
            'type_id': kind,
            'attribute_set_id': store.export_attribute_set_id or 4,
            'price': product.lst_price,
            'visibility': visibility,
            'custom_attributes': attributes,
            'extension_attributes': {},
        }
        if kind == 'simple':
            vals['weight'] = round(product.weight / (0.45359237 if store.weight_unit == 'lbs' else 1.0), 4)
            if store._connector_stock_tracked(product):
                quantity = max(int(store._connector_stock_quantities(product)[product.id]), 0)
                vals['extension_attributes']['stock_item'] = {'qty': quantity, 'is_in_stock': quantity > 0,
                                                              'manage_stock': True}
        if store.website_id:
            vals['extension_attributes']['website_ids'] = [int(store.website_id.external_id)]
        return vals

    @api.model
    def _mag_save(self, store, vals, existing_sku=None):
        """ Create or update a product of Magento by its SKU; gives the product of Magento. """
        sku = existing_sku or vals['sku']
        found = store._mag_get(f'products/{quote_sku(sku)}')
        if found:
            return store._mag_put(f'products/{quote_sku(sku)}', {'product': vals}) or found
        return store._mag_post('products', {'product': vals}) or {}

    @api.model
    def _mag_option_ids(self, store, code, labels):
        """ ``{label: option id}`` of the attribute ``code`` of Magento, the missing options made. """
        known = {(o.get('label') or '').strip().lower(): str(o.get('value'))
                 for o in store._mag_get(f'products/attributes/{code}/options') or [] if o.get('value') not in (None, '')}
        result = {}
        for label in labels:
            key = label.strip().lower()
            if key not in known:
                created = store._mag_post(f'products/attributes/{code}/options', {'option': {'label': label}})
                known[key] = str(created).removeprefix('id_') if created else ''
                if not known[key]:
                    # an older Magento answers true: read the options again
                    known.update({(o.get('label') or '').strip().lower(): str(o.get('value'))
                                  for o in store._mag_get(f'products/attributes/{code}/options') or []})
            result[label] = known.get(key)
        return result

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    @api.model
    def _mag_export_product(self, store, template, images=True):
        """ Create or update ``template`` in Magento: a simple (or virtual) product, or a configurable
        product with a child per variant on the mapped attributes. Gives the binding. """
        store._mag_ensure_connected()
        model = self.with_context(active_test=False)
        binding = model.search([('store_id', '=', store.id), ('product_tmpl_id', '=', template.id)],
                               order='active desc, id desc', limit=1)
        lines = template.attribute_line_ids.filtered(lambda l: l.attribute_id.create_variant != 'no_variant')
        categories = self._mag_category_links(store, template, {})
        status = int(binding.mag_status) if binding and binding.mag_status in ('1', '2') else int(store.export_status)
        Variant = model.env['om.magento.product']
        if not lines:
            product = template.product_variant_ids[:1]
            kind = 'virtual' if template.type == 'service' else 'simple'
            vals = self._mag_product_values(store, product, kind, template.name, int(store.export_visibility),
                                            store._mag_custom_attributes('product', template))
            vals['status'] = status
            if categories:
                vals['extension_attributes']['category_links'] = categories
            data = self._mag_save(store, vals, binding.sku if binding else None)
            binding = model._connector_bind(store, str(data['id']), template, {
                'name': template.name, 'sku': vals['sku'], 'mag_type': kind, 'mag_status': str(status),
                'active': True})
            exported = Variant._mag_bind_variant(store, binding, {
                'id': str(data['id']), 'sku': vals['sku'], 'options': [], 'manage_stock': product.is_storable,
                'stock_item_id': ((data.get('extension_attributes') or {}).get('stock_item') or {}).get('item_id')},
                product)
        else:
            binding, exported = self._mag_export_configurable(store, template, binding, lines, status, categories)
        (binding.variant_ids - exported).write({'active': False})
        if images and template.image_1920:
            self._mag_export_image(store, binding, template.image_1920, template.name)
        return binding

    @api.model
    def _mag_export_configurable(self, store, template, binding, lines, status, categories):
        """ The children (one simple product per variant, not visible individually) and the
        configurable product with its options and links. """
        Mapping = self.env['om.magento.attribute']
        Variant = self.env['om.magento.product']
        products = template.product_variant_ids
        if not template.default_code and not binding:
            parent_sku = _slug(template.name).upper()
        else:
            parent_sku = binding.sku if binding else template.default_code
        attributes = []
        for line in lines:
            mapping = Mapping.search([('store_id', '=', store.id), ('attribute_id', '=', line.attribute_id.id)],
                                     limit=1)
            if not mapping:
                raise UserError(_("Map the attribute %(attribute)s to a Magento attribute (Configuration > "
                                  "Attributes) to export %(product)s.", attribute=line.attribute_id.name,
                                  product=template.name))
            if not mapping.mag_attribute_id:
                info = store._mag_get(f'products/attributes/{mapping.code}') or {}
                if not info.get('attribute_id'):
                    raise UserError(_("Magento has no attribute %(code)s.", code=mapping.code))
                mapping.mag_attribute_id = str(info['attribute_id'])
            used = products.product_template_attribute_value_ids.filtered(lambda v, line=line: v.attribute_line_id == line)
            attributes.append((line, mapping, self._mag_option_ids(store, mapping.code, used.mapped('name'))))
        children, exported = [], Variant.browse()
        for product in products:
            values = product.product_template_attribute_value_ids
            extra = []
            for line, mapping, options in attributes:
                value = values.filtered(lambda v, line=line: v.attribute_line_id == line)[:1]
                extra.append({'attribute_code': mapping.code, 'value': options.get(value.name)})
            vals = self._mag_product_values(store, product, 'simple', product.display_name, 1, extra)
            vals['status'] = status
            bound = binding.variant_ids.filtered(lambda v, product=product: v.product_id == product)[:1] \
                if binding else Variant
            data = self._mag_save(store, vals, bound.sku or None)
            children.append((product, vals, data))
        parent = {
            'sku': parent_sku, 'name': template.name, 'type_id': 'configurable',
            'attribute_set_id': store.export_attribute_set_id or 4, 'status': status,
            'visibility': int(store.export_visibility),
            'custom_attributes': [
                {'attribute_code': 'description', 'value': str(template.description_sale or '').replace('\n', '<br/>')},
                {'attribute_code': 'url_key', 'value': _slug(f'{template.name} {parent_sku}')},
                *store._mag_custom_attributes('product', template)],
            'extension_attributes': {
                'configurable_product_options': [{
                    'attribute_id': mapping.mag_attribute_id, 'label': line.attribute_id.name, 'position': position,
                    'values': [{'value_index': int(v)} for v in options.values() if v]}
                    for position, (line, mapping, options) in enumerate(attributes)],
                'configurable_product_links': [data['id'] for _product, _vals, data in children if data.get('id')],
            },
        }
        if categories:
            parent['extension_attributes']['category_links'] = categories
        if store.website_id:
            parent['extension_attributes']['website_ids'] = [int(store.website_id.external_id)]
        data = self._mag_save(store, parent, binding.sku if binding else None)
        binding = self.with_context(active_test=False)._connector_bind(store, str(data['id']), template, {
            'name': template.name, 'sku': parent_sku, 'mag_type': 'configurable', 'mag_status': str(status),
            'active': True})
        for product, vals, child in children:
            exported |= Variant._mag_bind_variant(store, binding, {
                'id': str(child['id']), 'parent_id': binding.external_id, 'sku': vals['sku'],
                'options': [(v.attribute_id.name, v.name) for v in product.product_template_attribute_value_ids],
                'manage_stock': product.is_storable,
                'stock_item_id': ((child.get('extension_attributes') or {}).get('stock_item') or {}).get('item_id')},
                product)
        return binding, exported

    @api.model
    def _mag_export_image(self, store, binding, image, name):
        """ The main image of the product in its media gallery, sent only when it changed: the entry
        sent before is replaced. """
        content = base64.b64decode(image)
        checksum = hashlib.sha1(content).hexdigest()
        if checksum == binding.image_checksum:
            return False
        sku = quote_sku(binding.sku)
        if binding.image_entry_id:
            store._mag_client().request('DELETE', f'products/{sku}/media/{binding.image_entry_id}')
        mimetype = 'image/png' if content[:8] == b'\x89PNG\r\n\x1a\n' else 'image/jpeg'
        entry_id = store._mag_post(f'products/{sku}/media', {'entry': {
            'media_type': 'image', 'label': name, 'position': 0, 'disabled': False,
            'types': ['image', 'small_image', 'thumbnail'],
            'content': {'base64_encoded_data': base64.b64encode(content).decode(), 'type': mimetype,
                        'name': f"{_slug(name)}.{'png' if mimetype == 'image/png' else 'jpg'}"},
        }})
        binding.write({'image_checksum': checksum, 'image_entry_id': str(entry_id or '')})
        return True


class OmMagentoStoreExport(models.Model):
    _inherit = 'om.magento.store'

    def _mag_enqueue_export(self, template, images=True):
        self.ensure_one()
        return self._connector_enqueue(
            '_connector_job_mag_export_product', {'template_id': template.id, 'images': images},
            model_name='om.magento.product.template', name=_("Export %(product)s", product=template.name),
            dedupe_key=f'export:{template.id}')

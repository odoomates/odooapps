import json

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.sql import escape_like_value

RESOURCE_MODELS = {
    'product': 'product.template',
    'variant': 'product.product',
    'customer': 'res.partner',
    'order': 'sale.order',
}
FIELD_TYPES = ['char', 'text', 'html', 'integer', 'float', 'monetary', 'boolean', 'date', 'datetime', 'selection']


class OmMagentoAttribute(models.Model):
    """ A product attribute of Magento and its product attribute in Odoo: the configurable attributes
    of the imported products, and those of the exported variants. """
    _name = 'om.magento.attribute'
    _description = 'Magento Attribute Mapping'
    _order = 'store_id, code'

    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    code = fields.Char(string='Magento Attribute Code', required=True, help="e.g. color, size")
    mag_attribute_id = fields.Char(string='Magento ID', readonly=True)
    attribute_id = fields.Many2one('product.attribute', string='Odoo Attribute', required=True, ondelete='cascade')

    _store_code_unique = models.Constraint('unique (store_id, code)', "A Magento attribute is mapped once per store.")
    _store_attribute_unique = models.Constraint('unique (store_id, attribute_id)',
                                                "An Odoo attribute is mapped once per store.")

    @api.model
    def _mag_odoo_attribute(self, store, code, label, mag_id=None):
        """ The Odoo attribute of the Magento attribute ``code``: the mapped one, else one of the same
        name that makes variants, else a new one; the mapping is kept. """
        mapping = self.search([('store_id', '=', store.id), ('code', '=', code)], limit=1)
        if mapping:
            return mapping.attribute_id
        Attribute = self.env['product.attribute']
        attribute = Attribute.search([('name', '=ilike', escape_like_value(label or '')), ('create_variant', '!=', 'no_variant')],
                                     limit=1)
        if not attribute or self.search_count([('store_id', '=', store.id), ('attribute_id', '=', attribute.id)]):
            attribute = Attribute.create({'name': label, 'create_variant': 'dynamic'})
        self.create({'store_id': store.id, 'code': code, 'attribute_id': attribute.id,
                     'mag_attribute_id': str(mag_id) if mag_id else False})
        return attribute


class OmMagentoFieldMap(models.Model):
    """ A Magento attribute code (a custom attribute of products and customers, a field of orders) and
    the Odoo field it fills, or is filled from. """
    _name = 'om.magento.field.map'
    _description = 'Magento Field Mapping'
    _order = 'store_id, resource, code'

    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    active = fields.Boolean(default=True)
    resource = fields.Selection([
        ('product', 'Product'),
        ('variant', 'Variant'),
        ('customer', 'Customer'),
        ('order', 'Order'),
    ], required=True, default='product')
    model_name = fields.Char(compute='_compute_model_name')
    code = fields.Char(string='Magento Code', required=True,
                       help="A custom attribute code of a product or customer (manufacturer, meta_title, "
                            "taxvat…), or a field of an order (remote_ip, customer_note…; extension_attributes.x for "
                            "an extension attribute).")
    field_id = fields.Many2one('ir.model.fields', string='Odoo Field', required=True, ondelete='cascade',
                               domain="[('model', '=', model_name), ('ttype', 'in', %s), ('store', '=', True)]"
                               % FIELD_TYPES)
    direction = fields.Selection([
        ('import', 'Magento → Odoo'),
        ('export', 'Odoo → Magento'),
        ('both', 'Both Ways'),
    ], required=True, default='import',
        help="Odoo → Magento is for products and variants: their custom attributes are sent with the product export.")

    _store_code_unique = models.Constraint('unique (store_id, resource, code)', "A code is mapped once per store.")

    @api.depends('resource')
    def _compute_model_name(self):
        for mapping in self:
            mapping.model_name = RESOURCE_MODELS.get(mapping.resource)

    @api.constrains('field_id', 'resource', 'direction')
    def _check_field(self):
        for mapping in self:
            if mapping.field_id.model != RESOURCE_MODELS[mapping.resource]:
                raise ValidationError(_("The field of %(code)s is not a field of the %(resource)s.",
                                        code=mapping.code, resource=mapping.resource))
            if mapping.field_id.ttype not in FIELD_TYPES:
                raise ValidationError(_("%(field)s cannot hold a Magento value.", field=mapping.field_id.name))
            if mapping.direction != 'import' and mapping.resource not in ('product', 'variant'):
                raise ValidationError(_("Only the attributes of products and variants are sent to Magento."))

    def _to_odoo(self, value):
        self.ensure_one()
        ttype = self.field_id.ttype
        if value in (None, '', [], {}):
            return False
        try:
            if ttype == 'integer':
                return int(float(value))
            if ttype in ('float', 'monetary'):
                return float(value)
            if ttype == 'boolean':
                return value is True or str(value).lower() in ('1', 'true', 'yes')
            if ttype == 'date':
                return fields.Date.to_date(str(value)[:10])
            if ttype == 'datetime':
                return fields.Datetime.to_datetime(str(value)[:19].replace('T', ' '))
            if ttype == 'selection':
                record = self.env[self.field_id.model]
                keys = [k for k, _label in record._fields[self.field_id.name]._description_selection(self.env)]
                return value if value in keys else False
        except (ValueError, TypeError):
            return False
        if isinstance(value, (dict, list)):
            return json.dumps(value)
        return str(value)

    def _to_magento(self, value):
        self.ensure_one()
        ttype = self.field_id.ttype
        if value is None or (value is False and ttype != 'boolean') or value == '':
            return None
        if ttype == 'boolean':
            return '1' if value else '0'
        if ttype == 'date':
            return fields.Date.to_string(value)
        if ttype == 'datetime':
            return fields.Datetime.to_string(value)
        return str(value)


class OmMagentoStoreMapping(models.Model):
    _inherit = 'om.magento.store'

    def _mag_field_maps(self, resource, direction=('import', 'both')):
        self.ensure_one()
        return self.field_map_ids.filtered(lambda m: m.resource == resource and m.direction in direction)

    @api.model
    def _mag_lookup(self, data, code):
        """ The value of ``code`` in a Magento record: a custom attribute, a field, or a dotted path
        (``extension_attributes.x``). """
        attributes = {a.get('attribute_code'): a.get('value') for a in data.get('custom_attributes') or []
                      if isinstance(a, dict)}
        if code in attributes:
            return True, attributes[code]
        value = data
        for part in code.split('.'):
            if not isinstance(value, dict) or part not in value:
                return False, None
            value = value[part]
        return True, value

    def _mag_apply_fields(self, resource, record, data):
        """ Write the mapped codes of the Magento record ``data`` on ``record``. """
        self.ensure_one()
        maps = self._mag_field_maps(resource)
        if not maps or not record or not data:
            return
        vals = {}
        for mapping in maps:
            found, value = self._mag_lookup(data, mapping.code)
            if found:
                vals[mapping.field_id.name] = mapping._to_odoo(value)
        if vals:
            record.sudo().write(vals)

    def _mag_custom_attributes(self, resource, record):
        """ The ``custom_attributes`` of ``record`` for a product export. """
        self.ensure_one()
        result = []
        for mapping in self._mag_field_maps(resource, ('export', 'both')):
            value = mapping._to_magento(record[mapping.field_id.name])
            if value is not None:
                result.append({'attribute_code': mapping.code, 'value': value})
        return result

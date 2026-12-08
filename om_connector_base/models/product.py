from odoo import Command, api, fields, models
from odoo.tools.sql import escape_like_value


class ProductAttribute(models.Model):
    _inherit = 'product.attribute'

    @api.model
    def _connector_find_or_create(self, name):
        """ The attribute named ``name``, whatever its case (wildcards of SQL in the name are plain
        characters), that makes variants; else a new one, making only the variants asked for. """
        return self.search([('name', '=ilike', escape_like_value(name or '')), ('create_variant', '!=', 'no_variant')],
                           limit=1) or self.create({'name': name, 'create_variant': 'dynamic'})

    def _connector_value(self, name):
        """ The value ``name`` of this attribute, whatever its case; else a new one. """
        self.ensure_one()
        key = (name or '').lower()
        return self.value_ids.filtered(lambda v: v.name.lower() == key)[:1] or \
            self.env['product.attribute.value'].create({'attribute_id': self.id, 'name': name})


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _connector_discount_product(self):
        """ The product of the discount lines of the shops (data of this module), made again with the
        same values when it was deleted. """
        product = self.env.ref('om_connector_base.product_connector_discount', raise_if_not_found=False)
        if not product:
            product = self.sudo().create({
                'name': 'Discount (Online Store)', 'type': 'service', 'invoice_policy': 'order',
                'purchase_ok': False, 'sale_ok': False, 'list_price': 0.0, 'taxes_id': [Command.clear()]})
            self.env['ir.model.data'].sudo().create({
                'module': 'om_connector_base', 'name': 'product_connector_discount', 'model': 'product.product',
                'res_id': product.id, 'noupdate': True})
        return product


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _connector_add_attribute_values(self, attribute_values):
        """ The attribute lines of the template get the values of ``attribute_values``, pairs
        ``(attribute, values)`` in their order: added to the line of the attribute, or a new line. """
        self.ensure_one()
        for attribute, values in attribute_values:
            line = self.attribute_line_ids.filtered(lambda l, attribute=attribute: l.attribute_id == attribute)
            if line:
                line.value_ids = [fields.Command.link(v.id) for v in values]
            else:
                self.attribute_line_ids = [fields.Command.create({
                    'attribute_id': attribute.id,
                    'value_ids': [fields.Command.set(values.ids)],
                })]

    def _connector_remove_extra_variants(self, variants_before, made, binding_model):
        """ The variants that the attributes added make but the shop does not have: removed, as long as
        they were just made here (not in ``variants_before``, not in ``made``, not linked by
        ``binding_model``, the variant mappings of the connector). """
        self.ensure_one()
        bound = self.env[binding_model].with_context(active_test=False).search(
            [('product_id', 'in', self.with_context(active_test=False).product_variant_ids.ids)]).product_id
        (self.product_variant_ids - variants_before - made - bound).unlink()

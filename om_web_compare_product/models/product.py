from odoo import api, models

# fields of other apps added to the sections of the compare views when these apps are installed
COMPARE_OPTIONAL_FIELDS = {
    'sales': ('taxes_id', 'invoice_policy', 'sale_delay'),
    'purchase': ('supplier_taxes_id', 'purchase_method'),
}
COMPARE_STOCK_FIELDS = (
    'is_storable', 'tracking', 'qty_available', 'virtual_available', 'incoming_qty', 'outgoing_qty', 'route_ids',
)


def compare_add_optional_fields(model, arch):
    """ Add to the sections of a product compare view the fields of the installed apps, and a
    section with the stock when Inventory is installed. """
    sections = dict(COMPARE_OPTIONAL_FIELDS)
    # the stock fields of products are only computed by Inventory
    if 'stock.quant' in model.env and arch.find("group[@name='inventory']") is None:
        arch.append(arch.makeelement('group', {'name': 'inventory', 'string': model.env._("Inventory")}))
        sections['inventory'] = COMPARE_STOCK_FIELDS
    for name, field_names in sections.items():
        group = arch.find(f"group[@name='{name}']")
        if group is None:
            continue
        present = set(group.xpath('.//field/@name'))
        for field_name in field_names:
            if field_name in model._fields and field_name not in present:
                group.append(arch.makeelement('field', {'name': field_name}))


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'compare':
            compare_add_optional_fields(self, arch)
        return arch, view


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'compare':
            compare_add_optional_fields(self, arch)
        return arch, view

from collections import defaultdict

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import float_compare, float_is_zero

# product lines listed in the popover of a location
PRODUCT_LINES = 10


class StockLocation(models.Model):
    _name = 'stock.location'
    _inherit = ['stock.location', 'om.web.plan.mixin']

    om_plan_capacity = fields.Float(
        string="Full at Quantity", digits='Product Unit',
        help="Quantity on hand from which the location shows as full on the floor plan. Empty: never full.")
    om_plan_fill = fields.Selection(
        [('empty', "Empty"), ('stock', "In Stock"), ('full', "Full")], string="Fill Level",
        compute='_compute_om_plan_stock',
        help="Empty: no quantity on hand. Full: the quantity on hand reaches Full at Quantity.")
    om_plan_quantity = fields.Float(
        string="Stored Quantity", digits='Product Unit', compute='_compute_om_plan_stock',
        help="Quantity on hand in the location and its sublocations, all units together.")
    om_plan_products = fields.Text(string="Stored Products", compute='_compute_om_plan_stock')

    @api.depends('om_plan_capacity', 'quant_ids.quantity')
    def _compute_om_plan_stock(self):
        quantities = defaultdict(float)
        products = defaultdict(lambda: defaultdict(float))
        locations = self.filtered('id')
        if locations:
            groups = self.env['stock.quant']._read_group(
                Domain('location_id', 'child_of', locations.ids),
                ['location_id', 'product_id'], ['quantity:sum'])
            own_ids = set(locations.ids)
            for location, product, quantity in groups:
                # a quant counts for its location and every parent location shown
                for parent_id in {int(pid) for pid in location.parent_path.split('/') if pid} & own_ids:
                    quantities[parent_id] += quantity
                    products[parent_id][product] += quantity
        digits = self.env['decimal.precision'].precision_get('Product Unit')
        for location in self:
            quantity = quantities.get(location.id, 0.0)
            location.om_plan_quantity = quantity
            if float_compare(quantity, 0.0, precision_digits=digits) <= 0:
                location.om_plan_fill = 'empty'
            elif location.om_plan_capacity and float_compare(
                    quantity, location.om_plan_capacity, precision_digits=digits) >= 0:
                location.om_plan_fill = 'full'
            else:
                location.om_plan_fill = 'stock'
            lines = sorted(
                ((product, qty) for product, qty in products.get(location.id, {}).items()
                 if not float_is_zero(qty, precision_digits=digits)),
                key=lambda line: -line[1])
            text = [f"{product.display_name}: {qty:g} {product.uom_id.name}" for product, qty in lines[:PRODUCT_LINES]]
            if len(lines) > PRODUCT_LINES:
                text.append(self.env._("and %s more", len(lines) - PRODUCT_LINES))
            location.om_plan_products = '\n'.join(text)

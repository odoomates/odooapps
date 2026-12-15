from collections import defaultdict

from odoo import fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    om_negative_policy = fields.Selection([
        ('product', 'Follow the Product'),
        ('allow', 'Allow'),
        ('warn', 'Warn'),
        ('block', 'Block'),
    ], 'Negative Stock', default='product', required=True,
        help="When an order takes more than the stock of the location this Point of Sale sells from.\n"
             "Follow the Product: the policy of the product, its category, the location, the warehouse or the company.")
    om_negative_show_stock = fields.Boolean('Show Stock on Products', default=True)

    def om_negative_get_stock(self, product_ids):
        """ The stock and the policy of the products, for the Point of Sale screen. """
        self.ensure_one()
        self.check_access('read')
        products = self.env['product.product'].sudo().with_context(active_test=False).search([
            ('id', 'in', product_ids)])
        stock, kits = self.sudo()._om_negative_get_stock(products)
        return {
            'products': {
                product.id: {
                    'name': product.display_name,
                    'unit': product.uom_id.name,
                    'quantity': data['quantity'],
                    'tolerance': max(product.om_negative_tolerance, 0.0),
                    'policy': 'allow' if data['exception'] else data['policy'],
                } for product, data in stock.items()
            },
            'kits': {
                kit.id: [[component.id, quantity] for component, quantity in components.items() if component in stock]
                for kit, components in kits.items()
            },
            'location': self.sudo().picking_type_id.default_location_src_id.display_name,
            'can_override': self.env['om.stock.negative']._can_override()
            or self.env.user.has_group('point_of_sale.group_pos_manager'),
        }

    def _om_negative_get_stock(self, products):
        """ The stock left in the location this POS sells from, for the storable products and the components of the
        kits. The orders already paid whose stock moves at the closing of their session are taken off.

        :return: tuple ({product: {quantity, policy, source, exception}}, {kit: {component: quantity}})
        """
        self.ensure_one()
        Negative = self.env['om.stock.negative']
        company = self.company_id
        location = self.picking_type_id.default_location_src_id
        kits = products._om_negative_get_components(company)
        products = products.filtered(lambda product: product not in kits)
        products |= self.env['product.product'].union(
            component for components in kits.values() for component in components)
        products = products.filtered('is_storable')
        quantities = dict(self.env['stock.quant']._read_group(
            [('product_id', 'in', products.ids), ('location_id', 'child_of', location.ids)],
            ['product_id'], ['quantity:sum'],
        ))
        waiting = self._om_negative_get_waiting_quantities(location)
        exceptions = Negative._get_exceptions(company)
        stock = {}
        for product in products:
            policy, source = self._om_negative_get_policy(product, location, company)
            stock[product] = {
                'quantity': product.uom_id.round(quantities.get(product, 0.0) - waiting.get(product, 0.0)),
                'policy': policy,
                'source': source,
                'exception': exceptions.filtered(lambda exc, product=product: exc._matches(product, location))[:1],
            }
        return stock, kits

    def _om_negative_get_policy(self, product, location, company):
        if self.om_negative_policy and self.om_negative_policy != 'product':
            return self.om_negative_policy, self
        return self.env['om.stock.negative']._get_policy(product, location, company)

    def _om_negative_get_waiting_quantities(self, location):
        """ What the paid orders of the open sessions still have to take from the location. """
        waiting = defaultdict(float)
        domain = [
            ('order_id.session_id.state', '!=', 'closed'),
            ('order_id.session_id.update_stock_at_closing', '=', True),
            ('order_id.session_id.config_id.picking_type_id.default_location_src_id', 'child_of', location.ids),
            ('order_id.state', 'in', ('paid', 'done')),
            ('order_id.shipping_date', '=', False),
            ('order_id.picking_ids', '=', False),
            ('product_id.type', '=', 'consu'),
        ]
        Line = self.env['pos.order.line']
        if 'sale_order_line_id' in Line._fields:
            # A settled sales order may be delivered already, in part or in full.
            for line in Line.search([*domain, ('sale_order_line_id', '!=', False)]):
                waiting[line.product_id] += line._get_qty_to_move()
            domain.append(('sale_order_line_id', '=', False))
        for product, quantity in Line._read_group(domain, ['product_id'], ['qty:sum']):
            waiting[product] += quantity
        kits = self.env['product.product'].union(waiting)._om_negative_get_components(self.company_id)
        for kit, components in kits.items():
            quantity = waiting.pop(kit)
            for component, component_quantity in components.items():
                waiting[component] += quantity * component_quantity
        return waiting

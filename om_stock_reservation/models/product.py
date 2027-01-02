from odoo import models
from odoo.fields import Domain

from odoo.addons.stock.models.product import PY_OPERATORS


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _om_reservation_claimed(self, domain):
        """ What is held, and what is kept back for nobody in particular, in the locations of the context.

        :return: dict product -> quantity
        """
        if not self.env['stock.warehouse'].sudo().search([('om_reservation_used', '=', True)], limit=1):
            return {}
        Hold = self.env['om.stock.reservation.hold'].sudo()
        domain = Domain(domain) & Domain(self._get_domain_locations()[0])
        claimed = dict(Hold._read_group(
            domain & Domain(Hold._get_active_domain()), ['product_id'], ['quantity_left:sum']))
        for product, quantity in self.env['om.stock.reservation.keep'].sudo()._read_group(
            domain & Domain('is_restricted', '=', False), ['product_id'], ['quantity:sum'],
        ):
            claimed[product] = claimed.get(product, 0.0) + quantity
        return claimed

    def _compute_quantities_dict(self, lot_id, owner_id, package_id, from_date=False, to_date=False):
        res = super()._compute_quantities_dict(lot_id, owner_id, package_id, from_date=from_date, to_date=to_date)
        if lot_id is not None or owner_id is not None or package_id is not None:
            return res
        claimed = self._om_reservation_claimed([('product_id', 'in', self._origin.ids)])
        for product in self if claimed else ():
            quantity, free = claimed.get(product._origin, 0.0), res[product.id]['free_qty']
            if quantity and free > 0:
                res[product.id]['free_qty'] = product.uom_id.round(max(free - quantity, 0.0))
        return res

    def _search_field_by_quants(
        self, operator, value, lot_id=False, owner_id=False, package_id=False, field="qty_available",
    ):
        res = super()._search_field_by_quants(operator, value, lot_id, owner_id, package_id, field)
        if field != 'free_qty' or lot_id or owner_id or package_id or res is NotImplemented:
            return res
        products = self.env['product.product'].union(*self._om_reservation_claimed([]))
        if not products:
            return res
        compare = PY_OPERATORS[operator]
        value = float(value) if isinstance(value, (int, float, str)) else {float(number) for number in value}
        return list(set(res) - set(products.ids) | {
            product.id for product in products if compare(product.with_env(self.env).free_qty, value)
        })

    def action_om_reservation_screen(self):
        self.ensure_one()
        return self.env['om.stock.reservation.screen']._open(self)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_om_reservation_screen(self):
        self.ensure_one()
        return self.env['om.stock.reservation.screen']._open(self.product_variant_ids[:1])

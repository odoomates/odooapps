from odoo import models
from odoo.exceptions import UserError


class SubscriptionCartError(UserError):
    """A subscription product that cannot be added to the cart, with the reason for the customer."""


def _to_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _website_subscription_lines(self):
        return self.order_line.filtered(
            lambda line: not line.display_type and line.product_id.sudo().is_subscription_product)

    def _website_subscription_plan_for(self, product, plan_id=None):
        """Plan of the cart for `product`: the plan chosen by the customer, the plan of the cart or the
        first plan offered for the product, among the plans published with a price for it."""
        self.ensure_one()
        plans = product.product_tmpl_id._get_website_subscription_plans(
            self.website_id, product=product, pricelist=self.pricelist_id)
        if not plans:
            raise SubscriptionCartError(self.env._(
                '%(product)s cannot be bought online yet: it has no recurring plan published on the website.',
                product=product.display_name))
        plan = plans.filtered(lambda p: p.id == plan_id)
        if not plan and self.subscription_plan_id in plans:
            plan = self.subscription_plan_id
        return plan or plans[:1]

    def _website_set_subscription_plan(self, plan, product):
        """Make the cart a subscription of `plan`; a cart holds the subscription products of one plan."""
        self.ensure_one()
        if self.subscription_plan_id == plan:
            return
        if self.subscription_plan_id and self._website_subscription_lines():
            raise SubscriptionCartError(self.env._(
                'Your cart already holds a subscription billed with the plan "%(plan)s". %(product)s cannot be '
                'added with the plan "%(new_plan)s": complete this order first, or remove the subscription '
                'products from your cart.',
                plan=self.subscription_plan_id.name, product=product.display_name, new_plan=plan.name))
        self.subscription_plan_id = plan

    def _cart_update(self, product_id, line_id=None, add_qty=0, set_qty=0, **kwargs):
        plan_id = _to_int(kwargs.pop('subscription_plan_id', None))
        product = self.env['product.product'].browse(product_id)
        if (self.website_id and self.state == 'draft' and not line_id
                and (_to_int(set_qty) or _to_int(add_qty)) > 0 and product.sudo().is_subscription_product):
            plan = self._website_subscription_plan_for(product, plan_id)
            self._website_set_subscription_plan(plan, product)
        values = super()._cart_update(product_id, line_id=line_id, add_qty=add_qty, set_qty=set_qty, **kwargs)
        self._website_subscription_clear_plan()
        return values

    def _website_subscription_merge(self, plan):
        """Bring the subscription products of a cart merged with an older one, whose plan was `plan`, to one
        plan and its prices. The products that are not offered with this plan are removed."""
        self.ensure_one()
        lines = self._website_subscription_lines()
        if lines:
            plan = self.subscription_plan_id or plan or self._website_subscription_plan_for(lines[:1].product_id)
            refused = lines.filtered(
                lambda line: plan not in line.product_id.product_tmpl_id._get_website_subscription_plans(
                    self.website_id, product=line.product_id, pricelist=self.pricelist_id))
            if refused:
                self.shop_warning = self.env._(
                    'Removed from your cart, not available with the plan "%(plan)s": %(products)s',
                    plan=plan.name, products=', '.join(refused.product_id.mapped('display_name')))
                refused.unlink()
            self.subscription_plan_id = plan
            self._recompute_prices()
        self._website_subscription_clear_plan()

    def _website_subscription_clear_plan(self):
        """A cart without subscription products is not a subscription anymore."""
        for order in self.filtered(lambda o: o.website_id and o.state == 'draft' and o.subscription_plan_id):
            if not order._website_subscription_lines():
                order.subscription_plan_id = False

    def _website_subscription_recurring_amount(self):
        """Total of each period, taxes included as the total of the cart."""
        self.ensure_one()
        return sum(self.order_line.filtered('subscription_recurring').mapped('price_total'))

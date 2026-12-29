from odoo.http import request, route

from odoo.addons.website_sale.controllers.product_configurator import (
    WebsiteSaleProductConfiguratorController,
)

from ..models.sale_order import SubscriptionCartError
from .main import _get_refused_values


class WebsiteSaleSubscriptionConfiguratorController(WebsiteSaleProductConfiguratorController):

    @route()
    def website_sale_product_configurator_update_cart(self, *args, **kwargs):
        try:
            with request.env.cr.savepoint():
                return super().website_sale_product_configurator_update_cart(*args, **kwargs)
        except SubscriptionCartError as error:
            return _get_refused_values(error)

    def _get_basic_product_information(
        self, product_or_template, pricelist, combination, currency=None, date=None, **kwargs
    ):
        """Show the recurring price of subscription products in the product configurator."""
        info = super()._get_basic_product_information(
            product_or_template, pricelist, combination, currency=currency, date=date, **kwargs)
        if not request.is_frontend or not product_or_template.sudo().is_subscription_product:
            return info
        is_variant = product_or_template.is_product_variant
        template = product_or_template.product_tmpl_id if is_variant else product_or_template
        plans = template._get_website_subscription_prices(
            request.website, product_or_template if is_variant else None, pricelist)
        if not plans:
            return info
        plan_ids = [plan['id'] for plan in plans]
        try:
            plan_id = int(kwargs.get('subscription_plan_id') or 0)
        except (TypeError, ValueError):
            plan_id = 0
        if plan_id not in plan_ids:
            cart_plan_id = request.website.sale_get_order().subscription_plan_id.id
            plan_id = cart_plan_id if cart_plan_id in plan_ids else plan_ids[0]
        plan = next(plan for plan in plans if plan['id'] == plan_id)
        info['price'] = plan['price']
        info['description_sale'] = request.env._(
            '%(plan)s subscription, billed every %(period)s', plan=plan['name'], period=plan['period'])
        for key in ('strikethrough_price', 'base_unit_price', 'base_unit_name'):
            info.pop(key, None)
        return info

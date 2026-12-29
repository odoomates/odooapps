from odoo.http import request, route

from odoo.addons.website_sale.controllers.variant import WebsiteSaleVariantController

from ..models.sale_order import _to_int


class WebsiteSaleSubscriptionVariantController(WebsiteSaleVariantController):

    @route()
    def get_combination_info_website(
        self, product_template_id, product_id, combination, add_qty, parent_combination=None,
        **kwargs
    ):
        """Return the prices of the plan chosen on the product page."""
        plan_id = _to_int(kwargs.get('subscription_plan_id'))
        if plan_id:
            request.update_context(website_subscription_plan_id=plan_id)
        return super().get_combination_info_website(
            product_template_id, product_id, combination, add_qty,
            parent_combination=parent_combination, **kwargs)

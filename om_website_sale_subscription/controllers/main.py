from odoo.http import request, route

from odoo.addons.website_sale.controllers.main import WebsiteSale

from ..models.sale_order import SubscriptionCartError


class WebsiteSaleSubscription(WebsiteSale):

    @route()
    def cart(self, access_token=None, revive='', **post):
        plan = request.env['om.subscription.plan'].sudo()
        merged = revive == 'merge' and access_token and request.website.sale_get_order()
        if merged:
            plan = request.env['sale.order'].sudo().search(
                [('access_token', '=', access_token)], limit=1).subscription_plan_id
        response = super().cart(access_token=access_token, revive=revive, **post)
        if merged:
            merged._website_subscription_merge(plan)
            return request.redirect('/shop/cart')
        return response

    @route()
    def cart_update(self, *args, **kwargs):
        try:
            with request.env.cr.savepoint():
                return super().cart_update(*args, **kwargs)
        except SubscriptionCartError as error:
            request.website.sale_get_order(force_create=True).shop_warning = str(error)
            return request.redirect('/shop/cart')

    @route()
    def cart_update_json(self, *args, **kwargs):
        try:
            with request.env.cr.savepoint():
                return super().cart_update_json(*args, **kwargs)
        except SubscriptionCartError as error:
            return _get_refused_values(error)


def _get_refused_values(error):
    """Values of a cart left as it was, with the reason to show to the customer."""
    return {
        'line_id': False,
        'quantity': 0,
        'cart_quantity': request.website.sale_get_order().cart_quantity,
        'notification_info': {'warning': str(error)},
        'subscription_refused': True,
    }

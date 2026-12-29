from odoo.http import request, route

from odoo.addons.website_sale.controllers.cart import Cart


class WebsiteSaleSubscriptionCart(Cart):

    @route()
    def cart(self, id=None, access_token=None, revive_method='', **post):
        """Bring the products of an abandoned cart, merged with the current one, to one plan."""
        cart = request.cart
        abandoned = self.env['sale.order'].sudo()
        if cart and id and access_token:
            abandoned = abandoned.browse(int(id)).exists()
        plan = abandoned.subscription_plan_id
        lines = abandoned.order_line
        response = super().cart(id=id, access_token=access_token, revive_method=revive_method, **post)
        if lines and abandoned != cart and lines.exists().order_id == cart:
            cart._website_subscription_merge(plan)
            return request.redirect('/shop/cart')
        return response

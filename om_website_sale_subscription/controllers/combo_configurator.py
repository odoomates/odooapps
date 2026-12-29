from odoo.http import request, route

from odoo.addons.website_sale.controllers.combo_configurator import (
    WebsiteSaleComboConfiguratorController,
)

from ..models.sale_order import SubscriptionCartError
from .main import _get_refused_values


class WebsiteSaleSubscriptionComboController(WebsiteSaleComboConfiguratorController):

    @route()
    def website_sale_combo_configurator_update_cart(self, *args, **kwargs):
        try:
            with request.env.cr.savepoint():
                return super().website_sale_combo_configurator_update_cart(*args, **kwargs)
        except SubscriptionCartError as error:
            return _get_refused_values(error)

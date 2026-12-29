from odoo import models


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    def _get_website_subscription_order(self, values):
        """The website subscription being paid in the payment context `values`, if any."""
        order_id = values.get('sale_order_id')
        if not order_id:
            return self.env['sale.order']
        order = self.env['sale.order'].sudo().browse(int(order_id)).exists()
        if order.website_id and order.is_subscription and order.state in ('draft', 'sent'):
            return order
        return self.env['sale.order']

    def _is_tokenization_required(self, **kwargs):
        required = super()._is_tokenization_required(**kwargs)
        if required:
            # When the website allows subscriptions without a saved payment method, offer the providers that
            # cannot save it and let the customer choose whether to save it: the invoices are sent by email
            # when nothing is saved.
            order = self._get_website_subscription_order(kwargs)
            if order and order.website_id.subscription_payment_mode == 'any':
                return False
        return required

    def _get_compatible_providers(
        self, company_id, partner_id, amount, *args, is_express_checkout=False, **kwargs
    ):
        if is_express_checkout:
            order = self._get_website_subscription_order(kwargs)
            if order and order.website_id.subscription_payment_mode != 'any':
                # Express checkout does not save the payment method for the next invoices.
                return self.browse()
        return super()._get_compatible_providers(
            company_id, partner_id, amount, *args, is_express_checkout=is_express_checkout, **kwargs)

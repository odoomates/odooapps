from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.website_sale.controllers.payment import PaymentPortal


class WebsiteSaleSubscriptionPaymentPortal(PaymentPortal):

    def _validate_transaction_for_order(self, transaction, sale_order):
        """Subscriptions bought online save the payment method, unless the website allows otherwise."""
        res = super()._validate_transaction_for_order(transaction, sale_order)
        order = sale_order.sudo()
        if (order.is_subscription and order.website_id.subscription_payment_mode != 'any'
                and not (transaction.tokenize or transaction.token_id)):
            raise ValidationError(request.env._(
                'This order is a subscription: pay it with a payment method that can be saved for the '
                'next invoices.'))
        return res

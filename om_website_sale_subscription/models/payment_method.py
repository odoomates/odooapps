from odoo import models


class PaymentMethod(models.Model):
    _inherit = 'payment.method'

    def _get_compatible_payment_methods(
        self, provider_ids, partner_id, currency_id=None, force_tokenization=False,
        is_express_checkout=False, report=None, **kwargs
    ):
        """Offer only the methods that can be saved to pay a subscription bought on the website."""
        if not force_tokenization:
            order = self.env['payment.provider']._get_website_subscription_order(kwargs)
            force_tokenization = bool(order) and order.website_id.subscription_payment_mode != 'any'
        return super()._get_compatible_payment_methods(
            provider_ids, partner_id, currency_id=currency_id, force_tokenization=force_tokenization,
            is_express_checkout=is_express_checkout, report=report, **kwargs)

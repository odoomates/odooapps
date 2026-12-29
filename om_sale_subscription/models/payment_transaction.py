import logging

import requests
from dateutil.relativedelta import relativedelta
from urllib3.exceptions import MaxRetryError

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    subscription_id = fields.Many2one('sale.order', readonly=True,
                                      index='btree_not_null')
    subscription_check_requested = fields.Boolean(
        string='Payment Check Requested', readonly=True, copy=False,
        help='The responsible of the subscription was asked to check this payment, whose result is unknown.')

    @api.model
    def _get_subscription_unconfirmed(self):
        """Charges of saved payment methods whose result did not arrive, not reported yet."""
        transactions = self.sudo().search([
            ('subscription_id', '!=', False),
            ('operation', '=', 'offline'),
            ('state', '=', 'draft'),
            ('subscription_check_requested', '=', False),
            ('create_date', '<', fields.Datetime.now() - relativedelta(hours=1)),
        ])
        waiting = self.env['payment.data'].sudo().search([
            ('transaction_id', 'in', transactions.ids), ('errored', '=', False)])
        return transactions - waiting.transaction_id

    def _subscription_charge(self):
        """Charge the saved payment method, as `_charge_with_token` does, but a payment whose answer is lost
        stays without a result: the customer may have been charged, so it is not tried again."""
        self.ensure_one()
        self._ensure_provider_is_active()
        self._log_sent_message()
        try:
            self._send_payment_request()
        except ValidationError as error:
            if self._subscription_is_answer_lost(error.__context__):
                _logger.warning('The answer of the provider for the payment %s is lost', self.reference)
            else:
                # Nothing was charged: safe to replay.
                self.with_context(payment_safe_write=True)._set_error(str(error))
                self._try_post_process()

    @api.model
    def _subscription_is_answer_lost(self, cause):
        """Whether the connection failed after the provider was reached: it may have charged the customer."""
        if isinstance(cause, requests.exceptions.ConnectionError):
            never_reached = isinstance(cause, requests.exceptions.ConnectTimeout) or (
                cause.args and isinstance(cause.args[0], MaxRetryError))
            return not never_reached
        return isinstance(cause, requests.exceptions.Timeout)

    def _post_process(self):
        for tx in self:
            orders = (tx.subscription_id | tx.sale_order_ids | tx.invoice_ids.subscription_id).filtered(
                'is_subscription')
            if tx.state == 'done' and tx.token_id:
                # Keep the payment method of the customer to charge the next invoices.
                orders.filtered(lambda o: not o.subscription_token_id).sudo().subscription_token_id = tx.token_id
            if tx.state in ('done', 'authorized'):
                orders.sudo()._subscription_payment_succeeded(tx)
            elif tx.state in ('error', 'cancel') and tx.subscription_id:
                tx.subscription_id.sudo()._subscription_payment_failed(tx)
        # Invoices posted while processing an online payment are paid by it and sent by the payment flow.
        return super(PaymentTransaction, self.with_context(subscription_skip_post_actions=True))._post_process()

    def _invoice_sale_orders(self):
        # Invoice the first period of the subscriptions paid online, so the payment is reconciled with it.
        res = super()._invoice_sale_orders()
        today = fields.Date.context_today(self)
        for tx in self.filtered(lambda t: t.state == 'done'):
            orders = tx.sale_order_ids.filtered(
                lambda o: o.subscription_state == 'progress' and o._subscription_is_due(today))
            invoices = orders.sudo()._subscription_create_invoices()
            if invoices:
                invoices.action_post()
                tx.invoice_ids = [Command.link(invoice.id) for invoice in invoices]
        return res

import logging
import secrets
from datetime import datetime

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

WEBHOOK_ROUTE = '/om_foodics/webhook'
ORDER_EVENTS = {'order.created', 'order.updated', 'order.delivery.created', 'order.delivery.updated',
                'customer.order.created', 'customer.order.updated', 'application.order.updated'}


class OmFoodicsBackend(models.Model):
    """ Webhooks: Foodics tells Odoo that an order, a customer or the menu changed. A webhook only
    queues a job (the business day of the order, the customer, the menu); the job reads Foodics as the
    scheduled sync does. """
    _inherit = 'om.foodics.backend'  # pylint: disable=consider-merging-classes-inherited

    webhook_enabled = fields.Boolean(
        string='Receive Webhooks', copy=False,
        help="Foodics calls the webhook address when an order, a customer or the menu changes: the business day "
             "of the order (once closed), the customer or the menu is queued at once instead of waiting for the "
             "scheduled sync.")
    webhook_token = fields.Char(groups='base.group_system', copy=False, readonly=True)
    webhook_url = fields.Char(string='Webhook Address', compute='_compute_webhook_url',
                              groups='om_connector_base.group_om_connector_manager',
                              help="Give this address to Foodics as the webhook URL of your app. It holds a secret: "
                                   "make a new one if it was shared by mistake.")

    @api.depends('webhook_enabled')
    def _compute_webhook_url(self):
        base_url = self.get_base_url().rstrip('/')
        for backend in self:
            token = backend.sudo().webhook_token
            backend.webhook_url = f'{base_url}{WEBHOOK_ROUTE}/{token}' if backend.webhook_enabled and token else False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('webhook_enabled'):
                vals['webhook_token'] = secrets.token_urlsafe(32)
        return super().create(vals_list)

    def write(self, vals):
        result = super().write(vals)
        if vals.get('webhook_enabled'):
            for backend in self.filtered(lambda b: not b.sudo().webhook_token):
                backend.sudo().with_context(om_foodics_switching=True).webhook_token = secrets.token_urlsafe(32)
        return result

    def action_webhook_new_token(self):
        """ A new secret in the webhook address: the old address stops working. """
        self.check_access('write')
        for backend in self:
            backend.sudo().with_context(om_foodics_switching=True).webhook_token = secrets.token_urlsafe(32)
        return True

    @api.model
    def _fdk_webhook_backend(self, token):
        """ The account of the webhook address ``token``, when it receives webhooks. """
        if not token or len(token) < 20:
            return self.browse()
        backend = self.sudo().search([('webhook_token', '=', token)], limit=1)
        if not backend or not backend.webhook_enabled or not secrets.compare_digest(backend.webhook_token, token):
            return self.browse()
        return backend

    # ------------------------------------------------------------------
    # Receive: queue a job, nothing else
    # ------------------------------------------------------------------

    def _fdk_receive_webhook(self, payload):
        """ Queue the job of the webhook ``payload``. Gives the job, or None when there is nothing to do
        (the account is switched or not connected, the order is not a closed sale or return, or it is in
        Odoo already). """
        self.ensure_one()
        if not isinstance(payload, dict) or self.mode == 'switched' or self.state != 'connected':
            return None
        reference = str((payload.get('business') or {}).get('reference') or '')
        if reference and self.business_reference and reference != self.business_reference:
            _logger.info("Foodics webhook for %s from business %s: ignored", self.display_name, reference)
            return None
        # a finished job of the same key is queued again only with a new payload
        queued = datetime.now().isoformat()
        event = payload.get('event') or ''
        if event in ORDER_EVENTS:
            return self._fdk_webhook_order(payload.get('order') or {}, queued)
        if event == 'customer.created':
            customer_id = (payload.get('customer') or {}).get('id')
            if customer_id:
                return self._connector_enqueue(
                    '_connector_job_webhook_customer', {'customer': customer_id, 'queued': queued},
                    name=self.env._("Foodics customer %(customer)s", customer=customer_id),
                    dedupe_key=f'webhook-customer:{customer_id}', priority=15)
            return None
        if event == 'menu.updated':
            return self._connector_enqueue_once('_connector_job_import_menu', name=self.env._("Import the menu"))
        return None

    def _fdk_webhook_order(self, order, queued):
        """ The business day of the closed order ``order`` (or its return) is queued, once. """
        branch = self.branch_ids.filtered(lambda b: b.external_id == (order.get('branch') or {}).get('id'))
        date = fields.Date.to_date(order.get('business_date')) if order.get('business_date') else None
        if not order.get('id') or not branch or not branch.import_orders or not date \
                or (self.start_date and date < self.start_date) or not self._fdk_order_to_import(order):
            return None
        day = fields.Date.to_string(date)
        return self._connector_enqueue(
            '_connector_job_webhook_day', {'branch': branch.id, 'date': day, 'queued': queued},
            name=self.env._("Sales of %(branch)s on %(date)s (webhook)", branch=branch.name, date=day),
            dedupe_key=f'webhook-day:{branch.id}:{day}', priority=15)

    # ------------------------------------------------------------------
    # Jobs of the webhooks
    # ------------------------------------------------------------------

    def _connector_job_webhook_day(self, job):
        return job.backend._fdk_job_webhook_day(job.payload or {})

    def _fdk_job_webhook_day(self, payload):
        """ A day already imported is imported again (its new orders only); a later day is left to the
        closed days of the scheduled sync, in their order, so that no day is skipped. """
        self.ensure_one()
        self._fdk_check_active()
        branch = self.env['om.foodics.branch'].browse(payload.get('branch')).exists()
        if not branch:
            return self.env._("The branch is not linked anymore.")
        day = fields.Date.to_date(payload['date'])
        if branch.last_day and day <= branch.last_day:
            return self._fdk_import_day(branch, day)
        jobs = self._fdk_schedule_orders()
        return self.env._("%(count)s closed business days queued.", count=len(jobs))

    def _connector_job_webhook_customer(self, job):
        backend = job.backend
        backend._fdk_check_active()
        partner = backend._fdk_customer({'id': (job.payload or {}).get('customer')})
        return backend.env._("Customer %(name)s", name=partner.display_name or '?')

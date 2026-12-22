import json
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import DAY, FoodicsCommon, _line, _order, _payment, mock_foodics

LATE_ORDER = _order('o-7', '00007', 4, 5.75, '2026-12-01 19:00:00', products=[_line('p-cola', 1, 5.75, 5.75)],
                    payments=[_payment('pm-card', 5.75, '2026-12-01 19:00:00')])


def webhook(order, event='order.updated', reference=100001):
    return {'timestamp': 1764572400, 'event': event, 'business': {'name': 'Shawarma House', 'reference': reference},
            'order': order}


@tagged('post_install', '-at_install')
class TestFoodicsWebhookJobs(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connect()
        cls.import_menu()
        cls.backend.webhook_enabled = True

    def jobs(self, method):
        return self.env['om.connector.job'].search(self.backend._connector_job_domain()
                                                   + [('method_name', '=', method)])

    def test_token(self):
        token = self.backend.sudo().webhook_token
        self.assertTrue(token and len(token) >= 40)
        self.assertTrue(self.backend.webhook_url.endswith(f'/om_foodics/webhook/{token}'))
        self.assertEqual(self.env['om.foodics.backend']._fdk_webhook_backend(token), self.backend)
        self.backend.action_webhook_new_token()
        self.assertFalse(self.env['om.foodics.backend']._fdk_webhook_backend(token), "the old address stops")
        self.backend.webhook_enabled = False
        self.assertFalse(self.env['om.foodics.backend']._fdk_webhook_backend(self.backend.sudo().webhook_token))

    def test_late_order_of_an_imported_day(self):
        self.import_day()
        job = self.backend._fdk_receive_webhook(webhook(LATE_ORDER))
        self.assertEqual(job.method_name, '_connector_job_webhook_day')
        self.assertEqual(job.payload['date'], DAY)
        # Foodics sends it again: still one job
        self.assertEqual(self.backend._fdk_receive_webhook(webhook(LATE_ORDER, 'order.created')), job)
        self.assertEqual(len(self.jobs('_connector_job_webhook_day')), 1)
        self.assertFalse(self.foodics_order('o-7'), "the webhook writes nothing itself")
        job.state = 'done'
        self.assertEqual(self.backend._fdk_receive_webhook(webhook(LATE_ORDER)), job)
        self.assertEqual(job.state, 'pending', "a webhook after the job ran queues it again")
        with mock_foodics(self.routes(orders=self.sample() + [LATE_ORDER])):
            self.backend._fdk_job_webhook_day(job.payload)
        late = self.foodics_order('o-7')
        self.assertTrue(late)
        self.assertEqual(late.session_id.state, 'closed')
        self.assertEqual(self.env['pos.order'].search_count([('session_id', '=', late.session_id.id)]), 1)

    def test_nothing_to_do(self):
        self.import_day()
        orders = {o['id']: o for o in self.sample()}
        self.assertIsNone(self.backend._fdk_receive_webhook(webhook(orders['o-1'])), "in Odoo already")
        self.assertIsNone(self.backend._fdk_receive_webhook(webhook(orders['o-5'])), "void")
        self.assertIsNone(self.backend._fdk_receive_webhook(webhook(LATE_ORDER, reference=999)), "other business")
        early = dict(LATE_ORDER, business_date=fields.Date.to_string(self.backend.start_date - timedelta(days=1)))
        self.assertIsNone(self.backend._fdk_receive_webhook(webhook(early)), "before the start date")
        self.assertIsNone(self.backend._fdk_receive_webhook({'event': 'order.updated', 'order': {}}))
        self.backend.mode = 'switched'
        self.assertIsNone(self.backend._fdk_receive_webhook(webhook(LATE_ORDER)), "switched")
        self.assertFalse(self.jobs('_connector_job_webhook_day'))

    def test_day_not_imported_yet_follows_the_schedule(self):
        """ A day after the last imported one is not imported alone: the closed days are queued in order,
        so that no day is skipped. """
        job = self.backend._fdk_receive_webhook(webhook(LATE_ORDER))
        with mock_foodics(self.routes()):
            self.backend._fdk_job_webhook_day(job.payload)
        self.assertFalse(self.foodics_order('o-7'))
        self.assertTrue(self.jobs('_connector_job_import_day'))
        self.assertFalse(self.branch().last_day)

    def test_customer_and_menu(self):
        job = self.backend._fdk_receive_webhook({'event': 'customer.created', 'customer': {'id': 'cu-2'}})
        self.assertEqual(job.method_name, '_connector_job_webhook_customer')
        routes = self.routes()
        routes['GET customers/cu-2'] = {'data': {'id': 'cu-2', 'name': 'Omar Khalid', 'phone': '502222222',
                                                 'dial_code': 966}}
        with mock_foodics(routes):
            self.backend._connector_job_webhook_customer(job)
        self.assertEqual(self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-2').name, 'Omar Khalid')
        menu = self.backend._fdk_receive_webhook({'event': 'menu.updated', 'entity': {'type': 'product', 'id': 'x'}})
        self.assertEqual(menu.method_name, '_connector_job_import_menu')
        self.assertEqual(self.backend._fdk_receive_webhook({'event': 'menu.updated'}), menu, "queued once")


@tagged('post_install', '-at_install')
class TestFoodicsWebhookRoute(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['om.foodics.backend'].create({
            'name': 'Webhooks', 'access_token': 't', 'webhook_enabled': True, 'start_date': DAY})
        cls.backend.write({'state': 'connected', 'business_reference': '100001'})
        cls.branch = cls.env['om.foodics.branch'].create({
            'backend_id': cls.backend.id, 'external_id': 'br-1', 'name': 'Olaya'})
        cls.token = cls.backend.sudo().webhook_token

    def post(self, payload, token=None):
        return self.url_open(f'/om_foodics/webhook/{token or self.token}', data=json.dumps(payload).encode(),
                             headers={'Content-Type': 'application/json'})

    def jobs(self):
        return self.env['om.connector.job'].search(self.backend._connector_job_domain())

    def test_queued(self):
        response = self.post(webhook(LATE_ORDER))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.post(webhook(LATE_ORDER)).status_code, 200)
        self.assertEqual(self.jobs().mapped('method_name'), ['_connector_job_webhook_day'])

    @mute_logger('odoo.addons.om_foodics.models.om_foodics_webhook')
    def test_refused(self):
        self.assertEqual(self.post(webhook(LATE_ORDER), token='x' * 43).status_code, 404)
        self.assertEqual(self.url_open(f'/om_foodics/webhook/{self.token}', data=b'{not json',
                                       headers={'Content-Type': 'application/json'}).status_code, 400)
        self.assertEqual(self.post(webhook(LATE_ORDER, reference=5)).status_code, 200)
        self.backend.webhook_enabled = False
        self.assertEqual(self.post(webhook(LATE_ORDER)).status_code, 404, "off: unknown address")
        self.assertFalse(self.jobs())

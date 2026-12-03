import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged

REQUEST = 'odoo.addons.om_account_bank_feed_saltedge.models.saltedge_api.requests.request'


def _response(status, payload):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = payload
    response.headers = {}
    response.reason = 'Error'
    return response


@tagged('post_install', '-at_install')
class TestSaltEdgeSetup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.env['ir.config_parameter'].sudo().set_str('web.base.url', 'https://odoo.example.com')

    def wizard(self):
        return self.env['bank.feed.connect.wizard'].create({'provider': 'saltedge'})

    def test_steps(self):
        wizard = self.wizard()
        self.assertEqual(wizard._steps(), ['start', 'saltedge_account', 'saltedge_keys', 'sync', 'accounts'])
        wizard.action_next()
        self.assertEqual(wizard.step, 'saltedge_account')
        wizard.action_next()
        self.assertEqual(wizard.step, 'saltedge_keys')
        self.env.company.write({'saltedge_app_id': False, 'saltedge_secret': False})
        with self.assertRaises(UserError):
            wizard.action_next()
        wizard.write({'saltedge_app_id': 'app', 'saltedge_secret': 'secret'})
        self.assertEqual(self.env.company.saltedge_app_id, 'app', "the keys are saved on the company")
        wizard.action_next()
        self.assertEqual(wizard.step, 'sync')

    def test_addresses(self):
        wizard = self.wizard()
        self.assertTrue(wizard.base_url_public)
        self.assertEqual(wizard.saltedge_callback_success, 'https://odoo.example.com/bank_feed/saltedge/callback/success')
        self.assertEqual(wizard.saltedge_callback_fail, 'https://odoo.example.com/bank_feed/saltedge/callback/fail')
        self.assertEqual(wizard.saltedge_callback_notify, 'https://odoo.example.com/bank_feed/saltedge/callback/notify')
        self.assertEqual(wizard.saltedge_callback_destroy,
                         'https://odoo.example.com/bank_feed/saltedge/callback/destroy')
        self.assertTrue(wizard.return_url.startswith('https://odoo.example.com/bank_feed/callback/'))
        self.env['ir.config_parameter'].sudo().set_str('web.base.url', 'http://localhost:8069')
        self.assertFalse(self.wizard().base_url_public)

    def test_test_connection(self):
        wizard = self.wizard()
        wizard.write({'saltedge_app_id': 'app', 'saltedge_secret': 'secret'})
        with patch(REQUEST, return_value=_response(200, {'data': []})) as request:
            wizard.action_saltedge_test()
        self.assertEqual(request.call_args.args[:2], ('GET', 'https://www.saltedge.com/api/v6/countries'))
        self.assertEqual(request.call_args.kwargs['headers']['App-id'], 'app')
        self.assertIn('text-success', wizard.saltedge_check)
        refused = {'error': {'class': 'ClientNotFound', 'message': 'Wrong <b>keys</b>'}}
        with patch(REQUEST, return_value=_response(401, refused)):
            wizard.action_saltedge_test()
        self.assertIn('text-danger', wizard.saltedge_check)
        self.assertIn('ClientNotFound', wizard.saltedge_check)
        self.assertNotIn('<b>keys', wizard.saltedge_check, "the message of Salt Edge is escaped")

    def test_test_connection_needs_manager(self):
        wizard = self.wizard()
        self.env.user.group_ids -= self.env.ref('account.group_account_manager')
        with self.assertRaises(Exception):
            wizard.action_saltedge_test()


@tagged('post_install', '-at_install')
class TestSaltEdgeCallback(HttpCase):

    def test_callbacks_acknowledged(self):
        self.authenticate(None, None)  # no user: Salt Edge calls without a login
        for kind in ('success', 'fail', 'notify', 'destroy'):
            response = self.url_open(f'/bank_feed/saltedge/callback/{kind}', data=json.dumps({'data': {}}),
                                     headers={'Content-Type': 'application/json'})
            self.assertEqual(response.status_code, 200, kind)
            self.assertEqual(response.json(), {})
        response = self.url_open('/bank_feed/saltedge/callback/other', data='{}',
                                 headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 404)

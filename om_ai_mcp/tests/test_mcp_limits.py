import json
import re
import secrets
from unittest.mock import patch
from urllib.parse import urlencode

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from odoo.addons.om_ai_mcp.controllers.main import OmMcpController
from odoo.addons.om_ai_mcp.controllers.oauth import OAUTH_MAX_BODY
from odoo.addons.om_ai_mcp.models.om_mcp_log import AUTH_LOG_PER_MINUTE
from odoo.addons.om_ai_mcp.models.om_mcp_oauth import pkce_s256

from .common import McpCommon

ACCEPT = 'application/json, text/event-stream'
REDIRECT = 'http://127.0.0.1:33419/callback'


@tagged('post_install', '-at_install')
class TestMcpLimits(McpCommon, HttpCase):
    """Request sizes, broken requests, refused sign-ins and OAuth apps over HTTP."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()
        # refused sign-ins logged before the tests would be counted with theirs
        cls.env['om.mcp.log'].sudo().search([('method', 'in', ('sign-in', 'oauth/token'))]).unlink()

    def post_raw(self, data, key=None, path=None):
        headers = {'Content-Type': 'application/json', 'Accept': ACCEPT}
        if key:
            headers['Authorization'] = 'Bearer %s' % key
        return self.url_open(path or self._mcp_path(), data=data, headers=headers)

    def rpc(self, method, params=None, key=None):
        return self.post_raw(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}),
                             key=key or self.key)

    def logs(self, **values):
        domain = [(name, '=', value) for name, value in values.items()]
        return self.env['om.mcp.log'].sudo().search(domain)

    # ------------------------------------------------------------------
    # Request sizes and broken requests
    # ------------------------------------------------------------------
    def test_request_size_limit(self):
        self._param('om_ai_mcp.max_body_mb', 1)
        payload = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping', 'params': {'x': 'y' * (1100 * 1024)}})
        response = self.post_raw(payload, key=self.key)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()['error']['code'], -32600)
        self._param('om_ai_mcp.max_body_mb', 2)
        self.assertEqual(self.post_raw(payload, key=self.key).status_code, 200)

    def test_deep_json_is_a_parse_error(self):
        response = self.post_raw('[' * 100000 + ']' * 100000, key=self.key)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error']['code'], -32700)

    def test_boolean_request_id_refused(self):
        response = self.post_raw(json.dumps({'jsonrpc': '2.0', 'id': True, 'method': 'ping'}), key=self.key)
        self.assertEqual(response.json()['error']['code'], -32600)

    def test_unexpected_error_is_json(self):
        with patch.object(OmMcpController, '_mcp_authenticate', side_effect=RuntimeError('boom')), \
                mute_logger('odoo.addons.om_ai_mcp.controllers.main'):
            response = self.rpc('ping')
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()['error'], {'code': -32603, 'message': 'Internal error'})

    def test_records_of_every_company_of_the_user(self):
        """Like the web client with every company of the user turned on."""
        other = self.env['res.company'].create({'name': 'Limits Second Company'})
        self.mcp_user.company_ids |= other
        partner = self.env['res.partner'].create({'name': 'Second Company Contact', 'company_id': other.id})
        answer = self.rpc('tools/call', {'name': 'search_records', 'arguments': {
            'model': 'res.partner', 'filters': [{'field': 'id', 'operator': '=', 'value': partner.id}]}}).json()
        data = json.loads(answer['result']['content'][0]['text'])
        self.assertEqual([row['id'] for row in data['records']], [partner.id])

    # ------------------------------------------------------------------
    # Refused sign-ins
    # ------------------------------------------------------------------
    def test_refused_keys_are_logged(self):
        bad_key = 'not-a-key-%s' % secrets.token_hex(8)
        self.assertEqual(self.rpc('ping', key=bad_key).status_code, 401)
        rows = self.logs(method='sign-in')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.status, 'denied')
        self.assertEqual(rows.error, 'Invalid or expired MCP key')
        self.assertNotIn(bad_key, json.dumps(rows.read(['error', 'key_name', 'client_name']), default=str))
        for _index in range(AUTH_LOG_PER_MINUTE + 3):
            self.rpc('ping', key=bad_key)
        self.assertEqual(len(self.logs(method='sign-in')), AUTH_LOG_PER_MINUTE)
        # a valid key of a user who is not an MCP user
        key = self._mcp_key(self.manager, 'mcp')
        self.env['om.mcp.log'].sudo().search([('method', '=', 'sign-in')]).unlink()
        self.manager.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        self.assertEqual(self.rpc('ping', key=key).status_code, 403)
        self.assertEqual(self.logs(method='sign-in').user_id, self.manager)
        # no header at all is the first step of a sign-in, not a failure
        self.env['om.mcp.log'].sudo().search([('method', '=', 'sign-in')]).unlink()
        self.post_raw(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}))
        self.assertFalse(self.logs(method='sign-in'))

    def test_refused_access_tokens_are_logged(self):
        self.assertEqual(self.rpc('ping', key='mcpat_%s' % secrets.token_urlsafe(32)).status_code, 401)
        rows = self.logs(method='sign-in')
        self.assertEqual(rows.auth_type, 'oauth')
        self.assertEqual(rows.status, 'denied')

    def test_token_endpoint_waits_after_failures(self):
        data = {'grant_type': 'authorization_code', 'code': 'mcpac_wrong', 'client_id': 'mcp-unknown'}
        for _index in range(AUTH_LOG_PER_MINUTE):
            response = self.url_open('/mcp/oauth/token', data=data)
            self.assertEqual(response.status_code, 401)
        rows = self.logs(method='oauth/token')
        self.assertEqual(len(rows), AUTH_LOG_PER_MINUTE)
        self.assertNotIn('mcpac_wrong', ' '.join(rows.mapped('error')))
        response = self.url_open('/mcp/oauth/token', data=data)
        self.assertEqual(response.status_code, 429)
        self.assertTrue(response.headers.get('Retry-After'))

    # ------------------------------------------------------------------
    # OAuth requests
    # ------------------------------------------------------------------
    def register(self, **body):
        body.setdefault('redirect_uris', [REDIRECT])
        body.setdefault('token_endpoint_auth_method', 'none')
        body.setdefault('client_name', 'Limits App')
        return self.url_open('/mcp/oauth/register', data=json.dumps(body),
                             headers={'Content-Type': 'application/json'})

    def test_oauth_request_size_limit(self):
        response = self.register(client_name='x' * (OAUTH_MAX_BODY + 10))
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()['error'], 'invalid_request')
        response = self.url_open('/mcp/oauth/token', data={'grant_type': 'x', 'code': 'y' * (OAUTH_MAX_BODY + 10)})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()['error'], 'invalid_request')
        response = self.url_open('/mcp/oauth/register', data='[' * 100000,
                                 headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 400)

    def test_redirect_uri_with_user_or_bad_authority(self):
        for uri in ('https://app.example@evil.example/cb', 'http://[::1/cb', 'https://app.example:99999/cb'):
            response = self.register(redirect_uris=[uri])
            self.assertEqual(response.status_code, 400, uri)
            self.assertEqual(response.json()['error'], 'invalid_redirect_uri')

    def test_app_registered_read_only_stays_read_only(self):
        response = self.register(scope='mcp:read')
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()['scope'], 'mcp:read')
        client = self.env['om.mcp.oauth.client'].sudo().search([('client_id', '=', response.json()['client_id'])])
        self.assertTrue(client.read_only)
        verifier = secrets.token_urlsafe(48)
        params = {
            'client_id': client.client_id, 'redirect_uri': REDIRECT, 'response_type': 'code', 'state': 's',
            'code_challenge': pkce_s256(verifier), 'code_challenge_method': 'S256', 'scope': 'mcp',
            'resource': self.base_url() + self._mcp_path(),
        }
        self.authenticate('mcp_user', 'mcp_user')
        page = self.url_open('/mcp/oauth/authorize?%s' % urlencode(params), allow_redirects=False)
        self.assertEqual(page.status_code, 200, page.text)
        self.assertNotIn('name="allow_write"', page.text)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        response = self.url_open('/mcp/oauth/authorize', data=dict(
            params, csrf_token=csrf, decision='allow', allow_write='1'), allow_redirects=False)
        code = re.search(r'code=([^&]+)', response.headers['Location']).group(1)
        self.opener.cookies.clear()
        token = self.url_open('/mcp/oauth/token', data={
            'grant_type': 'authorization_code', 'code': code, 'redirect_uri': REDIRECT, 'code_verifier': verifier,
            'client_id': client.client_id}).json()
        self.assertEqual(token['scope'], 'mcp:read')
        tools = self.rpc('tools/list', key=token['access_token']).json()['result']['tools']
        self.assertNotIn('delete_records', [tool['name'] for tool in tools])

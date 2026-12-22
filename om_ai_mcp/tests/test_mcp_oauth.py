import json
import re
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo.tests import HttpCase, tagged

from odoo.addons.om_ai_mcp.models.om_mcp_oauth import pkce_s256

from .common import McpCommon

REDIRECT = 'http://127.0.0.1:33418/callback'


@tagged('post_install', '-at_install')
class TestMcpOauth(McpCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def setUp(self):
        super().setUp()
        response = self.url_open('/mcp/oauth/register', data=json.dumps({
            'redirect_uris': [REDIRECT], 'token_endpoint_auth_method': 'none', 'client_name': 'Test App'}),
            headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 201, response.text)
        self.client_id = response.json()['client_id']

    def authorize(self, allow_write=True, scope='mcp', verifier=None):
        """Sign in, allow the app and return (code, verifier)."""
        verifier = verifier or secrets.token_urlsafe(48)
        params = {
            'client_id': self.client_id, 'redirect_uri': REDIRECT, 'response_type': 'code', 'state': 'xyz',
            'code_challenge': pkce_s256(verifier), 'code_challenge_method': 'S256', 'scope': scope,
            'resource': self.base_url() + self._mcp_path(),
        }
        self.authenticate('mcp_user', 'mcp_user')
        page = self.url_open('/mcp/oauth/authorize?%s' % urlencode(params))
        self.assertEqual(page.status_code, 200, page.text)
        self.assertIn('Test App', page.text)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        data = dict(params, csrf_token=csrf, decision='allow')
        if allow_write:
            data['allow_write'] = '1'
        response = self.url_open('/mcp/oauth/authorize', data=data, allow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text)
        location = urlsplit(response.headers['Location'])
        query = parse_qs(location.query)
        self.assertEqual(query['state'], ['xyz'])
        self.opener.cookies.clear()
        return query['code'][0], verifier

    def token(self, **data):
        data.setdefault('client_id', self.client_id)
        return self.url_open('/mcp/oauth/token', data=data)

    def exchange(self, code, verifier):
        return self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT, code_verifier=verifier)

    def tool_names_with(self, access_token):
        response = self.url_open(self._mcp_path(), data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                                 headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                          'Authorization': 'Bearer %s' % access_token})
        if response.status_code != 200:
            return response.status_code
        return {tool['name'] for tool in response.json()['result']['tools']}

    def test_metadata(self):
        metadata = self.url_open('/.well-known/oauth-authorization-server').json()
        self.assertEqual(metadata['code_challenge_methods_supported'], ['S256'])
        self.assertTrue(metadata['registration_endpoint'].endswith('/mcp/oauth/register'))
        resource = self.url_open('/.well-known/oauth-protected-resource' + self._mcp_path()).json()
        self.assertTrue(resource['resource'].endswith(self._mcp_path()))
        self._param('om_ai_mcp.oauth_enabled', False)
        self.assertEqual(self.url_open('/.well-known/oauth-authorization-server').status_code, 404)

    def test_flow_refresh_rotation_and_reuse(self):
        code, verifier = self.authorize()
        tokens = self.exchange(code, verifier).json()
        self.assertEqual(tokens['scope'], 'mcp')
        self.assertIn('delete_records', self.tool_names_with(tokens['access_token']))
        grant = self.env['om.mcp.oauth.grant'].sudo().search([('client_id.client_id', '=', self.client_id)])
        self.assertEqual(grant.user_id, self.mcp_user)
        # rotation
        new = self.token(grant_type='refresh_token', refresh_token=tokens['refresh_token']).json()
        self.assertNotEqual(new['refresh_token'], tokens['refresh_token'])
        self.assertIn('search_records', self.tool_names_with(new['access_token']))
        # the old refresh token comes back: the connection ends
        with self.assertLogs('odoo.addons.om_ai_mcp.controllers.oauth', 'WARNING'):
            response = self.token(grant_type='refresh_token', refresh_token=tokens['refresh_token'])
        self.assertEqual(response.json()['error'], 'invalid_grant')
        self.assertEqual(self.tool_names_with(new['access_token']), 401)
        grant.invalidate_recordset()
        self.assertFalse(grant.active)

    def test_read_only_consent(self):
        code, verifier = self.authorize(allow_write=False)
        tokens = self.exchange(code, verifier).json()
        self.assertEqual(tokens['scope'], 'mcp:read')
        names = self.tool_names_with(tokens['access_token'])
        self.assertIn('search_records', names)
        self.assertFalse({'create_records', 'update_records', 'delete_records'} & names)
        # a read-only connection cannot ask for more when it refreshes
        response = self.token(grant_type='refresh_token', refresh_token=tokens['refresh_token'], scope='mcp')
        self.assertEqual(response.json()['error'], 'invalid_scope')

    def test_pkce_and_code_reuse(self):
        code, verifier = self.authorize()
        response = self.exchange(code, secrets.token_urlsafe(48))
        self.assertEqual(response.json()['error'], 'invalid_grant')
        tokens = self.exchange(code, verifier).json()
        self.assertTrue(tokens['access_token'])
        # the same code a second time: refused, and what it gave ends
        with self.assertLogs('odoo.addons.om_ai_mcp.controllers.oauth', 'WARNING'):
            response = self.exchange(code, verifier)
        self.assertEqual(response.json()['error'], 'invalid_grant')
        self.assertEqual(self.tool_names_with(tokens['access_token']), 401)

    def test_revoke_and_user_group(self):
        code, verifier = self.authorize()
        tokens = self.exchange(code, verifier).json()
        response = self.url_open('/mcp/oauth/revoke', data={'client_id': self.client_id,
                                                            'token': tokens['refresh_token']})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tool_names_with(tokens['access_token']), 401)
        # a user who is no longer an MCP user cannot use the app
        code, verifier = self.authorize()
        tokens = self.exchange(code, verifier).json()
        self.mcp_user.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        self.assertEqual(self.tool_names_with(tokens['access_token']), 403)

    def test_blocked_app(self):
        client = self.env['om.mcp.oauth.client'].sudo().search([('client_id', '=', self.client_id)])
        code, verifier = self.authorize()
        tokens = self.exchange(code, verifier).json()
        client.action_block()
        self.assertEqual(self.tool_names_with(tokens['access_token']), 401)

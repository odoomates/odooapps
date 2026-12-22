import base64
import json
import re
import secrets
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.om_ai_mcp.models.ir_http import IrHttp
from odoo.addons.om_ai_mcp.models.om_mcp_oauth import OWN_MCP_PATH, pkce_s256

from .common import McpCommon

REDIRECT = 'http://127.0.0.1:33418/callback'


@tagged('post_install', '-at_install')
class TestMcpOauthEdges(McpCommon, HttpCase):
    """OAuth requests that must be refused, and the ones at the edge that work."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def register(self, **body):
        body.setdefault('redirect_uris', [REDIRECT])
        body.setdefault('token_endpoint_auth_method', 'none')
        body.setdefault('client_name', 'Edge App')
        return self.url_open('/mcp/oauth/register', data=json.dumps(body),
                             headers={'Content-Type': 'application/json'})

    def new_client(self, **body):
        response = self.register(**body)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def authorize_params(self, client_id, **extra):
        verifier = secrets.token_urlsafe(48)
        params = {
            'client_id': client_id, 'redirect_uri': REDIRECT, 'response_type': 'code', 'state': 's1',
            'code_challenge': pkce_s256(verifier), 'code_challenge_method': 'S256', 'scope': 'mcp',
            'resource': self.base_url() + self._mcp_path(),
        }
        params.update(extra)
        return params, verifier

    def open_consent(self, params):
        self.authenticate('mcp_user', 'mcp_user')
        return self.url_open('/mcp/oauth/authorize?%s' % urlencode(params), allow_redirects=False)

    def decide(self, params, decision='allow'):
        page = self.open_consent(params)
        self.assertEqual(page.status_code, 200, page.text)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        response = self.url_open('/mcp/oauth/authorize', data=dict(
            params, csrf_token=csrf, decision=decision, allow_write='1'), allow_redirects=False)
        self.opener.cookies.clear()
        return parse_qs(urlsplit(response.headers['Location']).query)

    def code(self, client_id=None, **extra):
        client_id = client_id or self.new_client()['client_id']
        params, verifier = self.authorize_params(client_id, **extra)
        return client_id, self.decide(params)['code'][0], verifier

    def token(self, headers=None, **data):
        return self.url_open('/mcp/oauth/token', data=data, headers=headers)

    def tokens(self, **extra):
        client_id, code, verifier = self.code(**extra)
        answer = self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT,
                            code_verifier=verifier, client_id=client_id).json()
        return client_id, answer

    def call_with(self, access_token, path=None):
        return self.url_open(path or self._mcp_path(), data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}),
                             headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                      'Authorization': 'Bearer %s' % access_token})

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------
    def test_register_http_redirect_refused(self):
        response = self.register(redirect_uris=['http://app.example.com/cb'])
        self.assertEqual(response.json()['error'], 'invalid_redirect_uri')

    def test_register_javascript_redirect_refused(self):
        self.assertEqual(self.register(redirect_uris=['javascript:alert(1)']).json()['error'],
                         'invalid_redirect_uri')

    def test_register_fragment_refused(self):
        self.assertEqual(self.register(redirect_uris=['https://app.example.com/cb#x']).json()['error'],
                         'invalid_redirect_uri')

    def test_register_too_many_redirects(self):
        uris = ['https://app%s.example.com/cb' % index for index in range(11)]
        self.assertEqual(self.register(redirect_uris=uris).json()['error'], 'invalid_redirect_uri')

    def test_register_bad_auth_method(self):
        self.assertEqual(self.register(token_endpoint_auth_method='private_key_jwt').json()['error'],
                         'invalid_client_metadata')

    def test_register_bad_grant_type(self):
        self.assertEqual(self.register(grant_types=['client_credentials']).json()['error'],
                         'invalid_client_metadata')

    def test_register_body_must_be_an_object(self):
        response = self.url_open('/mcp/oauth/register', data='[1]', headers={'Content-Type': 'application/json'})
        self.assertEqual(response.json()['error'], 'invalid_client_metadata')

    def test_register_off(self):
        self._param('om_ai_mcp.oauth_registration', False)
        self.assertEqual(self.register().status_code, 403)
        metadata = self.url_open('/.well-known/oauth-authorization-server').json()
        self.assertNotIn('registration_endpoint', metadata)

    def test_register_confidential_gets_a_secret(self):
        client = self.new_client(token_endpoint_auth_method='client_secret_post',
                                 redirect_uris=['https://app.example.com/cb'])
        self.assertTrue(client['client_secret'].startswith('mcpcs_'))
        stored = self.env['om.mcp.oauth.client'].sudo().search([('client_id', '=', client['client_id'])])
        self.assertNotEqual(stored.secret_hash, client['client_secret'])

    def test_registration_waits_for_approval(self):
        self._param('om_ai_mcp.oauth_registration_approval', True)
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'])
        page = self.open_consent(params)
        self.assertEqual(page.status_code, 400)
        self.assertIn('Waiting for approval', page.text)

    # ------------------------------------------------------------------
    # Authorization
    # ------------------------------------------------------------------
    def test_unregistered_redirect_shows_an_error(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], redirect_uri='https://evil.example.com/cb')
        page = self.open_consent(params)
        self.assertEqual(page.status_code, 400)
        self.assertNotIn('Location', page.headers)

    def test_loopback_port_may_change(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], redirect_uri='http://127.0.0.1:50999/callback')
        self.assertEqual(self.open_consent(params).status_code, 200)

    def test_refused_consent(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'])
        query = self.decide(params, decision='deny')
        self.assertEqual(query['error'], ['access_denied'])
        self.assertEqual(query['state'], ['s1'])
        self.assertNotIn('code', query)

    def test_unknown_scope(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], scope='admin')
        response = self.open_consent(params)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['error'], ['invalid_scope'])

    def test_pkce_required(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], code_challenge_method='plain')
        response = self.open_consent(params)
        self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['error'], ['invalid_request'])

    def test_response_type_code_only(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], response_type='token')
        response = self.open_consent(params)
        self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['error'],
                         ['unsupported_response_type'])

    def test_other_resource_refused(self):
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'], resource='https://other.example.com/mcp')
        response = self.open_consent(params)
        self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['error'], ['invalid_target'])

    def test_user_without_mcp_access(self):
        self.mcp_user.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        client = self.new_client()
        params, _verifier = self.authorize_params(client['client_id'])
        self.assertEqual(self.open_consent(params).status_code, 403)

    # ------------------------------------------------------------------
    # Token endpoint
    # ------------------------------------------------------------------
    def test_expired_code(self):
        client_id, code, verifier = self.code()
        self.env['om.mcp.oauth.code'].sudo().search([('client_id.client_id', '=', client_id)]).write({
            'expires': fields.Datetime.now() - timedelta(seconds=1)})
        answer = self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT,
                            code_verifier=verifier, client_id=client_id).json()
        self.assertEqual(answer['error'], 'invalid_grant')
        self.assertIn('expired', answer['error_description'])

    def test_redirect_mismatch_at_token(self):
        client_id, code, verifier = self.code()
        answer = self.token(grant_type='authorization_code', code=code, redirect_uri='http://127.0.0.1:1/other',
                            code_verifier=verifier, client_id=client_id).json()
        self.assertEqual(answer['error'], 'invalid_grant')

    def test_code_of_another_app(self):
        _client_id, code, verifier = self.code()
        other = self.new_client()['client_id']
        answer = self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT,
                            code_verifier=verifier, client_id=other).json()
        self.assertEqual(answer['error'], 'invalid_grant')

    def test_resource_mismatch_at_token(self):
        client_id, code, verifier = self.code()
        answer = self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT,
                            code_verifier=verifier, client_id=client_id,
                            resource='https://other.example.com/mcp').json()
        self.assertEqual(answer['error'], 'invalid_target')

    def test_unsupported_grant_type(self):
        client_id = self.new_client()['client_id']
        self.assertEqual(self.token(grant_type='password', client_id=client_id).json()['error'],
                         'unsupported_grant_type')

    def test_public_app_with_a_secret(self):
        client_id = self.new_client()['client_id']
        response = self.token(grant_type='refresh_token', client_id=client_id, client_secret='x', refresh_token='y')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error'], 'invalid_client')

    def test_confidential_app_basic_auth(self):
        client = self.new_client(token_endpoint_auth_method='client_secret_basic')
        basic = base64.b64encode(('%s:%s' % (client['client_id'], 'wrong')).encode()).decode()
        response = self.token(headers={'Authorization': 'Basic %s' % basic}, grant_type='refresh_token',
                              refresh_token='x')
        self.assertEqual(response.status_code, 401)
        self.assertIn('Basic', response.headers['WWW-Authenticate'])
        _client_id, code, verifier = self.code(client_id=client['client_id'])
        basic = base64.b64encode(('%s:%s' % (client['client_id'], client['client_secret'])).encode()).decode()
        response = self.token(headers={'Authorization': 'Basic %s' % basic}, grant_type='authorization_code',
                              code=code, redirect_uri=REDIRECT, code_verifier=verifier)
        self.assertEqual(response.status_code, 200, response.text)

    def test_confidential_app_post_auth(self):
        client = self.new_client(token_endpoint_auth_method='client_secret_post')
        _client_id, code, verifier = self.code(client_id=client['client_id'])
        response = self.token(grant_type='authorization_code', code=code, redirect_uri=REDIRECT,
                              code_verifier=verifier, client_id=client['client_id'],
                              client_secret=client['client_secret'])
        self.assertEqual(response.status_code, 200, response.text)

    def test_refresh_by_another_app(self):
        _client_id, answer = self.tokens()
        other = self.new_client()['client_id']
        response = self.token(grant_type='refresh_token', refresh_token=answer['refresh_token'], client_id=other)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_refresh_after_revoke(self):
        client_id, answer = self.tokens()
        self.env['om.mcp.oauth.grant'].sudo().search([('client_id.client_id', '=', client_id)])._revoke()
        response = self.token(grant_type='refresh_token', refresh_token=answer['refresh_token'], client_id=client_id)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_refresh_of_archived_connection(self):
        client_id, answer = self.tokens()
        self.env['om.mcp.oauth.grant'].sudo().search([('client_id.client_id', '=', client_id)]).active = False
        response = self.token(grant_type='refresh_token', refresh_token=answer['refresh_token'], client_id=client_id)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_last_used_is_kept(self):
        client_id, answer = self.tokens()
        grant = self.env['om.mcp.oauth.grant'].sudo().search([('client_id.client_id', '=', client_id)])
        self.assertFalse(grant.last_used)
        self.assertEqual(self.call_with(answer['access_token']).status_code, 200)
        grant.invalidate_recordset()
        self.assertTrue(grant.last_used)

    def test_expired_refresh_token(self):
        client_id, answer = self.tokens()
        self.env['om.mcp.oauth.token'].sudo().search([('grant_id.client_id.client_id', '=', client_id),
                                                       ('kind', '=', 'refresh')]).write({
            'expires': fields.Datetime.now() - timedelta(seconds=1)})
        response = self.token(grant_type='refresh_token', refresh_token=answer['refresh_token'], client_id=client_id)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_expired_access_token(self):
        client_id, answer = self.tokens()
        self.assertEqual(self.call_with(answer['access_token']).status_code, 200)
        self.env['om.mcp.oauth.token'].sudo().search([('grant_id.client_id.client_id', '=', client_id),
                                                       ('kind', '=', 'access')]).write({
            'expires': fields.Datetime.now() - timedelta(seconds=1)})
        self.assertEqual(self.call_with(answer['access_token']).status_code, 401)

    def test_token_for_another_resource(self):
        client_id, answer = self.tokens()
        self.env['om.mcp.oauth.grant'].sudo().search([('client_id.client_id', '=', client_id)]).write({
            'resource': 'https://other.example.com/mcp'})
        self.assertEqual(self.call_with(answer['access_token']).status_code, 401)

    def test_oauth_off_refuses_tokens(self):
        _client_id, answer = self.tokens()
        self._param('om_ai_mcp.oauth_enabled', False)
        response = self.call_with(answer['access_token'])
        self.assertEqual(response.status_code, 401)
        self.assertIn('turned off', response.json()['error']['message'])

    def test_token_preflight(self):
        response = self.opener.options(self.base_url() + '/mcp/oauth/token', timeout=12)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], '*')

    # ------------------------------------------------------------------
    # Revocation
    # ------------------------------------------------------------------
    def test_revoke_access_token_only(self):
        client_id, answer = self.tokens()
        self.url_open('/mcp/oauth/revoke', data={'client_id': client_id, 'token': answer['access_token']})
        self.assertEqual(self.call_with(answer['access_token']).status_code, 401)
        response = self.token(grant_type='refresh_token', refresh_token=answer['refresh_token'], client_id=client_id)
        self.assertEqual(response.status_code, 200, response.text)

    def test_revoke_unknown_token(self):
        client_id = self.new_client()['client_id']
        response = self.url_open('/mcp/oauth/revoke', data={'client_id': client_id, 'token': 'nothing'})
        self.assertEqual(response.status_code, 200)

    def test_revoke_by_another_app_does_nothing(self):
        _client_id, answer = self.tokens()
        other = self.new_client()['client_id']
        self.url_open('/mcp/oauth/revoke', data={'client_id': other, 'token': answer['refresh_token']})
        self.assertEqual(self.call_with(answer['access_token']).status_code, 200)

    # ------------------------------------------------------------------
    # Own path
    # ------------------------------------------------------------------
    def test_flow_on_own_path(self):
        _client_id, answer = self.tokens(resource=self.base_url() + OWN_MCP_PATH)
        self.assertEqual(self.call_with(answer['access_token'], path=OWN_MCP_PATH).status_code, 200)
        grant = self.env['om.mcp.oauth.grant'].sudo().search([], order='id desc', limit=1)
        self.assertEqual(grant.resource, self.base_url() + OWN_MCP_PATH)

    def test_resource_mcp_refused_when_another_app_serves_it(self):
        with patch.object(IrHttp, '_om_mcp_paths', lambda self: (OWN_MCP_PATH,)):
            client = self.new_client()
            params, _verifier = self.authorize_params(client['client_id'], resource=self.base_url() + '/mcp')
            response = self.open_consent(params)
            self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['error'], ['invalid_target'])
            metadata = self.url_open('/.well-known/oauth-protected-resource').json()
            self.assertEqual(metadata['resource'], self.base_url() + OWN_MCP_PATH)

import functools
import json
from unittest.mock import patch

from werkzeug.routing import Map, Rule

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.om_ai_mcp.models.ir_http import IrHttp, is_om_mcp_endpoint
from odoo.addons.om_ai_mcp.models.om_mcp_oauth import MCP_PATH, OWN_MCP_PATH

from .common import McpCommon

ACCEPT = 'application/json, text/event-stream'
OLD_VERSION = '2025-03-26'


def fake_endpoint(module):
    """An endpoint of a controller defined in another addon."""
    controller = type('OtherMcp', (), {'__module__': 'odoo.addons.%s.controllers.main' % module,
                                       'mcp': lambda self: None})()
    endpoint = functools.partial(controller.mcp)
    endpoint.routing = {'type': 'http', 'auth': 'public', 'methods': ['POST'], 'routes': [MCP_PATH]}
    return endpoint


@tagged('post_install', '-at_install')
class TestMcpProtocol(McpCommon, HttpCase):
    """Streamable HTTP details, sessions and the paths of the server."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def post(self, payload, key=None, headers=None, path=None, raw=None):
        all_headers = {'Content-Type': 'application/json', 'Accept': ACCEPT,
                       'Authorization': 'Bearer %s' % (key or self.key)}
        all_headers.update(headers or {})
        data = raw if raw is not None else json.dumps(payload)
        return self.url_open(path or self._mcp_path(), data=data, headers=all_headers)

    def rpc(self, method, params=None, **kwargs):
        return self.post({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}, **kwargs)

    def session(self, key=None, version='2025-06-18'):
        response = self.rpc('initialize', {'protocolVersion': version, 'clientInfo': {'name': 'proto'}}, key=key)
        return {'Mcp-Session-Id': response.headers['Mcp-Session-Id'], 'MCP-Protocol-Version': version}

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------
    def test_event_stream_answer(self):
        response = self.rpc('ping', headers={'Accept': 'text/event-stream'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['Content-Type'].startswith('text/event-stream'))
        self.assertTrue(response.text.startswith('event: message\ndata: '))
        self.assertEqual(json.loads(response.text.split('data: ', 1)[1])['result'], {})

    def test_accept_needed(self):
        self.assertEqual(self.rpc('ping', headers={'Accept': 'text/html'}).status_code, 406)

    def test_parse_error(self):
        response = self.post(None, raw='{not json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error']['code'], -32700)

    def test_invalid_jsonrpc(self):
        answer = self.post({'jsonrpc': '1.0', 'id': 1, 'method': 'ping'}).json()
        self.assertEqual(answer['error']['code'], -32600)

    def test_response_message_accepted(self):
        response = self.post({'jsonrpc': '2.0', 'id': 5, 'result': {}})
        self.assertEqual(response.status_code, 202)

    def test_origin_refused(self):
        response = self.rpc('ping', headers={'Origin': 'https://evil.example.com'})
        self.assertEqual(response.status_code, 403)

    def test_origin_allowed_by_setting(self):
        self._param('om_ai_mcp.allowed_origins', 'https://app.example.com')
        response = self.rpc('ping', headers={'Origin': 'https://app.example.com'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://app.example.com')

    def test_preflight(self):
        response = self.opener.options(self.base_url() + self._mcp_path(), timeout=12, headers={
            'Origin': self.base_url(), 'Access-Control-Request-Method': 'POST'})
        self.assertEqual(response.status_code, 204)
        self.assertIn('POST', response.headers['Access-Control-Allow-Methods'])

    # ------------------------------------------------------------------
    # Batches
    # ------------------------------------------------------------------
    def test_batch_in_old_revision(self):
        response = self.post([{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'},
                              {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}],
                             headers={'MCP-Protocol-Version': OLD_VERSION})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()], [1, 2])

    def test_batch_refused_in_new_revision(self):
        response = self.post([{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}],
                             headers={'MCP-Protocol-Version': '2025-06-18'})
        self.assertEqual(response.status_code, 400)

    def test_empty_batch_refused(self):
        self.assertEqual(self.post([], headers={'MCP-Protocol-Version': OLD_VERSION}).status_code, 400)

    def test_initialize_not_in_a_batch(self):
        answer = self.post([{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                             'params': {'protocolVersion': OLD_VERSION}}],
                           headers={'MCP-Protocol-Version': OLD_VERSION}).json()
        self.assertEqual(answer[0]['error']['code'], -32600)

    # ------------------------------------------------------------------
    # Keys and sessions
    # ------------------------------------------------------------------
    def test_expired_key(self):
        key = self._mcp_key(self.mcp_user, 'mcp')
        self.env['res.users.apikeys'].sudo().search([('user_id', '=', self.mcp_user.id)]).write({
            'expiration_date': '2000-01-01 00:00:00'})
        self.assertEqual(self.rpc('ping', key=key).status_code, 401)

    def test_key_of_archived_user(self):
        key = self._mcp_key(self.manager, 'mcp')
        self.manager.active = False
        self.assertEqual(self.rpc('ping', key=key).status_code, 401)

    def test_deleted_key(self):
        key = self._mcp_key(self.manager, 'mcp')
        self.env['res.users.apikeys'].sudo().search([('user_id', '=', self.manager.id)]).unlink()
        self.assertEqual(self.rpc('ping', key=key).status_code, 401)

    def test_delete_without_session(self):
        response = self.opener.delete(self.base_url() + self._mcp_path(), timeout=12,
                                      headers={'Authorization': 'Bearer %s' % self.key})
        self.assertEqual(response.status_code, 400)

    def test_session_end_is_kept(self):
        headers = self.session()
        response = self.opener.delete(self.base_url() + self._mcp_path(), timeout=12,
                                      headers=dict(headers, Authorization='Bearer %s' % self.key))
        self.assertEqual(response.status_code, 204)
        session = self.env['om.mcp.session'].sudo().with_context(active_test=False).search([
            ('user_id', '=', self.mcp_user.id)])
        session.invalidate_recordset()
        self.assertFalse(session.active)
        self.assertEqual(self.rpc('ping', headers=headers).status_code, 404)

    def test_files_of_unreadable_records(self):
        """A file on a contact of a company the user is not in: no tool, resource or link gives it."""
        other = self.env['res.company'].create({'name': 'Locked Company'})
        hidden = self.env['res.partner'].create({'name': 'Locked', 'company_id': other.id})
        attachment = self.env['ir.attachment'].create({
            'name': 'secret.txt', 'raw': b'locked text', 'mimetype': 'text/plain',
            'res_model': 'res.partner', 'res_id': hidden.id})
        for method, params in (
                ('tools/call', {'name': 'read_attachment', 'arguments': {'attachment_id': attachment.id}}),
                ('tools/call', {'name': 'list_attachments', 'arguments': {'model': 'res.partner',
                                                                          'record_id': hidden.id}}),
                ('resources/read', {'uri': 'odoo://attachment/%s' % attachment.id})):
            text = self.rpc(method, params).text
            self.assertNotIn('locked text', text)
            self.assertNotIn('secret.txt', text)
            self.assertIn('error', text.lower())
        Tool = self.env['om.ai.tool']
        expires = int(fields.Datetime.now().timestamp()) + 600
        signature = Tool._mcp_link_signature(attachment.id, self.mcp_user.id, expires)
        response = self.url_open('/mcp/file/%s/%s/%s/%s' % (attachment.id, self.mcp_user.id, expires, signature))
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b'locked text', response.content)

    def test_session_of_another_key(self):
        headers = self.session()
        self.assertEqual(self.rpc('ping', key=self.read_key, headers=headers).status_code, 404)
        self.assertEqual(self.rpc('ping', headers=headers).status_code, 200)

    def test_session_ended_in_odoo(self):
        headers = self.session()
        self.env['om.mcp.session'].sudo().search([('user_id', '=', self.mcp_user.id)]).action_end()
        self.assertEqual(self.rpc('ping', headers=headers).status_code, 404)

    def test_session_keeps_the_version(self):
        headers = self.session(version=OLD_VERSION)
        del headers['MCP-Protocol-Version']
        response = self.post([{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}], headers=headers)
        self.assertEqual(response.status_code, 200)

    def test_log_has_company_and_client(self):
        headers = self.session()
        self.rpc('tools/list', headers=headers)
        log = self.env['om.mcp.log'].sudo().search([('user_id', '=', self.mcp_user.id),
                                                     ('method', '=', 'tools/list')])
        self.assertEqual(log.company_id, self.mcp_user.company_id)
        self.assertEqual(log.client_name, 'proto')

    def test_rate_limit_off(self):
        self._param('om_ai_mcp.rate_limit', 0)
        for _index in range(3):
            self.assertEqual(self.rpc('tools/list').status_code, 200)

    def test_rate_limit_window_setting(self):
        self._param('om_ai_mcp.rate_limit', 1)
        self._param('om_ai_mcp.rate_window', 30)
        self.rpc('tools/list')
        response = self.rpc('tools/list')
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers['Retry-After'], '30')

    # ------------------------------------------------------------------
    # Paths
    # ------------------------------------------------------------------
    def test_own_path_answers(self):
        response = self.rpc('ping', path=OWN_MCP_PATH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result'], {})

    def test_own_path_challenge(self):
        response = self.url_open(OWN_MCP_PATH, data='{}', headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 401)
        self.assertIn('/.well-known/oauth-protected-resource%s"' % OWN_MCP_PATH,
                      response.headers['WWW-Authenticate'])

    def test_own_path_metadata(self):
        metadata = self.url_open('/.well-known/oauth-protected-resource%s' % OWN_MCP_PATH).json()
        self.assertEqual(metadata['resource'], self.base_url() + OWN_MCP_PATH)
        self.assertEqual(metadata['authorization_servers'], [self.base_url()])

    def test_paths_when_alone(self):
        if self._mcp_path() != MCP_PATH:
            self.skipTest('another app of this database serves /mcp')
        self.assertEqual(self.env['ir.http']._om_mcp_paths(), (MCP_PATH, OWN_MCP_PATH))
        endpoint = self.env['ir.http'].routing_map().bind('localhost').match(MCP_PATH, method='POST')[0]
        self.assertTrue(is_om_mcp_endpoint(endpoint))

    def test_paths_when_another_app_serves_mcp(self):
        routing = Map([Rule(MCP_PATH, endpoint=fake_endpoint('other_mcp'), methods=['POST'])])
        with patch.object(type(self.env['ir.http']), 'routing_map', lambda self, key=None: routing):
            self.assertEqual(self.env['ir.http']._om_mcp_paths(), (OWN_MCP_PATH,))

    def test_step_aside_on_shared_urls(self):
        ours = self.env['ir.http'].routing_map().bind('localhost').match(OWN_MCP_PATH, method='POST')[0]
        other = fake_endpoint('other_mcp')
        rules = [(MCP_PATH, other), (MCP_PATH, ours), (OWN_MCP_PATH, ours), ('/mcp/oauth/token', ours)]
        with patch('odoo.http._generate_routing_rules', lambda *args, **kwargs: iter(rules)):
            kept = list(self.env['ir.http']._generate_routing_rules(['base'], converters=None))
        self.assertIn((MCP_PATH, other), kept)
        self.assertNotIn((MCP_PATH, ours), kept)
        self.assertIn((OWN_MCP_PATH, ours), kept)
        self.assertIn(('/mcp/oauth/token', ours), kept)

    def test_no_step_aside_alone(self):
        ours = self.env['ir.http'].routing_map().bind('localhost').match(OWN_MCP_PATH, method='POST')[0]
        self.assertTrue(is_om_mcp_endpoint(ours))
        self.assertFalse(is_om_mcp_endpoint(fake_endpoint('other_mcp')))
        rules = [(MCP_PATH, ours), (OWN_MCP_PATH, ours)]
        with patch('odoo.http._generate_routing_rules', lambda *args, **kwargs: iter(rules)):
            kept = list(self.env['ir.http']._generate_routing_rules(['base'], converters=None))
        self.assertEqual(kept, rules)

    def test_connect_page_on_own_path(self):
        with patch.object(IrHttp, '_om_mcp_paths', lambda self: (OWN_MCP_PATH,)):
            wizard = self.env['om.mcp.connect'].with_user(self.mcp_user).create({})
            self.assertTrue(wizard.endpoint.endswith(OWN_MCP_PATH))
            self.assertTrue(wizard.own_path)
            wizard.action_test_connection()
            self.assertIn(OWN_MCP_PATH, wizard.test_result)
        wizard = self.env['om.mcp.connect'].with_user(self.mcp_user).create({})
        self.assertTrue(wizard.endpoint.endswith(self._mcp_path()))
        self.assertEqual(wizard.own_path, self._mcp_path() == OWN_MCP_PATH)

    def test_connect_page_shows_the_bridge(self):
        wizard = self.env['om.mcp.connect'].with_user(self.mcp_user).create({})
        self.assertIn('/om_ai_mcp/static/bridge/odoo_mcp_bridge.py', wizard.examples)
        self.assertIn('ODOO_MCP_KEY', wizard.examples)
        response = self.url_open('/om_ai_mcp/static/bridge/odoo_mcp_bridge.py')
        self.assertEqual(response.status_code, 200)
        self.assertIn('class Bridge', response.text)

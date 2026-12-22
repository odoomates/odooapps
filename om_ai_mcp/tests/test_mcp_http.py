import json

from odoo.tests import HttpCase, tagged

from .common import McpCommon

ACCEPT = 'application/json, text/event-stream'


@tagged('post_install', '-at_install')
class TestMcpHttp(McpCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def post(self, payload, key=None, headers=None):
        all_headers = {'Content-Type': 'application/json', 'Accept': ACCEPT}
        if key:
            all_headers['Authorization'] = 'Bearer %s' % key
        all_headers.update(headers or {})
        return self.url_open(self._mcp_path(), data=json.dumps(payload), headers=all_headers)

    def rpc(self, method, params=None, key=None, request_id=1, headers=None):
        return self.post({'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': params or {}},
                         key=key or self.key, headers=headers)

    def logs(self):
        return self.env['om.mcp.log'].sudo().search([('user_id', '=', self.mcp_user.id)])

    def test_key_auth(self):
        response = self.post({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'})
        self.assertEqual(response.status_code, 401)
        self.assertIn('resource_metadata=', response.headers['WWW-Authenticate'])
        response = self.rpc('ping', key='not-a-key-at-all-not-a-key')
        self.assertEqual(response.status_code, 401)
        self.assertIn('error="invalid_token"', response.headers['WWW-Authenticate'])
        response = self.rpc('ping')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result'], {})
        # a normal API key (rpc scope) does not open the MCP server
        rpc_key = self._mcp_key(self.mcp_user, 'rpc')
        self.assertEqual(self.rpc('ping', key=rpc_key).status_code, 401)

    def test_mcp_user_group(self):
        key = self._mcp_key(self.manager, 'mcp')
        self.assertEqual(self.rpc('ping', key=key).status_code, 200)
        self.manager.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        response = self.rpc('ping', key=key)
        self.assertEqual(response.status_code, 403)

    def test_server_off(self):
        self._param('om_ai_mcp.enabled', False)
        self.assertEqual(self.rpc('ping').status_code, 403)

    def test_session_and_scope(self):
        response = self.rpc('initialize', {'protocolVersion': '2025-06-18', 'clientInfo': {'name': 'http-test'}})
        self.assertEqual(response.status_code, 200)
        session = response.headers['Mcp-Session-Id']
        self.assertTrue(session)
        headers = {'Mcp-Session-Id': session, 'MCP-Protocol-Version': '2025-06-18'}
        tools = self.rpc('tools/list', headers=headers).json()['result']['tools']
        self.assertIn('delete_records', [tool['name'] for tool in tools])
        # read-only key: no write tool
        tools = self.rpc('tools/list', key=self.read_key).json()['result']['tools']
        self.assertNotIn('delete_records', [tool['name'] for tool in tools])
        answer = self.rpc('tools/call', {'name': 'update_records', 'arguments': {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'Hacked'}}},
            key=self.read_key).json()
        self.assertTrue(answer['result']['isError'])
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.name, 'MCP Test Partner')
        # notifications get no answer
        response = self.post({'jsonrpc': '2.0', 'method': 'notifications/initialized'}, key=self.key,
                             headers=headers)
        self.assertEqual(response.status_code, 202)
        # end of the session
        response = self.opener.delete(self.base_url() + self._mcp_path(), timeout=12,
                                      headers=dict(headers, Authorization='Bearer %s' % self.key))
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.rpc('ping', headers=headers).status_code, 404)
        session_record = self.env['om.mcp.session'].sudo().with_context(active_test=False).search([
            ('user_id', '=', self.mcp_user.id)])
        self.assertEqual(session_record.client_name, 'http-test')
        self.assertFalse(session_record.active)
        # an unknown protocol version or a GET are refused
        self.assertEqual(self.rpc('ping', headers={'MCP-Protocol-Version': '1999-01-01'}).status_code, 400)
        response = self.url_open(self._mcp_path(), headers={'Authorization': 'Bearer %s' % self.key})
        self.assertEqual(response.status_code, 405)

    def test_rate_limit(self):
        self._param('om_ai_mcp.rate_limit', 2)
        self.assertEqual(self.rpc('tools/list').status_code, 200)
        self.assertEqual(self.rpc('tools/list').status_code, 200)
        response = self.rpc('tools/list')
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers['Retry-After'], '60')
        self.assertIn('rate_limited', self.logs().mapped('status'))
        # ping is never limited, other keys have their own count
        self.assertEqual(self.rpc('ping').status_code, 200)
        self.assertEqual(self.rpc('tools/list', key=self.read_key).status_code, 200)

    def test_log_kept_on_error(self):
        action = self.env['ir.actions.server'].create({
            'name': 'Crash', 'model_id': self.env.ref('base.model_res_partner').id, 'state': 'code',
            'code': "records.write({'name': 'Before crash'})\nresult = 1 / 0",
        })
        self.env['om.ai.tool'].create({
            'name': 'Crash', 'code': 'crash_tool', 'method': '_ai_tool_server_action', 'read_only': False,
            'server_action_id': action.id, 'description': 'test',
        })
        with self.assertLogs('odoo.addons.om_ai_mcp.controllers.main', 'ERROR'):
            answer = self.rpc('tools/call', {'name': 'crash_tool', 'arguments': {
                'record_ids': [self.partner.id]}}).json()
        self.assertEqual(answer['error']['message'], 'Internal error')
        self.assertNotIn('ZeroDivision', json.dumps(answer))
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.name, 'MCP Test Partner')
        log = self.logs().filtered(lambda item: item.tool == 'crash_tool')
        self.assertEqual(log.status, 'error')
        self.assertEqual(log.model, 'res.partner')
        self.assertEqual(log.key_name, 'test mcp')

    def test_download_link(self):
        attachment = self.env['ir.attachment'].create({
            'name': 'data.bin', 'raw': b'\x00binary\x01', 'mimetype': 'application/octet-stream',
            'res_model': 'res.partner', 'res_id': self.partner.id})
        answer = self.rpc('tools/call', {'name': 'read_attachment', 'arguments': {
            'attachment_id': attachment.id, 'format': 'link'}}).json()
        url = json.loads(answer['result']['content'][0]['text'])['url']
        path = url[url.index('/mcp/file/'):]
        self.opener.cookies.clear()
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'\x00binary\x01')
        self.assertEqual(self.url_open(path[:-1] + ('a' if path[-1] != 'a' else 'b')).status_code, 404)
        # the link follows the rights of the user who asked for it
        self.mcp_user.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        self.assertEqual(self.url_open(path).status_code, 404)

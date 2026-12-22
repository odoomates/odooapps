import importlib.util
import io
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from odoo.tests import BaseCase, HttpCase, tagged
from odoo.tools.misc import file_path

from .common import McpCommon


def load_bridge():
    spec = importlib.util.spec_from_file_location(
        'odoo_mcp_bridge', file_path('om_ai_mcp/static/bridge/odoo_mcp_bridge.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bridge = load_bridge()


class FakeMcp(BaseHTTPRequestHandler):
    """A small Streamable HTTP server: answers in JSON or in SSE, gives a
    session at initialize and forgets it on demand."""
    server_version = 'FakeMcp'

    def log_message(self, *args):
        pass

    def answer(self, status, body=None, content_type='application/json', headers=()):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode() if body is not None else b''
        self.send_response(status)
        if data:
            self.send_header('Content-Type', content_type)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_DELETE(self):
        self.server.calls.append(('DELETE', self.headers, None))
        self.answer(204)

    def do_POST(self):
        message = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append(('POST', self.headers, message))
        if self.headers.get('Authorization') != 'Bearer good-key':
            return self.answer(401, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Bad key'}})
        session = self.headers.get('Mcp-Session-Id')
        if session and session not in self.server.sessions:
            return self.answer(404, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'gone'}})
        if 'id' not in message:
            return self.answer(202)
        if message['method'] == 'initialize':
            self.server.counter += 1
            token = 'session-%s' % self.server.counter
            self.server.sessions.add(token)
            return self.answer(200, {'jsonrpc': '2.0', 'id': message['id'], 'result': {
                'protocolVersion': '2025-06-18'}}, headers=[('Mcp-Session-Id', token)])
        if message['method'] == 'sse':
            text = 'event: message\ndata: %s\n\n' % json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': 1})
            return self.answer(200, text, content_type='text/event-stream')
        return self.answer(200, {'jsonrpc': '2.0', 'id': message['id'], 'result': {'echo': message['method']}})


@tagged('post_install', '-at_install')
class TestMcpBridgeUnit(BaseCase):
    """The stdio bridge against a fake MCP server."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), FakeMcp)
        cls.httpd.calls = []
        cls.httpd.sessions = set()
        cls.httpd.counter = 0
        thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.httpd.server_close)
        cls.addClassCleanup(cls.httpd.shutdown)
        cls.url = 'http://127.0.0.1:%s/mcp' % cls.httpd.server_address[1]

    def setUp(self):
        super().setUp()
        self.httpd.calls.clear()

    def run_bridge(self, *messages, key='good-key', **kwargs):
        stdin = io.StringIO(''.join((item if isinstance(item, str) else json.dumps(item)) + '\n'
                                    for item in messages))
        stdout = io.StringIO()
        bridge.Bridge(self.url, key, timeout=10, **kwargs).run(stdin, stdout)
        return [json.loads(line) for line in stdout.getvalue().splitlines()]

    @staticmethod
    def request(method, request_id=1):
        return {'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': {}}

    def test_check_url(self):
        self.assertIsNone(bridge.check_url('https://odoo.example.com/mcp'))
        self.assertIsNone(bridge.check_url('http://localhost:8069/mcp'))
        self.assertIn('https', bridge.check_url('http://odoo.example.com/mcp'))
        self.assertIn('http(s)', bridge.check_url('ftp://odoo.example.com/mcp'))
        self.assertIn('http(s)', bridge.check_url(''))

    def test_main_needs_a_key(self):
        self.assertEqual(bridge.main(['https://odoo.example.com/mcp'], {}), 2)
        self.assertEqual(bridge.main(['http://odoo.example.com/mcp'], {'ODOO_MCP_KEY': 'x'}), 2)

    def test_sse_messages(self):
        text = 'event: message\ndata: {"id": 1}\n\n: comment\ndata: {"id":\ndata: 2}\n\n'
        self.assertEqual(bridge.sse_messages(text), [{'id': 1}, {'id': 2}])

    def test_json_answer(self):
        self.assertEqual(self.run_bridge(self.request('tools/list')), [
            {'jsonrpc': '2.0', 'id': 1, 'result': {'echo': 'tools/list'}}])

    def test_sse_answer(self):
        self.assertEqual(self.run_bridge(self.request('sse', 7)), [{'jsonrpc': '2.0', 'id': 7, 'result': 1}])

    def test_notification_gives_no_line(self):
        self.assertEqual(self.run_bridge({'jsonrpc': '2.0', 'method': 'notifications/initialized'}), [])

    def test_session_and_version_headers(self):
        self.run_bridge(self.request('initialize'), self.request('tools/list', 2))
        posts = [headers for method, headers, _message in self.httpd.calls if method == 'POST']
        self.assertIsNone(posts[0]['Mcp-Session-Id'])
        self.assertTrue(posts[1]['Mcp-Session-Id'].startswith('session-'))
        self.assertEqual(posts[1]['MCP-Protocol-Version'], '2025-06-18')
        self.assertEqual(posts[1]['Authorization'], 'Bearer good-key')

    def test_database_header(self):
        self.run_bridge(self.request('ping'), database='prod')
        self.assertEqual(self.httpd.calls[0][1]['X-Odoo-Database'], 'prod')

    def test_session_ended_at_exit(self):
        self.run_bridge(self.request('initialize'))
        self.assertEqual(self.httpd.calls[-1][0], 'DELETE')
        self.assertTrue(self.httpd.calls[-1][1]['Mcp-Session-Id'].startswith('session-'))

    def test_no_delete_without_session(self):
        self.run_bridge(self.request('ping'))
        self.assertNotIn('DELETE', [call[0] for call in self.httpd.calls])

    def test_http_error_answers_the_request(self):
        answers = self.run_bridge(self.request('tools/list', 3), key='bad-key')
        self.assertEqual(answers[0]['id'], 3)
        self.assertEqual(answers[0]['error']['code'], bridge.BRIDGE_ERROR)
        self.assertIn('HTTP 401: Bad key', answers[0]['error']['message'])

    def test_error_page_that_is_not_json(self):
        client = bridge.Bridge(self.url, 'good-key')
        self.assertEqual(client.answers(502, {'Content-Type': 'text/html'}, '<h1>Bad gateway</h1>'), [])
        with self.assertRaises(ValueError):
            client.answers(200, {'Content-Type': 'application/json'}, '<h1>not json</h1>')
        self.assertEqual(client.http_error(self.request('ping', 8), 502, []),
                         [{'jsonrpc': '2.0', 'id': 8, 'error': {'code': bridge.BRIDGE_ERROR, 'message': 'HTTP 502'}}])

    def test_parse_error(self):
        answers = self.run_bridge('{broken', self.request('ping', 4))
        self.assertEqual(answers[0]['error']['code'], bridge.PARSE_ERROR)
        self.assertEqual(answers[1]['id'], 4)

    def test_server_down(self):
        stdout = io.StringIO()
        dead = bridge.Bridge('http://127.0.0.1:9/mcp', 'good-key', timeout=2)
        dead.run(io.StringIO(json.dumps(self.request('ping', 5)) + '\n'), stdout)
        answer = json.loads(stdout.getvalue())
        self.assertEqual(answer['id'], 5)
        self.assertIn('Odoo did not answer', answer['error']['message'])

    def test_new_session_when_the_server_forgot_it(self):
        client = bridge.Bridge(self.url, 'good-key', timeout=10)
        client.forward(self.request('initialize'))
        first = client.session
        self.httpd.sessions.discard(first)
        answers = client.forward(self.request('tools/list', 9))
        self.assertEqual(answers, [{'jsonrpc': '2.0', 'id': 9, 'result': {'echo': 'tools/list'}}])
        self.assertNotEqual(client.session, first)
        client.close()
        self.assertIsNone(client.session)


@tagged('post_install', '-at_install')
class TestMcpBridgeOdoo(McpCommon, HttpCase):
    """The bridge against the MCP server of this database."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def bridge(self, key):
        # the test server only answers requests that carry the cookie of the test
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.opener.cookies))
        return bridge.Bridge(self.base_url() + self._mcp_path(), key, timeout=60, opener=opener)

    def run_bridge(self, key, stdin, stdout):
        with self.allow_requests():
            self.bridge(key).run(stdin, stdout)

    def test_bridge_with_odoo(self):
        messages = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
             'params': {'protocolVersion': '2025-06-18', 'clientInfo': {'name': 'bridge-test'}}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'current_user', 'arguments': {}}},
        ]
        stdin = io.StringIO(''.join(json.dumps(message) + '\n' for message in messages))
        stdout = io.StringIO()
        self.run_bridge(self.key, stdin, stdout)
        answers = {answer['id']: answer for answer in map(json.loads, stdout.getvalue().splitlines())}
        self.assertEqual(sorted(answers), [1, 2, 3])
        self.assertEqual(answers[1]['result']['serverInfo']['name'], 'odoo-mcp')
        self.assertIn('search_records', [tool['name'] for tool in answers[2]['result']['tools']])
        self.assertIn('mcp_user', answers[3]['result']['content'][0]['text'])
        session = self.env['om.mcp.session'].sudo().with_context(active_test=False).search([
            ('client_name', '=', 'bridge-test')])
        self.assertTrue(session)
        self.assertFalse(session.active)

    def test_bridge_with_a_wrong_key(self):
        stdin = io.StringIO(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}) + '\n')
        stdout = io.StringIO()
        self.run_bridge('wrong-key-wrong-key', stdin, stdout)
        answer = json.loads(stdout.getvalue())
        self.assertEqual(answer['id'], 1)
        self.assertIn('401', answer['error']['message'])

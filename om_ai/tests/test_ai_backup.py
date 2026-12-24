import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_ai.models.om_ai import OmAi


class FakeProvider(BaseHTTPRequestHandler):
    """Answers like a chat API, by the name of the model asked:
    ``fail-<status>`` an error, ``cut`` a stream that breaks, else a text."""
    calls = []
    protocol_version = 'HTTP/1.1'

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        model = payload['model']
        type(self).calls.append(model)
        if model.startswith('fail-'):
            return self._answer(int(model[5:]), {'error': {'message': 'broken'}})
        if model == 'cut':
            piece = b'data: %s\n\n' % json.dumps({'choices': [{'delta': {'content': 'Half'}}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            self.wfile.write(b'%x\r\n%s\r\n' % (len(piece), piece))
            self.close_connection = True
            return None
        message = {'role': 'assistant', 'content': 'Answer of %s' % model}
        if payload.get('tools') and payload['messages'][-1]['role'] == 'user':
            message = {'role': 'assistant', 'content': '', 'tool_calls': [{
                'id': 'call_1', 'type': 'function',
                'function': {'name': 'current_user', 'arguments': '{}'}}]}
        return self._answer(200, {'choices': [{'message': message, 'finish_reason': 'stop'}],
                                  'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})

    def _answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@tagged('post_install', '-at_install')
class TestAiBackup(TransactionCase):
    """The backup model and the pause of the AI."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        server = ThreadingHTTPServer(('127.0.0.1', 0), FakeProvider)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = 'http://127.0.0.1:%s/v1' % server.server_port
        cls.user = new_test_user(cls.env, login='ai_backup_user', groups='base.group_user,om_ai.group_ai_user')
        cls.company = cls.env.company
        cls.outside = cls._provider('openai')
        cls.local = cls._provider('ollama')
        cls.backup = cls._model(cls.outside, 'backup')
        cls.company.write({'om_ai_backup_model_id': cls.backup.id, 'om_ai_backup_outside': True,
                           'om_ai_paused': False})
        cls.engine = cls.env['om.ai'].with_user(cls.user)

    @classmethod
    def _provider(cls, preset):
        return cls.env['om.ai.provider'].create({
            'name': 'Test %s' % preset, 'preset': preset, 'api_type': 'openai_compatible', 'base_url': cls.url,
            'max_retries': 0})

    @classmethod
    def _model(cls, provider, model_id, **values):
        return cls.env['om.ai.model'].create({
            'name': model_id, 'model_id': model_id, 'provider_id': provider.id, **values})

    def setUp(self):
        super().setUp()
        FakeProvider.calls = []
        logs = self.logs = []

        def keep(engine, vals, separate=False):
            logs.append((vals['model_name'], vals.get('status', 'success'), vals.get('is_backup', False)))
        self.patch(OmAi, '_ai_log', keep)

    def ask(self, model, **options):
        FakeProvider.calls = []
        return self.engine._ai_chat('Hello', model=model, **options)

    def test_errors_that_switch(self):
        for status in (401, 403, 404, 429, 500, 503):
            result = self.ask(self._model(self.outside, 'fail-%s' % status))
            self.assertEqual((result['text'], result['model'], result['backup']),
                             ('Answer of backup', 'backup', True), status)
        self.assertEqual(self.logs[-2:], [('fail-503', 'error', False), ('backup', 'success', True)])
        nowhere = self._provider('openai')
        nowhere.base_url = 'http://127.0.0.1:9/v1'
        self.assertEqual(self.ask(self._model(nowhere, 'gone'))['model'], 'backup')

    def test_errors_that_do_not_switch(self):
        for status in (400, 422):
            with self.assertRaises(UserError) as caught:
                self.ask(self._model(self.outside, 'fail-%s' % status))
            # the web client shows the class it knows
            self.assertIs(type(caught.exception), UserError)
            self.assertEqual(FakeProvider.calls, ['fail-%s' % status])

    def test_both_fail(self):
        self.backup.model_id = 'fail-500'
        with self.assertRaises(UserError) as caught:
            self.ask(self._model(self.outside, 'fail-503', name='First Choice'))
        self.assertIs(type(caught.exception), UserError)
        self.assertIn('First Choice', caught.exception.args[0])
        self.assertIn('backup', caught.exception.args[0])

    def test_backup_must_be_able(self):
        failing = self._model(self.outside, 'fail-503', cap_vision=True)
        self.backup.cap_json = False
        cases = (
            {'json_schema': {'type': 'object', 'properties': {}}},
            {'images': [{'mimetype': 'image/png', 'data': 'iVBORw0KGgo='}]},
        )
        for options in cases:
            with self.assertRaises(UserError):
                self.ask(failing, **options)
            self.assertEqual(FakeProvider.calls, ['fail-503'])
        self.company.om_ai_backup_model_id = failing
        with self.assertRaises(UserError):
            self.ask(failing)
        self.assertEqual(FakeProvider.calls, ['fail-503'], 'the same model is not asked twice')

    def test_local_stays_inside(self):
        failing = self._model(self.local, 'fail-503')
        self.company.om_ai_backup_outside = False
        with self.assertRaises(UserError):
            self.ask(failing)
        self.assertEqual(FakeProvider.calls, ['fail-503'])
        # a server type called local at a public address is outside too
        public = self._provider('ollama')
        public.base_url = 'https://ai.example.com/v1'
        self.company.om_ai_backup_model_id = self._model(public, 'public')
        with self.assertRaises(UserError):
            self.ask(failing)
        self.assertEqual(FakeProvider.calls, ['fail-503'])
        self.company.om_ai_backup_model_id = self._model(self.local, 'local-backup')
        self.assertEqual(self.ask(failing)['model'], 'local-backup')

    def test_no_second_answer_after_text(self):
        pieces = []
        with self.assertRaises(UserError):
            self.ask(self._model(self.outside, 'cut'), stream=True, on_delta=pieces.append)
        self.assertEqual((pieces, FakeProvider.calls), (['Half'], ['cut']))

    def test_agent_stays_on_the_backup(self):
        FakeProvider.calls = []
        result = self.engine._ai_run_agent(
            [{'role': 'user', 'content': 'Who am I?'}], model=self._model(self.outside, 'fail-503'))
        self.assertEqual(result['text'], 'Answer of backup')
        self.assertEqual(FakeProvider.calls, ['fail-503', 'backup', 'backup'])

    def test_pause(self):
        model = self._model(self.outside, 'fine')
        self.company.write({'om_ai_paused': True, 'om_ai_pause_message': 'Back on Monday'})
        calls = (
            lambda: self.ask(model),
            lambda: self.engine._ai_embed(['text']),
            lambda: self.engine._ai_run_agent('Hello', model=model),
            lambda: self.engine._ai_confirm_action({'tool': 'create_records', 'arguments': {}}),
        )
        for call in calls:
            with self.assertRaisesRegex(UserError, 'Back on Monday'):
                call()
        self.assertFalse(FakeProvider.calls)
        # the questions in the queue wait and are answered after the pause
        Job = self.env['om.ai.chat.job']
        channel = self.env['discuss.channel'].create({'name': 'AI', 'channel_type': 'chat'})
        message = channel.message_post(body='Hello')
        job = Job.create({'channel_id': channel.id, 'message_id': message.id, 'user_id': self.user.id,
                          'company_id': self.company.id})
        self.assertNotIn(job, Job.search(Job._pending_domain()))
        with patch.object(type(self.company), '_om_ai_on_resume', autospec=True) as resumed:
            self.company.om_ai_paused = False
        resumed.assert_called_once()
        self.assertIn(job, Job.search(Job._pending_domain()))
        self.assertEqual(self.ask(model)['model'], 'fine')

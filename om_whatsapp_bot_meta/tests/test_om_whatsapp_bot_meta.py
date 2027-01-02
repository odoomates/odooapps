import hashlib
import hmac
import json
from unittest.mock import patch

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.om_whatsapp.tests.fake_meta import APP_ID, APP_SECRET, PHONE_ID, TOKEN, WABA_ID, fake_meta

NUMBER = '32470123456'


def connect(env):
    """ An account of Meta, and a bot on it. """
    env['om.social.account'].with_context(active_test=False).search(
        [('meta_phone_number_id', '=', PHONE_ID)]).meta_phone_number_id = False
    account = env['om.social.account'].create({
        'name': 'Meta', 'provider': 'meta', 'user_ids': [Command.set(env.ref('base.user_admin').ids)],
        'meta_app_id': APP_ID, 'meta_app_secret': APP_SECRET, 'meta_access_token': TOKEN, 'meta_waba_id': WABA_ID,
        'meta_phone_number_id': PHONE_ID, 'meta_state': 'connected'})
    bot = env['om.whatsapp.bot'].create({'name': 'Bot', 'account_ids': [Command.set(account.ids)]})
    Step = env['om.whatsapp.bot.step']
    end = Step.create({'name': 'End', 'bot_id': bot.id, 'kind': 'end', 'text': 'Bye'})
    menu = Step.create({'name': 'Menu', 'bot_id': bot.id, 'kind': 'menu', 'text': 'Hello!', 'option_ids': [
        Command.create({'name': 'Hours', 'description': 'When we are open', 'next_step_id': end.id}),
        Command.create({'name': 'Address', 'next_step_id': end.id})]})
    bot.start_step_id = menu
    bot.action_enable()
    return account, bot, menu


@tagged('post_install', '-at_install')
class TestBotMeta(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.startClassPatcher(patch.object(
            type(cls.env['om.whatsapp.bot.job']), '_commit', lambda job, processed=0: None))
        cls.startClassPatcher(patch.object(
            type(cls.env['ir.cron']), '_commit_progress', lambda cron, processed=0, **kwargs: float('inf')))
        cls.account, cls.bot, cls.menu = connect(cls.env)
        cls.count = 0

    def _receive(self, **message):
        """ :return: what went to Meta as the answer """
        type(self).count += 1
        message = {'from': NUMBER, 'id': f'wamid.in-{self.count}', **message}
        if 'type' not in message:
            message.update(type='text', text={'body': message.pop('body')})
        with fake_meta() as meta:
            self.account._meta_process_webhook('messages', {
                'contacts': [{'wa_id': NUMBER, 'profile': {'name': 'Alice'}}], 'messages': [message]})
            self.env['om.whatsapp.bot.job']._cron_run()
        return meta.sent

    def _tap(self, key, kind='button_reply', **values):
        return self._receive(type='interactive', interactive={
            'type': kind, kind: {'id': key, 'title': 'Hours'}}, **values)

    def test_buttons(self):
        hours, address = self.menu.option_ids
        sent = self._receive(body='Hi')
        self.assertEqual(sent, [{
            'to': NUMBER, 'recipient_type': 'individual', 'type': 'interactive', 'interactive': {
                'type': 'button', 'body': {'text': 'Hello!'}, 'action': {'buttons': [
                    {'type': 'reply', 'reply': {'id': f'omb:o:{hours.id}', 'title': 'Hours'}},
                    {'type': 'reply', 'reply': {'id': f'omb:o:{address.id}', 'title': 'Address'}}]}}}])
        sent = self._tap(f'omb:o:{hours.id}')
        self.assertEqual([message['text']['body'] for message in sent], ['Bye'])
        # a button further up in the chat works still, once the conversation is over
        self.assertEqual(len(self._tap(f'omb:o:{address.id}')), 1)
        # typed rather than tapped
        self._receive(body='menu')
        self.assertEqual(len(self._receive(body='2')), 1)

    def test_list(self):
        self.menu.write({'menu_kind': 'list', 'list_button': 'See'})
        [sent] = self._receive(body='Hi')
        action = sent['interactive']['action']
        self.assertEqual((sent['interactive']['type'], action['button']), ('list', 'See'))
        self.assertEqual(action['sections'][0]['rows'][0], {
            'id': f'omb:o:{self.menu.option_ids[0].id}', 'title': 'Hours', 'description': 'When we are open'})
        self.assertNotIn('description', action['sections'][0]['rows'][1])
        self.assertEqual(len(self._tap(f'omb:o:{self.menu.option_ids[0].id}', 'list_reply')), 1)

    def test_limits(self):
        """ What is longer once made, Meta still takes. """
        self.menu.text = 'Hello [[long]]'
        conversation = self.env['om.whatsapp.bot.conversation']
        said = self.env['om.whatsapp.bot.message'].new({'text': 'x' * 2000, 'offered': [
            {'key': f'omb:d:order:{i}', 'title': 'S' * 30, 'description': 'd' * 100} for i in range(12)]})
        values = self.account._om_bot_interactive(said)
        [section] = values['action']['sections']
        self.assertEqual((len(values['body']['text']), len(section['rows'])), (1024, 10))
        self.assertEqual({(len(row['title']), len(row['description'])) for row in section['rows']}, {(24, 72)})
        self.assertFalse(conversation)

    def test_not_for_the_bot(self):
        """ Groups, what WhatsApp tells itself, the buttons of others, and
        the messages Meta kept for hours. """
        self.assertEqual(self._receive(body='menu', group_id='group'), [])
        self.assertEqual(self._receive(type='system', system={'body': 'changed number'}), [])
        self.assertEqual(self._receive(type='button', button={'text': 'Confirm', 'payload': 'confirm'}), [])
        self.assertEqual(self._tap('other:1'), [])
        self.assertEqual(self._receive(body='menu', timestamp='1700000000'), [])
        self.assertEqual(len(self._receive(type='button', button={'text': 'Menu', 'payload': 'x'})), 1)
        self.assertEqual(len(self._receive(type='image', image={'id': 'media-x'})), 1, "a picture is not understood")

    def test_forged_tap(self):
        """ What comes back from WhatsApp is never trusted. """
        self._receive(body='Hi')
        other = self.bot.copy()
        for key in (f'omb:o:{other.start_step_id.option_ids[0].id}',
                    'omb:o:999999999', 'omb:o:x', 'omb:d:order:1', 'omb:'):
            self._receive(body='menu')
            [sent] = self._tap(key)
            self.assertIn('Sorry', sent['interactive']['body']['text'], key)


@tagged('post_install', '-at_install')
class TestBotWebhook(HttpCase):

    def test_webhook(self):
        """ The webhook keeps the message, and answers Meta before the bot
        does anything; a message posted twice is kept once. """
        account, _bot, _menu = connect(self.env)
        body = json.dumps({'entry': [{'id': WABA_ID, 'changes': [{'field': 'messages', 'value': {
            'metadata': {'phone_number_id': PHONE_ID}, 'contacts': [{'wa_id': NUMBER, 'profile': {'name': 'Alice'}}],
            'messages': [{'from': NUMBER, 'id': 'wamid.web', 'type': 'text', 'text': {'body': 'Hi'}}]}}]}]}).encode()
        signature = 'sha256=' + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
        with fake_meta() as meta:
            for _count in range(2):
                response = self.url_open('/om_whatsapp/webhook', data=body, headers={
                    'Content-Type': 'application/json', 'X-Hub-Signature-256': signature})
                self.assertEqual(response.status_code, 200)
        self.assertFalse(meta.calls)
        job = self.env['om.whatsapp.bot.job'].search([('account_id', '=', account.id)])
        self.assertEqual((job.state, job.text, job.key), ('pending', 'Hi', f'{account.id}:wamid.web'))

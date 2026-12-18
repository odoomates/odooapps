from pathlib import Path
from unittest.mock import patch

import requests

from odoo.exceptions import AccessError, UserError
from odoo.modules.module import load_script
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger, sql

from odoo.addons.om_social_base.tools import SecretKeyError, SecretStore
from odoo.addons.om_whatsapp.tools import MetaApi, MetaApiError

from .fake_meta import APP_ID, APP_SECRET, PERMANENT_TOKEN, TOKEN, fake_meta
from .test_om_whatsapp_meta import MetaCase
from .test_om_whatsapp_meta_retry import REQUEST, answer


@tagged('post_install', '-at_install')
class TestOmWhatsappMetaSecrets(MetaCase):

    def _other_key(self):
        return patch.object(SecretStore, '_read_key', return_value=b'the key of another server')

    def _columns(self):
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT meta_access_token_encrypted, meta_app_secret_encrypted FROM om_social_account WHERE id = %s",
            [self.account.id])
        return self.env.cr.fetchone()

    def test_encrypted_and_never_read(self):
        with fake_meta():
            setup = self._connect()
        for stored, value in zip(self._columns(), (TOKEN, APP_SECRET), strict=True):
            self.assertTrue(SecretStore.is_encrypted(stored))
            self.assertNotIn(value, stored)
        self.env.invalidate_all()
        manager = self.account.with_user(self.manager)
        self.assertEqual(manager.read(['meta_access_token', 'meta_app_secret']),
                         [{'id': self.account.id, 'meta_access_token': False, 'meta_app_secret': False}])
        self.assertEqual(setup.read(['access_token', 'app_secret'])[0]['access_token'], False)
        admin = new_test_user(self.env, 'om_whatsapp_meta_admin',
                              groups='base.group_system,base.group_allow_export,'
                                     'om_whatsapp_base.group_om_whatsapp_manager')
        exported = self.account.with_user(admin).export_data(['meta_access_token', 'meta_app_secret'])
        self.assertEqual(exported['datas'], [['', '']])
        for record, name in ((self.account, 'meta_access_token_encrypted'), (setup, 'access_token_encrypted')):
            with self.assertRaises(AccessError):
                record.with_user(admin).read([name])
        self.account.meta_access_token = False
        self.assertEqual(self._columns()[0], None)

    def test_bound_to_its_account(self):
        self.account.meta_access_token = TOKEN
        other = self.env['om.social.account'].create({'name': 'Other', 'provider': 'meta'})
        other.sudo().meta_access_token_encrypted = self.account.sudo().meta_access_token_encrypted
        with self.assertRaises(SecretKeyError):
            other._om_social_secret('meta_access_token')

    @mute_logger('odoo.addons.om_whatsapp.models.om_social_account')
    def test_the_key_is_lost(self):
        """ Every way in and out says it, on the account too, and connecting
        again repairs it. """
        with fake_meta() as meta:
            self._connect()
            self.account._om_whatsapp_receive('+32470123456', 'Hello', 'wamid.in')
            meta.sent.clear()
            with self._other_key():
                self.env.invalidate_all()
                self.assertIn('cannot be read', self.account.with_user(self.manager).meta_secret_problem)
                message = self.alice._message_om_whatsapp(self.account, 'Ready', '+32470123456', partner=self.alice)
                self.env['om.social.account']._cron_meta_send_queue()
                self.assertIn('Connect the account again', message._om_social_notifications().failure_reason)
                self.assertEqual(self.account.meta_state, 'error')
                self.assertIn('cannot be read', self.account._meta_check()[0])
                self.account.meta_state = 'connected'
                self.env['om.social.account']._cron_meta_sync_templates()
                self.assertEqual(self.account.meta_state, 'error')
                # a file received: the message is kept, without it
                self.account._meta_receive_message({'from': '32470123456', 'id': 'wamid.img', 'type': 'image',
                                                    'image': {'id': 'media-in-1', 'caption': 'the plan'}})
                self.assertTrue(self.env['mail.message'].search([('om_social_message_id', '=', 'wamid.img')]))
                with self.assertRaisesRegex(UserError, 'cannot be read'):
                    self.account._meta_send_template('+32470123456', 'hello_world')

                setup = self.env['om.whatsapp.meta.setup'].with_user(self.manager).with_context(
                    default_account_id=self.account.id).create({'test_number': '+32470999999'})
                self.assertEqual((setup.app_id, setup.app_secret_saved), (APP_ID, False))
                with self.assertRaisesRegex(UserError, 'Paste the App Secret'):
                    setup.action_check_secret()
                setup.app_secret = APP_SECRET
                setup.action_check_secret()
                setup.access_token = TOKEN
                setup.action_check_token()
                setup.action_connect()
                self.env.invalidate_all()
                self.assertEqual((self.account.meta_state, self.account.meta_secret_problem), ('connected', False))
                message.action_om_social_retry()
        self.assertEqual(message.om_social_status, 'sent')

    def test_the_assistant_keeps_its_secrets_between_pages(self):
        """ Each page is another request: nothing typed is in its answers. """
        with fake_meta():
            setup = self._setup()
            self.env.invalidate_all()
            self.assertFalse(setup.app_secret or setup.access_token)
            setup.action_check_token()
            self.env.invalidate_all()
            setup.action_connect()
            self.assertEqual(self.account.meta_state, 'connected')
            # the permanent token, without the App Secret typed again
            setup = self.env['om.whatsapp.meta.setup'].with_user(self.manager).with_context(
                **self.account.action_meta_permanent_token()['context']).create({})
            self.assertTrue(setup.app_secret_saved)
            setup.access_token = PERMANENT_TOKEN
            self.env.invalidate_all()
            setup.action_save_permanent()
        self.assertEqual(self.account._om_social_secret('meta_access_token'), PERMANENT_TOKEN)

    def test_not_in_the_logs(self):
        """ Meta repeats the token it refuses. """
        api = MetaApi(self.env, access_token=TOKEN, app_id=APP_ID, app_secret=APP_SECRET)
        with patch(REQUEST, return_value=answer(401, 190, f'Malformed access token {TOKEN}')), \
             self.assertLogs('odoo.addons.om_whatsapp.tools.meta_api', 'INFO') as logs, \
             self.assertRaises(MetaApiError) as caught:
            api.debug_token()
        self.assertNotIn(TOKEN, str(caught.exception) + ''.join(logs.output))
        url = f'https://graph.facebook.com/debug_token?input_token={TOKEN}'
        with patch(REQUEST, side_effect=requests.ConnectionError(url)), self.assertRaises(MetaApiError) as caught:
            api.debug_token()
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_pin_and_verify_token(self):
        """ Encrypted, shown to the managers; with another key, connecting
        again makes new ones, and a PIN Meta refuses is not kept. """
        with fake_meta() as meta:
            self._connect()
            pin, token = self.account.meta_pin, self.account.meta_verify_token
            self.assertTrue(len(pin) == 6 and token)
            self.env.flush_all()
            self.env.cr.execute("SELECT meta_pin_encrypted, meta_verify_token_encrypted FROM om_social_account "
                                "WHERE id = %s", [self.account.id])
            self.assertTrue(all(SecretStore.is_encrypted(stored) for stored in self.env.cr.fetchone()))
            with self._other_key():
                self.env.invalidate_all()
                self.assertFalse(self.account.meta_pin or self.account.meta_verify_token)
                with patch.object(MetaApi, 'register_phone_number', side_effect=MetaApiError('PIN mismatch', 133005)):
                    self._connect()
                self.env.invalidate_all()
                self.assertFalse(self.account.meta_pin)
                self.assertTrue(self.account.meta_verify_token)
                self.assertEqual(meta.webhook['verify_token'], self.account.meta_verify_token)

    def test_neutralized(self):
        with fake_meta():
            self._connect()
        self.env.flush_all()
        self.env.cr.execute((Path(__file__).parents[1] / 'data/neutralize.sql').read_text())
        self.env.invalidate_all()
        for name in ('meta_access_token', 'meta_app_secret', 'meta_pin', 'meta_verify_token'):
            self.assertFalse(self.account._om_social_secret(name))
        self.assertEqual(self.account.meta_state, 'draft')

    def test_migration(self):
        """ The clear secrets of the version before, encrypted once. """
        cr = self.env.cr
        other = self.env['om.social.account'].create({'name': 'Without', 'provider': 'meta'})
        self.env.flush_all()
        migration = load_script(str(Path(__file__).parents[1] / 'migrations/2.1.0/pre-migrate.py'), 'om_whatsapp_2_1_0')
        for name in ('meta_access_token', 'meta_app_secret', 'meta_pin', 'meta_verify_token'):
            sql.create_column(cr, 'om_social_account', name, 'varchar')
        cr.execute("UPDATE om_social_account SET meta_access_token = %s, meta_app_secret = %s, meta_pin = '123456', "
                   "meta_verify_token = 'verify', meta_verify_token_encrypted = NULL WHERE id = %s",
                   [TOKEN, APP_SECRET, self.account.id])
        migration.migrate(cr, '20.0.2.0.1')
        migration.migrate(cr, '20.0.2.0.1')
        self.env.invalidate_all()
        self.assertEqual(self.account._om_social_secret('meta_access_token'), TOKEN)
        self.assertEqual(self.account._om_social_secret('meta_app_secret'), APP_SECRET)
        self.assertEqual((self.account.meta_pin, self.account.meta_verify_token), ('123456', 'verify'))
        self.assertFalse(other._om_social_secret('meta_access_token'))
        self.assertFalse(sql.column_exists(cr, 'om_social_account', 'meta_access_token'))

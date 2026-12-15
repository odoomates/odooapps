import datetime
import hashlib
import hmac
import io
import json
import os
import shutil
import tempfile
from unittest.mock import patch

from odoo.exceptions import AccessDenied, UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import config, mute_logger

from ..lib.backup_crypto import DecryptionError, EncryptingWriter, decrypt_stream
from ..lib.retention import select_kept
from ..models.backup_common import REQUIRE_MASTER_PARAM

MASTER = 'test-master-password'


def _verify(self, password):
    return password == MASTER


@tagged('post_install', '-at_install')
class TestDatabaseBackup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        patcher = patch.object(type(config), 'verify_admin_password', _verify)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        cls.folder = tempfile.mkdtemp(prefix='om_backup_test_')
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        cls.backup_config = cls.env['om.backup.config'].create({
            'name': 'Test backups', 'master_password': MASTER, 'tz': 'UTC',
            'destination_ids': [Command.create({'name': 'Folder', 'kind': 'local', 'local_path': cls.folder})],
        })
        cls.destination = cls.backup_config.destination_ids

    def test_retention_example(self):
        """The plan's example: 8 Dec 2026, 7 days, weekly on, 12 months -> 25 backups."""
        today = datetime.date(2026, 12, 8)
        backups = [(day, datetime.datetime.combine(day, datetime.time(2)))
                   for day in (today - datetime.timedelta(days=i) for i in range(800))]
        kept = select_kept(backups, today, 7, True, 12)
        expected = [datetime.date(2026, 12, d) for d in range(2, 9)]
        expected += [datetime.date(2026, 11, d) for d in (1, 8, 15, 22, 29)] + [datetime.date(2026, 12, 1)]
        expected += [datetime.date(2026, 10, 31), datetime.date(2026, 9, 30), datetime.date(2026, 8, 31),
                     datetime.date(2026, 7, 31), datetime.date(2026, 6, 30), datetime.date(2026, 5, 31),
                     datetime.date(2026, 4, 30), datetime.date(2026, 3, 31), datetime.date(2026, 2, 28),
                     datetime.date(2026, 1, 31), datetime.date(2025, 12, 31), datetime.date(2025, 11, 30)]
        self.assertEqual(sorted(kept), sorted(expected))

    def _backup_line(self, start, state='done', pinned=False):
        name = 'ombk_test_%s_%s.zip' % (start.strftime('%Y%m%dT%H%M%SZ'), '%08x' % (hash(start) & 0xffffffff))
        path = os.path.join(self.folder, name)
        if state == 'done':
            with open(path, 'w') as f:
                f.write('backup')
        return self.env['om.backup.history']._system_create({
            'config_id': self.backup_config.id, 'destination_id': self.destination.id, 'database': 'test',
            'state': state, 'verified': state == 'done', 'start_date': start, 'end_date': start,
            'file_name': name, 'remote_ref': path if state == 'done' else False, 'pinned': pinned,
        })

    def test_retention_deletes_only_own_old_backups(self):
        foreign = os.path.join(self.folder, 'customer-export.zip')
        lookalike = os.path.join(self.folder, 'ombk_test_20200101T020000Z_0badc0de.zip')  # pattern, no history
        for path in (foreign, lookalike):
            with open(path, 'w') as f:
                f.write('not made by this configuration')
        old = self._backup_line(datetime.datetime(2020, 1, 1, 2))
        pinned = self._backup_line(datetime.datetime(2020, 1, 2, 2), pinned=True)
        newest = self._backup_line(datetime.datetime(2020, 1, 10, 2))
        failed = self._backup_line(datetime.datetime(2020, 1, 11, 2), state='failed')
        # today far later: every backup is outside the tiers, but the newest good one stays
        today = datetime.date(2026, 12, 8)
        self.destination.write({'keep_monthly': 1, 'master_password': MASTER})
        removed = self.backup_config._apply_retention(self.destination, 'test', today=today)
        self.assertEqual(removed, old)
        self.assertEqual(old.state, 'deleted')
        self.assertFalse(os.path.exists(old.remote_ref))
        for line in (pinned, newest):
            self.assertEqual(line.state, 'done')
            self.assertTrue(os.path.exists(line.remote_ref))
        self.assertEqual(failed.state, 'failed')
        self.assertTrue(os.path.exists(foreign))
        self.assertTrue(os.path.exists(lookalike))

    def test_master_password(self):
        Config = self.env['om.backup.config']
        with self.assertRaises(AccessDenied):
            Config.create({'name': 'No password', 'destination_ids': [
                Command.create({'name': 'Folder', 'kind': 'local', 'local_path': self.folder})]})
        with self.assertRaises(AccessDenied), mute_logger('odoo.addons.om_database_backup.models.backup_common'):
            self.backup_config.write({'scope': 'all', 'master_password': 'wrong'})
        with self.assertRaises(AccessDenied):
            self.destination.write({'local_path': '/tmp/elsewhere'})
        with self.assertRaises(AccessDenied):
            self.destination.write({'sftp_host_key': 'SHA256:attacker'})
        with self.assertRaises(AccessDenied):
            self.backup_config.write({'encrypt': False})
        # schedule and name are free; the password is never stored
        self.backup_config.write({'name': 'Renamed', 'frequency': 'weekly'})
        self.destination.write({'local_path': self.folder + '/sub', 'master_password': MASTER})
        self.assertEqual(self.destination.local_path, self.folder + '/sub')
        self.assertFalse(self.destination.master_password)
        line = self._backup_line(datetime.datetime(2020, 1, 1, 2))
        with self.assertRaises(UserError):
            line.with_user(self.env.ref('base.user_admin')).write({'state': 'failed'})
        line.with_user(self.env.ref('base.user_admin')).action_pin()
        self.assertTrue(line.pinned)

    def test_own_password_mode(self):
        """With the setting off, the user's own password replaces the master password, except to
        back up other databases."""
        user = new_test_user(self.env, login='om_backup_mgr',
                             groups='base.group_user,om_database_backup.group_om_backup_manager')
        self.env['ir.config_parameter'].sudo().set_param(REQUIRE_MASTER_PARAM, 'False')
        destination = self.destination.with_user(user)
        with self.assertRaises(AccessDenied):
            destination.write({'keep_daily': 9})
        destination.write({'keep_daily': 9, 'master_password': 'om_backup_mgr'})
        self.assertEqual(self.destination.keep_daily, 9)
        with self.assertRaises(AccessDenied), mute_logger('odoo.addons.om_database_backup.models.backup_common'):
            self.backup_config.with_user(user).write({'scope': 'all', 'master_password': 'om_backup_mgr'})

    def test_encryption_round_trip(self):
        data = os.urandom(3 * 1024 + 7)
        encrypted = io.BytesIO()
        writer = EncryptingWriter(encrypted, 'secret phrase', segment_size=1024)
        writer.write(data[:1000])
        writer.write(data[1000:])
        writer.close()
        out = io.BytesIO()
        decrypt_stream(io.BytesIO(encrypted.getvalue()), out, 'secret phrase')
        self.assertEqual(out.getvalue(), data)
        with self.assertRaises(DecryptionError):
            decrypt_stream(io.BytesIO(encrypted.getvalue()), io.BytesIO(), 'wrong phrase')
        # cut after a full segment: the missing last segment is detected
        cut = encrypted.getvalue()[:35 + 2 * (1024 + 16)]
        with self.assertRaises(DecryptionError):
            decrypt_stream(io.BytesIO(cut), io.BytesIO(), 'secret phrase')

    def test_retention_keeps_locked_backups(self):
        """A backup under delete protection is never removed before its lock ends."""
        old = self._backup_line(datetime.datetime(2020, 1, 1, 2))
        expired = self._backup_line(datetime.datetime(2020, 1, 2, 2))
        self._backup_line(datetime.datetime(2020, 1, 10, 2))
        old.sudo().write({'locked_until': datetime.datetime.now() + datetime.timedelta(days=3)})
        expired.sudo().write({'locked_until': datetime.datetime(2020, 2, 1)})
        self.destination.write({'keep_monthly': 1, 'master_password': MASTER})
        removed = self.backup_config._apply_retention(self.destination, 'test', today=datetime.date(2026, 12, 8))
        self.assertEqual(removed, expired)
        self.assertEqual(old.state, 'done')
        self.assertTrue(os.path.exists(old.remote_ref))
        self.assertIn('locked until', old.message)

    def test_webhook_signature(self):
        self.backup_config.write({'webhook_url': 'https://hooks.example.com/backup', 'webhook_secret': 's3cret'})
        sent = {}

        def post(url, data=None, headers=None, **kwargs):
            sent.update(url=url, data=data, headers=headers)
            return type('Response', (), {'status_code': 204})()
        with patch('odoo.addons.om_database_backup.models.om_backup_config.requests.post', post):
            ok, _text = self.backup_config._post_webhook('backup_failed', 'Backup failed', [{'database': 'test'}])
        self.assertTrue(ok)
        headers = sent['headers']
        expected = hmac.new(b's3cret', headers['X-Backup-Timestamp'].encode() + b'.' + sent['data'],
                            hashlib.sha256).hexdigest()
        self.assertEqual(headers['X-Backup-Signature'], 'sha256=' + expected)
        self.assertEqual(json.loads(sent['data'])['event'], 'backup_failed')
        self.backup_config.invalidate_cache(['webhook_secret'])
        self.assertFalse(self.backup_config.webhook_secret)

    def test_agent_token(self):
        line = self._backup_line(datetime.datetime(2020, 1, 1, 2))
        other = self.env['om.backup.config'].create({'name': 'Other', 'master_password': MASTER, 'tz': 'UTC'})
        Agent = self.env['om.backup.agent']
        with self.assertRaises(AccessDenied):
            Agent.create({'name': 'NAS', 'config_ids': [Command.set(self.backup_config.ids)]})
        agent = Agent.create({'name': 'NAS', 'config_ids': [Command.set(self.backup_config.ids)],
                              'master_password': MASTER})
        with self.assertRaises(UserError):
            self.env['om.backup.access.wizard'].create({'action': 'agent_token', 'agent_id': agent.id})\
                .action_confirm()
        wizard = self.env['om.backup.access.wizard'].create(
            {'action': 'agent_token', 'agent_id': agent.id, 'password': MASTER})
        token = wizard.action_confirm()['context']['om_backup_new_token']
        self.assertEqual(Agent._authenticate(token), agent)
        self.assertFalse(Agent._authenticate(token[:-2] + 'xx'))
        self.assertNotIn(token, agent.sudo().token_hash)
        self.assertEqual([b['id'] for b in agent._listing()], line.ids)
        self.assertNotIn(other, agent.config_ids)
        agent.action_revoke_token()
        self.assertFalse(Agent._authenticate(token))

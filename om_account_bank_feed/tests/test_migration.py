import importlib.util
from pathlib import Path
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMigration(TransactionCase):

    def test_post_migrate_on_old_rows(self):
        """ The rows of a database of the previous version have no value in the new columns """
        journal = self.env['account.journal'].search([], limit=1)
        provider = self.env['bank.feed.connection']._fields['provider']
        selection = [*provider.selection, ('mock', 'Mock')]
        with patch.object(provider, 'selection', selection), patch.object(provider, '_selection', dict(selection)):
            connection = self.env['bank.feed.connection'].create({'name': 'Old', 'provider': 'mock'})
        log_id = connection._log('info', 'old log').id
        self.env.flush_all()
        self.env.cr.execute("""
            UPDATE account_journal SET bank_feed_settlement_mode = NULL, bank_feed_settlement_tolerance = NULL,
                   bank_feed_settlement_days = NULL WHERE id = %s
        """, [journal.id])
        self.env.cr.execute("UPDATE bank_feed_log SET linked_count = NULL WHERE id = %s", [log_id])
        path = Path(__file__).parent.parent / 'migrations' / '1.0.1' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('om_account_bank_feed_post_migrate', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for _run in range(2):  # idempotent
            module.migrate(self.env.cr, '20.0.1.0.0')
        self.env.invalidate_all()
        self.env.cr.execute("""
            SELECT id, name, bank_feed_settlement_mode, bank_feed_settlement_tolerance, bank_feed_settlement_days,
                   bank_feed_settlement_journal_id
              FROM account_journal WHERE id = %s
        """, [journal.id])
        row = self.env.cr.fetchone()
        self.assertEqual(row[0], journal.id)
        self.assertEqual(row[2:], ('suggest', 0, 10, None))
        self.assertEqual(journal.bank_feed_settlement_mode, 'suggest')
        self.env.cr.execute("SELECT linked_count, message FROM bank_feed_log WHERE id = %s", [log_id])
        self.assertEqual(self.env.cr.fetchone(), (0, 'old log'))

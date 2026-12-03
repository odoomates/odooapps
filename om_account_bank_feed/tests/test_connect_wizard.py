from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.om_account_bank_feed.wizard.bank_feed_connect import is_public_https

from .common import BankFeedCommon


@tagged('post_install', '-at_install')
class TestConnectWizard(BankFeedCommon):

    def wizard(self, **values):
        return self.env['bank.feed.connect.wizard'].create({'provider': 'mock', **values})

    def test_from_journal(self):
        journal = self.env['account.journal'].create({'name': 'Second Bank', 'code': 'BNK9', 'type': 'bank'})
        wizard = self.wizard(journal_id=journal.id)
        self.assertEqual(wizard.step, 'start')
        self.assertEqual(wizard._steps(), ['start', 'sync', 'accounts'])
        self.assertIn('o_bank_feed_stepper_current', wizard.progress)
        wizard.action_next()
        self.assertEqual(wizard.step, 'sync')
        wizard.action_back()
        self.assertEqual(wizard.step, 'start')
        wizard.action_next()
        action = wizard.action_connect()
        self.assertEqual(action['url'], 'https://provider.test/consent')
        connection = wizard.connection_id
        self.assertEqual(connection.pending_journal_id, journal)
        self.assertEqual(connection.name, 'Second Bank')
        self.assertEqual(journal.bank_statements_source, 'bank_feed')

    def test_without_journal(self):
        wizard = self.wizard(name='Card Bank')
        wizard.action_next()
        wizard.action_connect()
        connection = wizard.connection_id
        self.assertFalse(connection.pending_journal_id)
        self.assertEqual(connection.company_id, self.env.company)

    def test_journal_with_feed_refused(self):
        self.add_feed_account('bank', self.bank_journal)
        wizard = self.wizard(journal_id=self.bank_journal.id)
        with self.assertRaises(UserError):
            wizard.action_next()

    def test_existing_account(self):
        wizard = self.wizard(mode='existing')
        self.assertFalse(wizard.has_free_accounts)
        account = self.env['bank.feed.account'].create({
            'connection_id': self.connection.id, 'provider_account_ref': 'free', 'name': 'Free account',
        })
        journal = self.env['account.journal'].create({'name': 'Third Bank', 'code': 'BNK8', 'type': 'bank'})
        wizard = self.wizard(mode='existing', journal_id=journal.id, feed_account_id=account.id)
        self.assertTrue(wizard.has_free_accounts)
        wizard.action_connect()
        self.assertEqual(account.journal_id, journal)

    def test_link_accounts_step(self):
        account = self.env['bank.feed.account'].create({
            'connection_id': self.connection.id, 'provider_account_ref': 'card', 'name': 'Visa',
            'account_number': '4970 1234',
        })
        self.assertTrue(self.connection.has_unmapped_accounts)
        action = self.connection.action_link_accounts()
        wizard = self.env['bank.feed.connect.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.step, 'accounts')
        self.assertEqual(wizard.account_ids, account)
        account.action_create_card_journal()
        self.assertEqual(account.journal_id.type, 'credit')
        self.assertFalse(self.connection.has_unmapped_accounts)
        result = wizard.action_finish()
        self.assertEqual(result['res_id'], self.connection.id)

    def test_public_https(self):
        for url, public in [
            ('https://odoo.example.com', True),
            ('https://odoo.example.com:8443/', True),
            ('http://odoo.example.com', False),
            ('https://localhost:8069', False),
            ('https://127.0.0.1', False),
            ('https://192.168.1.20', False),
            ('https://10.0.0.5', False),
            ('https://odoo.local', False),
            ('https://[::1]', False),
            ('', False),
        ]:
            self.assertEqual(is_public_https(url), public, url)

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import BankFeedCommon


@tagged('post_install', '-at_install')
class TestOpeningBalance(BankFeedCommon):

    def setUp(self):
        super().setUp()
        self.account = self.add_feed_account('bank', self.bank_journal, balance=1150.0,
                                             sync_start_date=self.day(-20))
        self.add_transaction('bank', 't1', self.day(-10), 200.0, 'Customer')
        self.add_transaction('bank', 't2', self.day(-5), -50.0, 'Fee')

    def test_create_opening_balance(self):
        self.connection._sync()
        self.assertTrue(self.account.balance_mismatch)
        self.assertEqual(self.account.balance_difference, 1000.0)
        self.assertTrue(self.account.can_create_opening_balance)
        self.account.action_create_opening_balance()
        line = self.journal_lines(self.bank_journal)[0]
        self.assertEqual(line.date, self.day(-21))
        self.assertEqual(line.amount, 1000.0)
        self.assertFalse(line.bank_feed_transaction_id)
        self.assertFalse(self.account.balance_mismatch)
        self.assertFalse(self.account.can_create_opening_balance)
        log = self.env['bank.feed.log'].search([('account_id', '=', self.account.id)], limit=1)
        self.assertIn('Opening balance', log.message)
        # the next sync keeps the balance right and imports nothing again
        self.connection._sync()
        self.assertFalse(self.account.balance_mismatch)
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 3)

    def test_not_offered_with_earlier_lines(self):
        self.statement_line(self.bank_journal, self.day(-40), 300.0, 'Imported from a file')
        self.connection._sync()
        self.assertTrue(self.account.balance_mismatch)
        self.assertFalse(self.account.can_create_opening_balance)
        with self.assertRaises(UserError):
            self.account.action_create_opening_balance()
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 3)

    def test_not_offered_without_mismatch(self):
        self.feed_accounts[0]['balance'] = 150.0
        self.connection._sync()
        self.assertFalse(self.account.can_create_opening_balance)
        with self.assertRaises(UserError):
            self.account.action_create_opening_balance()

    def test_manager_only(self):
        self.connection._sync()
        self.env.user.group_ids -= self.env.ref('account.group_account_manager')
        with self.assertRaises(AccessError):
            self.account.action_create_opening_balance()

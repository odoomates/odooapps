from odoo.tests import tagged

from .common import BankFeedCommon


@tagged('post_install', '-at_install')
class TestDuplicates(BankFeedCommon):

    def setUp(self):
        super().setUp()
        self.account = self.add_feed_account('bank', self.bank_journal, sync_start_date=self.day(-30))

    def last_log(self):
        return self.env['bank.feed.log'].search([('account_id', '=', self.account.id)], limit=1)

    def test_first_sync_links_line_imported_earlier(self):
        manual = self.statement_line(self.bank_journal, self.day(-10), -42.5, 'ACME  Supplies, invoice 12')
        self.add_transaction('bank', 't1', self.day(-10), -42.5, 'acme supplies invoice 12')
        self.add_transaction('bank', 't2', self.day(-9), 10.0, 'Other')
        self.connection._sync()
        lines = self.journal_lines(self.bank_journal)
        self.assertEqual(len(lines), 2)
        self.assertEqual(manual.bank_feed_transaction_id, 't1')
        self.assertEqual(manual.bank_feed_account_id, self.account)
        self.assertEqual(self.last_log().linked_count, 1)
        self.assertEqual(self.last_log().imported_count, 1)
        # the next sync reads the same days again: nothing new
        self.connection._sync()
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 2)

    def test_count_aware(self):
        self.statement_line(self.bank_journal, self.day(-10), -3.0, 'Coffee')
        self.add_transaction('bank', 't1', self.day(-10), -3.0, 'Coffee')
        self.add_transaction('bank', 't2', self.day(-10), -3.0, 'Coffee')
        self.connection._sync()
        lines = self.journal_lines(self.bank_journal)
        self.assertEqual(len(lines), 2, "two coffees at the bank, one in the journal: one more line")
        self.assertEqual(sorted(lines.mapped('bank_feed_transaction_id')), ['t1', 't2'])

    def test_different_label_or_amount_imported(self):
        self.statement_line(self.bank_journal, self.day(-10), -3.0, 'Coffee')
        self.add_transaction('bank', 't1', self.day(-10), -3.0, 'Tea')
        self.add_transaction('bank', 't2', self.day(-10), -3.5, 'Coffee')
        self.connection._sync()
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 3)

    def test_after_first_sync_only_overlap(self):
        self.add_transaction('bank', 't1', self.day(-10), 100.0, 'First')
        self.connection._sync()
        # typed by hand after the first sync: in the days read again, and after the last transaction imported
        in_overlap = self.statement_line(self.bank_journal, self.day(-12), -7.0, 'Parking')
        later = self.statement_line(self.bank_journal, self.day(-2), -9.0, 'Toll')
        self.add_transaction('bank', 't2', self.day(-12), -7.0, 'Parking')
        self.add_transaction('bank', 't3', self.day(-2), -9.0, 'Toll')
        self.connection._sync()
        self.assertEqual(in_overlap.bank_feed_transaction_id, 't2')
        self.assertFalse(later.bank_feed_transaction_id, "after the last transaction imported: imported as before")
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 4)

    def test_pending_never_linked(self):
        self.connection.include_pending = True
        manual = self.statement_line(self.bank_journal, self.day(-10), -3.0, 'Coffee')
        self.add_transaction('bank', 't1', self.day(-10), -3.0, 'Coffee', pending=True)
        self.connection._sync()
        self.assertFalse(manual.bank_feed_transaction_id)
        self.assertTrue(manual.exists())
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 2)

    def test_lines_of_feed_not_linked_again(self):
        self.add_transaction('bank', 't1', self.day(-10), -3.0, 'Coffee')
        self.connection._sync()
        self.add_transaction('bank', 't2', self.day(-10), -3.0, 'Coffee')
        self.connection._sync()
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 2,
                         "a second identical transaction of the feed is a second line")

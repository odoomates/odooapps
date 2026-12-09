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

    def test_after_first_sync(self):
        self.add_transaction('bank', 't1', self.day(-10), 100.0, 'First')
        self.connection._sync()
        # typed by hand after the first sync: in the days read again, and after the last transaction imported
        in_overlap = self.statement_line(self.bank_journal, self.day(-12), -7.0, 'Parking')
        later = self.statement_line(self.bank_journal, self.day(-2), -9.0, 'Toll')
        self.add_transaction('bank', 't2', self.day(-12), -7.0, 'Parking')
        self.add_transaction('bank', 't3', self.day(-2), -9.0, 'Toll')
        self.connection._sync()
        self.assertEqual(in_overlap.bank_feed_transaction_id, 't2')
        self.assertEqual(later.bank_feed_transaction_id, 't3')
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 3)

    def test_lines_imported_during_an_outage(self):
        # synced up to day -20, then the feed stops; the days after come from the bank file
        self.add_transaction('bank', 't1', self.day(-20), 100.0, 'Deposit')
        self.connection._sync()
        imported = [self.statement_line(self.bank_journal, self.day(offset), amount, label)
                    for offset, amount, label in ((-19, -12.0, 'PRLV SEPA ENERGY SUPPL'), (-18, -3.0, 'Coffee'),
                                                  (-15, 250.0, 'VIR CUSTOMER 42'))]
        # the feed syncs again: its longer labels start with the ones of the file
        self.add_transaction('bank', 't2', self.day(-19), -12.0, 'Prlv Sepa Energy Supplier ref 99')
        self.add_transaction('bank', 't3', self.day(-18), -3.0, 'Coffee')
        self.add_transaction('bank', 't4', self.day(-15), 250.0, 'VIR CUSTOMER 42')
        self.add_transaction('bank', 't5', self.day(-14), -8.0, 'Parking')
        self.connection._sync()
        self.assertEqual([line.bank_feed_transaction_id for line in imported], ['t2', 't3', 't4'])
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 5)
        self.assertEqual(self.last_log().linked_count, 3)

    def test_same_amount_other_label_left_to_check(self):
        manual = self.statement_line(self.bank_journal, self.day(-10), -3.0, 'Coffee')
        self.add_transaction('bank', 't1', self.day(-10), -3.0, 'Tea')
        self.connection._sync()
        self.assertFalse(manual.bank_feed_transaction_id, "never guessed")
        self.assertEqual(len(self.journal_lines(self.bank_journal)), 2)
        self.assertEqual(self.last_log().level, 'warning')
        self.assertIn('check them for duplicates', self.last_log().message)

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

    def test_file_imported_after_the_feed(self):
        if 'account.statement.import' not in self.env:
            self.skipTest("the statement import is not installed")
        self.add_transaction('bank', 't1', self.day(-12), -12.0, 'Prlv Sepa Energy Supplier ref 99')
        self.add_transaction('bank', 't2', self.day(-11), -3.0, 'Coffee')
        self.connection._sync()
        # the monthly file of the bank: the same transactions, a second coffee and a new one
        rows = [(-12, '-12.00', 'PRLV SEPA ENERGY SUPPL'), (-11, '-3.00', 'Coffee'), (-11, '-3.00', 'Coffee'),
                (-10, '40.00', 'Refund')]
        content = '!Type:Bank\n' + ''.join(
            'D%s\nT%s\nP%s\n^\n' % (self.day(offset).strftime('%d/%m/%Y'), amount, label)
            for offset, amount, label in rows)
        attachment = self.env['ir.attachment'].create({'name': 'statement.qif', 'raw': content.encode()})
        self.env['account.statement.import'].create({
            'attachment_ids': [(6, 0, attachment.ids)], 'journal_id': self.bank_journal.id,
            'date_format': '%d/%m/%Y',
        }).action_import()
        lines = self.journal_lines(self.bank_journal)
        self.assertEqual(len(lines), 4, "the feed lines are not imported again, the second coffee and the refund are")
        self.assertEqual(sorted(lines.mapped('amount')), [-12.0, -3.0, -3.0, 40.0])

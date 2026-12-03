from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import BankFeedCommon


@tagged('post_install', '-at_install')
class TestCardSettlement(BankFeedCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.card_journal = cls.env['account.journal'].create({
            'name': 'Deferred Card', 'code': 'DCARD', 'type': 'credit',
            'bank_feed_settlement_journal_id': cls.bank_journal.id,
        })

    def setUp(self):
        super().setUp()
        self.bank_account = self.add_feed_account('bank', self.bank_journal)
        self.card_account = self.add_feed_account('card', self.card_journal)
        # the card transactions of the period, then the debit of their total on the bank account
        self.add_transaction('card', 'c1', self.day(-35), -100.0, 'Restaurant')
        self.add_transaction('card', 'c2', self.day(-30), -400.0, 'Hotel')
        self.add_transaction('card', 'c3', self.day(-24), -50.0, 'Fuel, next period')

    def settlements(self):
        return self.env['bank.feed.card.settlement'].search([('card_journal_id', '=', self.card_journal.id)])

    def test_suggested_then_confirmed(self):
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CB DIFFERE 1234')
        self.connection._sync()
        settlement = self.settlements()
        self.assertEqual(settlement.state, 'suggested')
        self.assertEqual(settlement.amount, 500.0)
        self.assertEqual(settlement.card_total, 500.0)
        self.assertEqual(settlement.card_line_ids.mapped('bank_feed_transaction_id'), ['c1', 'c2'])
        debit = settlement.bank_line_id
        self.assertFalse(debit.is_reconciled, "a suggestion books nothing")

        settlement.action_confirm()
        self.assertEqual(settlement.state, 'done')
        self.assertTrue(debit.is_reconciled)
        card_line = settlement.card_line_id
        self.assertTrue(settlement.counterpart_created)
        self.assertEqual(card_line.journal_id, self.card_journal)
        self.assertEqual(card_line.amount, 500.0)
        self.assertTrue(card_line.is_reconciled)
        transfer = self.env.company.transfer_account_id
        transfer_lines = (debit | card_line).move_id.line_ids.filtered(lambda line: line.account_id == transfer)
        self.assertEqual(len(transfer_lines), 2)
        self.assertTrue(all(line.reconciled for line in transfer_lines))
        self.assertEqual(sum(transfer_lines.mapped('balance')), 0.0)
        # the expenses stay in the card journal: its balance is the next period only
        self.assertEqual(sum(self.journal_lines(self.card_journal).mapped('amount')), -50.0)

    def test_balance_checked_again_after_booking(self):
        self.feed_accounts[1]['balance'] = -50.0  # the card account at the bank: the next period only
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        self.assertTrue(self.card_account.balance_mismatch, "the period is not settled yet")
        self.settlements().action_confirm()
        self.assertFalse(self.card_account.balance_mismatch)
        self.assertFalse(self.card_account.can_create_opening_balance)

    def test_automatic_booking(self):
        self.card_journal.bank_feed_settlement_mode = 'auto'
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        self.assertEqual(settlement.state, 'done')
        self.assertTrue(settlement.bank_line_id.is_reconciled)

    def test_tolerance(self):
        self.card_journal.bank_feed_settlement_tolerance = 0.05
        self.add_transaction('bank', 'b1', self.day(-25), -500.03, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        self.assertEqual(settlement.state, 'suggested')
        self.assertAlmostEqual(settlement.difference, 0.03)

    def test_mismatch_is_reported_not_booked(self):
        self.card_journal.write({'bank_feed_settlement_label': 'cb differe', 'bank_feed_settlement_mode': 'auto'})
        self.add_transaction('bank', 'b1', self.day(-25), -480.0, 'CB DIFFERE 1234')
        self.connection._sync()
        settlement = self.settlements()
        self.assertEqual(settlement.state, 'mismatch')
        self.assertEqual(settlement.difference, -20.0)
        self.assertFalse(settlement.bank_line_id.is_reconciled)
        self.assertIn('Nothing was booked', settlement.note)
        def notices():
            return self.env['bank.feed.log'].search_count([
                ('connection_id', '=', self.connection.id), ('message', 'like', 'Nothing was booked')])
        self.assertEqual(notices(), 1)
        self.connection._sync()
        self.assertEqual(self.settlements(), settlement, "the same notice is updated, not duplicated")
        self.assertEqual(notices(), 1, "reported once while the amounts stay the same")
        # the missing transaction comes: the notice becomes a suggestion
        self.feed_transactions['card'][1]['amount'] = -380.0
        self.card_journal.bank_feed_settlement_mode = 'suggest'
        self.journal_lines(self.card_journal).filtered(
            lambda line: line.bank_feed_transaction_id == 'c2').with_context(force_delete=True).unlink()
        self.connection._sync()
        self.assertEqual(self.settlements().state, 'suggested')

    def test_label_pattern_filters_debits(self):
        self.card_journal.bank_feed_settlement_label = 'CB DIFFERE'
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'Rent')
        self.connection._sync()
        self.assertFalse(self.settlements())

    def test_unrelated_debit_ignored(self):
        self.add_transaction('bank', 'b1', self.day(-25), -123.0, 'Rent')
        self.connection._sync()
        self.assertFalse(self.settlements())

    def test_debit_outside_window_ignored(self):
        self.add_transaction('bank', 'b1', self.day(-5), -500.0, 'CARD')
        self.connection._sync()
        self.assertFalse(self.settlements(), "25 days after the period: not its settlement")

    def test_card_credit_from_feed_is_counterpart(self):
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.add_transaction('card', 'c4', self.day(-25), 500.0, 'Payment received')
        self.connection._sync()
        settlement = self.settlements()
        settlement.action_confirm()
        self.assertFalse(settlement.counterpart_created)
        self.assertEqual(settlement.card_line_id.bank_feed_transaction_id, 'c4')
        self.assertEqual(len(self.journal_lines(self.card_journal)), 4)

    def test_created_counterpart_linked_when_feed_brings_it(self):
        self.card_journal.bank_feed_settlement_mode = 'auto'
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        self.assertTrue(settlement.counterpart_created)
        self.add_transaction('card', 'c4', self.day(-24), 500.0, 'Payment received')
        self.connection._sync()
        self.assertEqual(settlement.card_line_id.bank_feed_transaction_id, 'c4')
        self.assertEqual(len(self.journal_lines(self.card_journal)), 4, "the payment is not imported twice")

    def test_undo(self):
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        settlement.action_confirm()
        card_line = settlement.card_line_id
        settlement.action_undo()
        self.assertEqual(settlement.state, 'dismissed')
        self.assertFalse(card_line.exists())
        self.assertFalse(settlement.bank_line_id.is_reconciled)
        suspense = self.bank_journal.suspense_account_id
        self.assertIn(suspense, settlement.bank_line_id.move_id.line_ids.account_id)
        self.connection._sync()
        self.assertEqual(self.settlements(), settlement, "a dismissed debit is not suggested again")

    def test_dismiss(self):
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        settlement.action_dismiss()
        self.assertEqual(settlement.state, 'dismissed')
        self.assertFalse(settlement.bank_line_id.is_reconciled)
        self.assertEqual(len(self.journal_lines(self.card_journal)), 3, "nothing created on the card journal")
        self.env['bank.feed.card.settlement']._find_settlements(self.card_journal)
        self.assertEqual(self.settlements(), settlement)

    def test_next_period_after_booked_one(self):
        self.card_journal.bank_feed_settlement_mode = 'auto'
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.add_transaction('card', 'c5', self.day(-10), -25.0, 'Taxi')
        self.add_transaction('bank', 'b2', self.day(-3), -75.0, 'CARD')
        self.connection._sync()
        settlements = self.settlements().sorted('date')
        self.assertEqual(settlements.mapped('state'), ['done', 'done'])
        self.assertEqual(settlements[1].card_line_ids.mapped('bank_feed_transaction_id'), ['c3', 'c5'])

    def test_long_history_mismatch(self):
        """ Card transactions over more than one period, no settlement booked yet: the notice shows the longest
        period that fits, the matching runs on the latest ones """
        self.card_journal.bank_feed_settlement_label = 'CARD'
        self.card_account.sync_start_date = self.day(-100)
        for index in range(30):
            self.add_transaction('card', f'h{index}', self.day(-90 + index), -10.0, f'Old {index}')
        self.add_transaction('bank', 'b1', self.day(-25), -515.0, 'CARD')
        self.connection._sync()
        self.assertEqual(len(self.journal_lines(self.card_journal)), 33)
        settlement = self.settlements()
        self.assertEqual(settlement.state, 'mismatch')
        self.assertEqual(settlement.period_end, self.day(-30))
        self.assertEqual(settlement.period_start, self.day(-70), "the longest period of at most 40 days")
        self.assertEqual(settlement.card_total, 600.0)
        self.add_transaction('bank', 'b2', self.day(-24), -500.0, 'CARD 2')
        self.connection._sync()
        self.assertEqual(self.settlements().filtered(lambda s: s.state == 'suggested').card_total, 500.0)

    def test_ambiguous_not_booked_automatically(self):
        other_card = self.env['account.journal'].create({
            'name': 'Second Card', 'code': 'DCAR2', 'type': 'credit',
            'bank_feed_settlement_journal_id': self.bank_journal.id, 'bank_feed_settlement_mode': 'auto',
        })
        self.card_journal.bank_feed_settlement_mode = 'auto'
        self.add_feed_account('card2', other_card)
        self.add_transaction('card2', 'd1', self.day(-30), -500.0, 'Laptop')
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.env['bank.feed.card.settlement'].search([])
        self.assertEqual(len(settlement), 1)
        self.assertEqual(settlement.state, 'suggested')
        self.assertTrue(settlement.ambiguous)

    def test_confirm_needs_manager(self):
        self.add_transaction('bank', 'b1', self.day(-25), -500.0, 'CARD')
        self.connection._sync()
        settlement = self.settlements()
        self.env.user.group_ids -= self.env.ref('account.group_account_manager')
        with self.assertRaises(AccessError):
            settlement.action_confirm()
        with self.assertRaises(AccessError):
            settlement.action_undo()
        self.assertEqual(settlement.state, 'suggested')

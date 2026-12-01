from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestSplitMoveLine(AccountTestInvoicingCommon):
    """ Splitting a journal item moves its amounts to other accounts: nothing may be created or lost on the way,
    in the currency of the item nor in the one of the company. """

    @classmethod
    def setup_other_currency(cls, code, rates):
        """ setup_other_currency() of Odoo 17 and later """
        currency = cls.env['res.currency'].with_context(active_test=False).search([('name', '=', code)], limit=1)
        currency.rate_ids.unlink()
        currency.write({'active': True, 'rate_ids': [Command.create(
            {'name': rate_date, 'rate': rate, 'company_id': cls.env.company.id}) for rate_date, rate in rates]})
        return currency

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # 100.00 in the foreign currency is 33.33 in the one of the company: halves of it do not round evenly
        cls.foreign = cls.setup_other_currency('EUR', rates=[('2026-01-01', 3.0)])
        cls.expense = cls.company_data['default_account_expense']
        cls.payable = cls.company_data['default_account_payable']
        Account = cls.env['account.account']
        cls.rent = Account.create({'code': 'SPLIT1', 'name': 'Rent', 'account_type': 'expense'})
        cls.power = Account.create({'code': 'SPLIT2', 'name': 'Electricity', 'account_type': 'expense'})

    def _entry(self, post):
        move = self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id, 'date': '2026-02-01',
            'line_ids': [
                Command.create({'name': 'Costs', 'account_id': self.expense.id, 'currency_id': self.foreign.id,
                                'amount_currency': 100.0, 'balance': 33.33}),
                Command.create({'name': 'Owed', 'account_id': self.payable.id, 'currency_id': self.foreign.id,
                                'partner_id': self.partner_a.id, 'amount_currency': -100.0, 'balance': -33.33}),
            ],
        })
        if post:
            move.action_post()
        return move

    def _split(self, line, mode, values):
        wizard = self.env['om.split.move.line'].with_context(
            active_model='account.move.line', active_ids=line.ids).create({
                'mode': mode, 'date': '2026-02-15',
                'split_ids': [Command.create({'account_id': account.id, 'value': value}) for account, value in values],
            })
        return wizard.action_split()

    def _totals(self, lines):
        """ :return: {account: (amount in the foreign currency, balance)} of `lines` """
        totals = {}
        for line in lines:
            currency, balance = totals.get(line.account_id, (0.0, 0.0))
            totals[line.account_id] = (round(currency + line.amount_currency, 2), round(balance + line.balance, 2))
        return totals

    def test_a_posted_item_split_in_full_leaves_nothing_behind(self):
        move = self._entry(post=True)
        line = move.line_ids.filtered(lambda line: line.account_id == self.expense)
        action = self._split(line, 'amount', [(self.rent, 50.0), (self.power, 50.0)])
        split = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(split.state, 'posted')
        self.assertEqual(str(split.date), '2026-02-15')
        # what was posted stays as it is
        self.assertEqual((line.amount_currency, line.balance), (100.0, 33.33))
        totals = self._totals(line | split.line_ids)
        # the expense account is emptied in both currencies, its amounts are all on the new accounts
        self.assertEqual(totals[self.expense], (0.0, 0.0))
        self.assertEqual(totals[self.rent][0] + totals[self.power][0], 100.0)
        self.assertAlmostEqual(totals[self.rent][1] + totals[self.power][1], 33.33)
        self.assertAlmostEqual(sum(split.line_ids.mapped('balance')), 0.0)

    def test_a_posted_item_split_in_a_locked_period(self):
        """ The entry moving the parts never goes into a locked period: it is posted on the first open day, and
        says so. """
        move = self._entry(post=True)
        line = move.line_ids.filtered(lambda line: line.account_id == self.expense)
        self.env.company.fiscalyear_lock_date = '2026-02-20'
        action = self._split(line, 'amount', [(self.rent, 40.0)])
        split = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(split.state, 'posted')
        self.assertEqual(str(split.date), '2026-02-21')
        self.assertTrue(any('locked period' in str(message.body) for message in split.message_ids))
        totals = self._totals(line | split.line_ids)
        self.assertEqual(totals[self.expense], (60.0, 20.0))
        self.assertEqual(totals[self.rent], (40.0, 13.33))

    def test_a_posted_bill_item_is_split_in_a_miscellaneous_journal(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.partner_a.id, 'invoice_date': '2026-02-01',
            'invoice_line_ids': [Command.create({'name': 'Costs', 'account_id': self.expense.id, 'price_unit': 50.0,
                                                 'tax_ids': []})],
        })
        bill.action_post()
        line = bill.invoice_line_ids
        split = self.env['account.move'].browse(self._split(line, 'amount', [(self.rent, 20.0)])['res_id'])
        self.assertEqual((split.journal_id.type, split.journal_id.company_id), ('general', bill.company_id))
        self.assertEqual(self._totals(line | split.line_ids)[self.expense], (30.0, 30.0))
        self.assertEqual(self._totals(split.line_ids)[self.rent], (20.0, 20.0))

    def test_a_draft_item_split_in_part_or_in_full_stays_balanced(self):
        move = self._entry(post=False)
        line = move.line_ids.filtered(lambda line: line.account_id == self.expense)
        # a third: what the percentages leave is on the item
        self._split(line, 'percent', [(self.rent, 100.0 / 3)])
        totals = self._totals(move.line_ids)
        self.assertEqual(totals[self.rent], (33.33, 11.11))
        self.assertEqual(totals[self.expense], (66.67, 22.22))
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0.0)
        # then the rest, in halves: the item goes, the amounts it had are all on the new accounts
        self._split(line, 'percent', [(self.rent, 50.0), (self.power, 50.0)])
        self.assertFalse(line.exists())
        totals = self._totals(move.line_ids)
        self.assertNotIn(self.expense, totals)
        self.assertEqual(totals[self.rent][0] + totals[self.power][0], 100.0)
        self.assertAlmostEqual(totals[self.rent][1] + totals[self.power][1], 33.33)
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0.0)
        move.action_post()
        self.assertEqual(move.state, 'posted')

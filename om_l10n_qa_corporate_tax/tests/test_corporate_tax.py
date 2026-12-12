from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_qa_corporate_tax.models import cit_rules


@tagged('post_install', '-at_install')
class TestQatarCorporateTax(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        Account = cls.env['account.account']

        def account(code, name, account_type, category=None):
            values = {'code': code, 'name': name, 'account_type': account_type}
            if category:
                values['tag_ids'] = [Command.set(cls.env.ref('om_l10n_qa_corporate_tax.tag_%s' % category).ids)]
            return Account.create(values)

        cls.revenue = account('400900', 'Sales QA', 'income')
        cls.exempt = account('400901', 'Dividends from Qatari companies', 'income_other', 'exempt_income')
        cls.expense = account('600900', 'Operating expenses', 'expense')
        cls.fines = account('600901', 'Traffic fines', 'expense', 'fines')
        cls.donations = account('600902', 'Donations', 'expense', 'donations')
        cls.bank = cls.company_data['default_journal_bank'].default_account_id

    def entry(self, day, account, amount):
        """A posted entry against the bank: positive = income (credit), negative = expense (debit)."""
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': day,
            'line_ids': [
                Command.create({'account_id': account.id, 'name': account.name,
                                'credit': max(amount, 0.0), 'debit': max(-amount, 0.0)}),
                Command.create({'account_id': self.bank.id, 'name': account.name,
                                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0)}),
            ],
        })
        move.action_post()
        return move

    def test_rules(self):
        """Due date four months after the year end; donations above 3 %; losses used oldest first, expired after
        five years, a new loss carried forward."""
        self.assertEqual(cit_rules.due_date(date(2026, 12, 31)), date(2027, 4, 30))
        self.assertEqual(cit_rules.due_date(date(2026, 6, 30)), date(2026, 10, 31))
        self.assertEqual(cit_rules.donations_disallowed(50000.0, 400000.0, 3.0), 38000.0)
        self.assertEqual(cit_rules.donations_disallowed(5000.0, 400000.0, 3.0), 0.0)
        result = cit_rules.use_losses(50000.0, [(2020, 30000.0), (2022, 40000.0), (2025, 10000.0)], 2026)
        self.assertEqual(result['used'], 50000.0)
        self.assertEqual(result['taxable_income'], 0.0)
        self.assertEqual(result['lines'], [(2020, 30000.0, 0.0, 30000.0, 0.0), (2022, 40000.0, 40000.0, 0.0, 0.0),
                                           (2025, 10000.0, 10000.0, 0.0, 0.0)])
        result = cit_rules.use_losses(-25000.0, [(2021, 8000.0)], 2026)
        self.assertEqual(result['lines'], [(2021, 8000.0, 0.0, 8000.0, 0.0), (2026, 0.0, 0.0, 0.0, 25000.0)])
        self.assertEqual(cit_rules.tax(288000.0, 40.0, 10.0), (172800.0, 17280.0))

    def test_working_paper(self):
        """From the accounting profit to the tax: tagged adjustments, donations above the limit, a loss entered by
        hand in its last year, the exempt share of the Qatari owners, the tax at 10 %; a manual change is kept;
        the next year takes the losses and the exempt share; a filed year is locked."""
        self.entry('2026-03-01', self.revenue, 1000000.0)
        self.entry('2026-04-01', self.exempt, 20000.0)
        self.entry('2026-05-01', self.expense, -600000.0)
        self.entry('2026-06-01', self.fines, -10000.0)
        self.entry('2026-07-01', self.donations, -50000.0)
        record = self.env['om.l10n.qa.cit.return'].create({
            'company_id': self.company.id, 'date_from': '2026-01-01', 'date_to': '2026-12-31',
            'exempt_percent': 40.0,
            'loss_ids': [Command.create({'loss_year': 2021, 'amount_bf': 100000.0})],
        })
        self.assertEqual(str(record.due_date), '2027-04-30')
        record.action_compute()
        self.assertEqual((record.revenue, record.profit_before_tax), (1000000.0, 360000.0))
        lines = {line.category_id.source + ':' + (line.category_id.tag_id.name or ''): line.amount
                 for line in record.line_ids}
        self.assertEqual(lines, {'tag:Qatar CIT: Fines and penalties': 10000.0,
                                 'tag:Qatar CIT: Exempt income': -20000.0,
                                 'donations:Qatar CIT: Donations': 38000.0})
        self.assertEqual((record.adjusted_income, record.losses_used, record.taxable_income),
                         (388000.0, 100000.0, 288000.0))
        self.assertEqual((record.taxable_share, record.tax, record.tax_payable), (172800.0, 17280.0, 17280.0))
        self.assertEqual(record.loss_ids.mapped('amount_cf'), [0.0])
        self.assertEqual(record.difference_books, -17280.0)
        labels = [row[0] for row in record._om_reconciliation()]
        self.assertEqual(labels[0], 'Net profit of the accounts')
        self.assertEqual(record._om_reconciliation()[-1][1], 17280.0)

        # a manual change is kept on the next computation
        fines = record.line_ids.filtered(lambda line: line.amount == 10000.0)
        fines.amount = 4000.0
        record.write({'tax_paid': 5000.0})
        record.action_compute()
        self.assertEqual((fines.amount, fines.computed_amount, fines.is_manual), (4000.0, 10000.0, True))
        self.assertEqual((record.taxable_income, record.tax, record.tax_payable), (282000.0, 16920.0, 11920.0))
        self.assertTrue(record._om_xlsx())

        # 2027: a loss, carried forward; the exempt share comes from 2026
        self.entry('2027-03-01', self.expense, -70000.0)
        following = self.env['om.l10n.qa.cit.return'].new({
            'company_id': self.company.id, 'date_from': '2027-01-01', 'date_to': '2027-12-31'})
        following._onchange_previous()
        self.assertEqual(following.exempt_percent, 40.0)
        following = self.env['om.l10n.qa.cit.return'].create({
            'company_id': self.company.id, 'date_from': '2027-01-01', 'date_to': '2027-12-31',
            'exempt_percent': following.exempt_percent})
        following.action_compute()
        self.assertEqual((following.taxable_income, following.tax, following.losses_cf), (0.0, 0.0, 70000.0))
        self.assertEqual([(loss.loss_year, loss.amount_cf) for loss in following.loss_ids], [(2027, 70000.0)])

        # filed: locked
        with self.assertRaises(UserError):
            record.action_file()
        record.write({'reference': 'CIT-2026', 'filing_date': '2027-04-20'})
        record.action_file()
        with self.assertRaises(UserError):
            record.exempt_percent = 10.0
        with self.assertRaises(UserError):
            fines.amount = 1.0
        with self.assertRaises(UserError):
            record.action_compute()
        record.action_draft()
        record.exempt_percent = 10.0

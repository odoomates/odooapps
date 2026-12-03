from unittest.mock import patch

from odoo import fields
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_reconcile.models import bank_reconciliation_screen


@tagged('post_install', '-at_install')
class TestDashboard(AccountTestInvoicingCommon):
    """ The bank and cash cards of the dashboard: what is left to do on the account, and typing transactions in. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.om_reconcile_auto = False
        cls.bank = cls.company_data['default_journal_bank']
        cls.cash = cls.company_data['default_journal_cash']

    def _dashboard(self, journal):
        return journal._get_journal_dashboard_data_batched()[journal.id]

    def test_new_transaction(self):
        action = self.bank.om_action_new_transaction()
        self.assertEqual((action['res_model'], action['target']), ('account.bank.statement.line', 'new'))
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        with Form(self.env['account.bank.statement.line'].with_context(action['context']), view=view) as form:
            form.payment_ref = 'Bank fee'
            form.amount = -12.5
        st_line = form.record
        self.assertEqual(st_line.journal_id, self.bank)
        self.assertFalse(st_line.is_reconciled)
        self.assertEqual(self._dashboard(self.bank)['number_to_reconcile'], 1)

        action = st_line.om_action_reconcile()
        self.assertEqual(action['tag'], 'om_bank_reconciliation')
        self.assertEqual(action['params'], {'journal_id': self.bank.id, 'filter': 'all', 'st_line_id': st_line.id})

    def test_new_cash_statement(self):
        action = self.cash.om_action_new_statement()
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        with Form(self.env['account.bank.statement'].with_context(action['context']), view=view) as form:
            form.name = 'Cash of the day'
            with form.line_ids.new() as line:
                line.payment_ref = 'Coffee'
                line.amount = -3.0
            with form.line_ids.new() as line:
                line.payment_ref = 'Counter sale'
                line.amount = 10.0
            form.balance_end_real = 7.0
        statement = form.record
        self.assertEqual(statement.journal_id, self.cash)
        self.assertEqual(statement.line_ids.journal_id, self.cash)
        self.assertEqual(statement.balance_end, 7.0)
        self.assertTrue(statement.is_complete)

        data = self._dashboard(self.cash)
        self.assertTrue(data['has_at_least_one_statement'])
        self.assertEqual(data['number_to_reconcile'], 2)
        action = self.cash.om_action_open_last_statement()
        self.assertEqual((action['res_model'], action['res_id']), ('account.bank.statement', statement.id))

    def test_transactions_to_review(self):
        st_line = self.env['account.bank.statement.line'].create({
            'journal_id': self.bank.id, 'date': '2026-01-20', 'amount': 50.0, 'payment_ref': 'Unknown deposit',
        })
        st_line.move_id.review_state = 'todo'
        self.assertEqual(self._dashboard(self.bank)['number_to_check'], 1)
        action = self.bank.om_action_open_to_review()
        self.assertEqual(action['params']['filter'], 'to_review')
        found = self.env['account.bank.statement.line'].om_bank_rec_search_transactions(
            journal_id=self.bank.id, state='to_review')
        self.assertEqual([tr['id'] for tr in found['transactions']], st_line.ids)

    def test_transactions_button_opens_the_transactions(self):
        """ The Transactions button of a bank, card or cash card lists the journal's transactions, also those in
        no statement; the statements stay under the journal name. Other journals keep their button. """
        statement = self.env['account.bank.statement'].create({
            'name': 'Statement 1', 'journal_id': self.bank.id,
            'line_ids': [(0, 0, {'payment_ref': 'In a statement', 'amount': 10.0, 'date': '2026-01-05'})],
        })
        loose = self.env['account.bank.statement.line'].create({
            'journal_id': self.bank.id, 'date': '2026-01-06', 'amount': -4.0, 'payment_ref': 'No statement',
        })
        self.env['account.bank.statement.line'].create({
            'journal_id': self.cash.id, 'date': '2026-01-06', 'amount': 7.0, 'payment_ref': 'Other journal',
        })
        arch = self.env['account.journal'].get_view(
            self.env.ref('account.account_journal_dashboard_kanban_view').id, 'kanban')['arch']
        self.assertIn('id="all_transactions_btn" type="object" name="om_action_open_transactions"', arch)

        action = self.bank.om_action_open_transactions()
        self.assertEqual(action['res_model'], 'account.bank.statement.line')
        self.assertEqual(action['context']['default_journal_id'], self.bank.id)
        self.assertEqual(self.env['account.bank.statement.line'].search(action['domain']),
                         statement.line_ids | loose)
        self.assertEqual(self.bank.open_action()['res_model'], 'account.bank.statement')
        self.assertEqual(self.company_data['default_journal_sale'].open_action()['res_model'], 'account.move')

    def test_journal_balance_is_the_balance_in_the_books(self):
        """ The card shows the balance of the journal's account in the books: also the transactions in no statement
        dated before the last statement and the entries booked directly on the account, never a draft. """
        for journal in (self.bank, self.cash, self.env['account.journal'].create({
                'name': 'Card', 'code': 'CARD', 'type': 'credit', 'company_id': self.env.company.id})):
            with self.subTest(journal=journal.type):
                self.env['account.bank.statement'].create({
                    'name': 'January', 'journal_id': journal.id,
                    'line_ids': [(0, 0, {'journal_id': journal.id, 'payment_ref': 'In', 'amount': 100.0,
                                         'date': '2026-01-05'}),
                                 (0, 0, {'journal_id': journal.id, 'payment_ref': 'Out', 'amount': -30.0,
                                         'date': '2026-01-06'})],
                })
                self.env['account.bank.statement.line'].create({
                    'journal_id': journal.id, 'date': '2026-01-02', 'amount': 5.0, 'payment_ref': 'In no statement',
                })
                draft = self.env['account.bank.statement.line'].create({
                    'journal_id': journal.id, 'date': '2026-01-10', 'amount': -12.0, 'payment_ref': 'Draft',
                })
                draft.move_id.button_draft()
                opening = self.env['account.move'].create({
                    'journal_id': self.company_data['default_journal_misc'].id, 'date': '2026-01-01',
                    'line_ids': [
                        (0, 0, {'account_id': journal.default_account_id.id, 'debit': 1000.0, 'name': 'Opening'}),
                        (0, 0, {'account_id': self.company_data['default_account_revenue'].id, 'credit': 1000.0,
                                'name': 'Opening'}),
                    ],
                })
                opening.action_post()
                self.env.invalidate_all()
                data = self._dashboard(journal)
                currency = journal.currency_id or journal.company_id.currency_id
                self.assertEqual(data['om_journal_balance'], currency.format(1075.0))

    def _summary_cards(self, env=None):
        return {card['id']: card for card in (env or self.env)['account.journal'].get_account_dashboard_kpis()}

    def test_summary_cards_open_the_figures(self):
        """ Without the dynamic reports, Expenses, Receivable and Payable open the records behind their figure (their
        totals are the figures); Invoices and Cash keep the account module's analyses. """
        today = fields.Date.context_today(self.env['account.journal'])
        self.init_invoice('out_invoice', amounts=[1000.0], invoice_date=today, post=True)
        self.init_invoice('out_refund', amounts=[150.0], invoice_date=today, post=True)
        paid = self.init_invoice('out_invoice', amounts=[400.0], invoice_date=today, post=True)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=paid.ids).create(
            {})._create_payments()
        self.init_invoice('in_invoice', amounts=[300.0], invoice_date=today, post=True)
        self.init_invoice('in_refund', amounts=[40.0], invoice_date=today, post=True)
        entry = self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id, 'date': today,
            'line_ids': [
                (0, 0, {'account_id': self.company_data['default_account_expense'].id, 'debit': 25.0, 'name': 'Fee'}),
                (0, 0, {'account_id': self.bank.default_account_id.id, 'credit': 25.0, 'name': 'Fee'}),
            ],
        })
        entry.action_post()

        missing = {key: ('om_account_reconcile.no_such_action', model)
                   for key, (_xmlid, model) in bank_reconciliation_screen.OM_DASHBOARD_CARD_REPORTS.items()}
        with patch.dict(bank_reconciliation_screen.OM_DASHBOARD_CARD_REPORTS, missing):
            cards = self._summary_cards()
        Journal = self.env['account.journal']
        self.assertEqual(cards['invoices']['action_id'], self.env.ref('account.action_account_invoice_report_all').id)
        self.assertEqual(cards['cash']['action_id'], self.env.ref('account.action_account_cashflow_analysis').id)

        expenses = cards['expenses']['action_id']
        self.assertEqual(expenses['res_model'], 'account.move.line')
        lines = self.env['account.move.line'].search(expenses['domain'])
        self.assertTrue(lines)
        self.assertAlmostEqual(sum(lines.mapped('balance')), Journal._get_profitability_kpi_amounts()['expenses'])
        self.assertIn(entry.line_ids.filtered('debit'), lines)

        unpaid = Journal._get_sale_purchase_kpi_amounts()
        for card_id, kpi in (('receivable', 'sale'), ('payable', 'purchase')):
            with self.subTest(card=card_id):
                action = cards[card_id]['action_id']
                self.assertEqual(action['res_model'], 'account.move')
                moves = self.env['account.move'].search(action['domain'])
                self.assertAlmostEqual(sum(moves.mapped('amount_residual_signed')), unpaid[kpi])
                self.assertEqual(len(moves), 2)
                self.assertNotIn(paid, moves)

    def test_summary_cards_open_the_dynamic_reports(self):
        """ With the dynamic reports, the cards open Profit and Loss, Aged Receivable and Aged Payable, each only for
        a user who may open it. """
        if 'om.dynamic.report.profit.loss' not in self.env:
            self.skipTest("om_dynamic_reports is not installed")
        cards = self._summary_cards()
        for card_id, xmlid in (('expenses', 'om_dynamic_reports.action_profit_loss'),
                               ('receivable', 'om_dynamic_reports.action_aged_receivable'),
                               ('payable', 'om_dynamic_reports.action_aged_payable')):
            self.assertEqual(cards[card_id]['action_id'], self.env.ref(xmlid).id)

        user = new_test_user(self.env, 'om_basic_dashboard', groups='account.group_account_basic',
                             company_id=self.env.company.id)
        cards = self._summary_cards(self.env(user=user))
        self.assertFalse(cards['expenses']['action_id'])
        self.assertEqual(cards['receivable']['action_id'], self.env.ref('om_dynamic_reports.action_aged_receivable').id)

    def test_summary_cards_of_an_invoicing_user(self):
        """ A user without accounting rights gets no journal items behind Expenses (the card stays as in the account
        module); Receivable and Payable still open the unpaid invoices and bills. """
        user = new_test_user(self.env, 'om_invoicing_dashboard', groups='account.group_account_basic',
                             company_id=self.env.company.id)
        missing = {key: ('om_account_reconcile.no_such_action', model)
                   for key, (_xmlid, model) in bank_reconciliation_screen.OM_DASHBOARD_CARD_REPORTS.items()}
        with patch.dict(bank_reconciliation_screen.OM_DASHBOARD_CARD_REPORTS, missing):
            cards = self._summary_cards(self.env(user=user))
        self.assertFalse(cards['expenses']['action_id'])
        self.assertEqual(cards['receivable']['action_id']['res_model'], 'account.move')
        self.assertEqual(cards['payable']['action_id']['res_model'], 'account.move')

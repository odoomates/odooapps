import unittest
from datetime import date, timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestTaxClosing(AccountTestInvoicingCommon):
    """ The periods of the tax report and the closing of a tax period """

    def _post(self, move_type, tax, amount):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.partner_a.id,
            'invoice_date': '2025-03-10', 'date': '2025-03-10',
            'invoice_line_ids': [Command.create({'name': 'test line', 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        move.action_post()
        return move

    def test_period_shortcuts(self):
        wizard = Form(self.env['account.tax.report.wizard'])
        today = fields.Date.context_today(self.env.user)
        wizard.period = 'last_quarter'
        first = today.replace(day=1, month=(today.month - 1) // 3 * 3 + 1)
        last_quarter_start = date(first.year - 1, 10, 1) if first.month == 1 else first.replace(month=first.month - 3)
        self.assertEqual(wizard.date_from, last_quarter_start)
        self.assertEqual(wizard.date_to, first - timedelta(days=1))
        wizard.period = 'this_year'
        dates = self.env.company.compute_fiscalyear_dates(today)
        self.assertEqual((wizard.date_from, wizard.date_to), (dates['date_from'], dates['date_to']))

    def test_tax_closing_entry(self):
        """ The tax due on the period leaves the tax accounts: 150 collected less 60 paid, 90 owed. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._post('in_invoice', self.tax_purchase_a, 400.0)
        payable = self.env['account.account'].create({
            'code': 'TAXPAY', 'name': 'Tax Payable', 'account_type': 'liability_current'})
        receivable = self.env['account.account'].create({
            'code': 'TAXREC', 'name': 'Tax Receivable', 'account_type': 'asset_current'})
        values = {'date_from': '2025-03-01', 'date_to': '2025-03-31',
                  'journal_id': self.company_data['default_journal_misc'].id,
                  'payable_account_id': payable.id, 'receivable_account_id': receivable.id}
        closing = self.env['account.tax.closing.wizard'].create(values)
        move = self.env['account.move'].browse(closing.action_close()['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.date, date(2025, 3, 31))
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0.0)
        self.assertEqual(move.line_ids.filtered(lambda line: line.account_id == payable).balance, -90.0)
        self.assertFalse(move.line_ids.filtered(lambda line: line.account_id == receivable))
        self.assertEqual(self.env.company.om_tax_payable_account_id, payable, 'proposed again next time')
        with self.assertRaises(UserError):
            self.env['account.tax.closing.wizard'].create(values).action_close()
        with self.assertRaises(UserError):
            self.env['account.tax.closing.wizard'].create(dict(values, date_from='2024-01-01', date_to='2024-01-31'))\
                .action_close()

    def _closing_values(self, date_from, date_to):
        if not getattr(self, '_closing_accounts', None):
            self._closing_accounts = self.env['account.account'].create([
                {'code': 'TAXPAY', 'name': 'Tax Payable', 'account_type': 'liability_current'},
                {'code': 'TAXREC', 'name': 'Tax Receivable', 'account_type': 'asset_current'},
            ])
        payable, receivable = self._closing_accounts
        return {'date_from': date_from, 'date_to': date_to, 'journal_id': self.company_data['default_journal_misc'].id,
                'payable_account_id': payable.id, 'receivable_account_id': receivable.id}

    def _close(self, date_from, date_to, company=None):
        wizard = self.env['account.tax.closing.wizard'].with_company(company or self.env.company).create(
            dict(self._closing_values(date_from, date_to), company_id=(company or self.env.company).id))
        move = self.env['account.move'].browse(wizard.action_close()['res_id'])
        move.action_post()
        return move

    def _owed(self, move):
        return -move.line_ids.filtered(lambda line: line.account_id == self._closing_accounts[0]).balance

    def _tax_accounts_balance(self, date_to):
        accounts = (self.tax_sale_a.invoice_repartition_line_ids | self.tax_sale_a.refund_repartition_line_ids)\
            .account_id
        return sum(self.env['account.move.line'].search([
            ('account_id', 'in', accounts.ids), ('parent_state', '=', 'posted'), ('date', '<=', date_to),
        ]).mapped('balance'))

    def test_a_locked_tax_period_is_closed_once(self):
        """ Once a tax period is closed and locked, a late invoice of that period goes to the next open one: its
        tax is closed there, once, and the closed period keeps the tax it was closed with. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._freeze = freeze_time('2025-04-15')
        self._freeze.start()
        self.addCleanup(self._freeze.stop)
        march = self._close('2025-03-01', '2025-03-31')
        self.assertEqual(self._owed(march), 150.0)
        self.env.company.tax_lock_date = '2025-03-31'

        late = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner_a.id, 'invoice_date': '2025-03-20',
            'invoice_line_ids': [Command.create({'name': 'late', 'price_unit': 200.0,
                                                 'tax_ids': [Command.set(self.tax_sale_a.ids)]})],
        })
        late.action_post()
        self.assertGreater(late.date, date(2025, 3, 31), 'the tax of a locked period does not change')
        with self.assertRaises(UserError):
            self._close('2025-03-01', '2025-03-31')
        april = self._close('2025-04-01', '2025-04-30')
        self.assertEqual(self._owed(april), 30.0)
        # every tax collected is closed, none twice
        self.assertAlmostEqual(self._tax_accounts_balance('2025-04-30'), 0.0)

    def test_the_tax_of_a_branch_is_counted_once(self):
        """ A branch posts with the taxes of its parent: the tax report of the parent counts the tax of the branch
        once, and the closings of the parent and of the branch close each tax line once. """
        branch = self.env['res.company'].create({'name': 'Tax Branch', 'parent_id': self.env.company.id,
                                                 'country_id': self.env.company.country_id.id})
        self.env.user.company_ids |= branch
        self.partner_a.with_company(branch).property_account_receivable_id = \
            self.company_data['default_account_receivable']
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        branch_invoice = self.env['account.move'].with_company(branch).create({
            'move_type': 'out_invoice', 'partner_id': self.partner_a.id,
            'invoice_date': '2025-03-12', 'date': '2025-03-12',
            'invoice_line_ids': [Command.create({'name': 'branch line', 'price_unit': 400.0,
                                                 'account_id': self.company_data['default_account_revenue'].id,
                                                 'tax_ids': [Command.set(self.tax_sale_a.ids)]})],
        })
        branch_invoice.action_post()
        self.assertEqual(branch_invoice.company_id, branch)

        self.env.flush_all()
        lines = self.env['report.accounting_pdf_reports.report_tax'].with_context(
            allowed_company_ids=[self.env.company.id, branch.id]).get_lines({
                'date_from': '2025-03-01', 'date_to': '2025-03-31', 'target_move': 'posted',
                'used_context': {'company_id': self.env.company.id},
            })
        sales = [(line['net'], line['tax']) for line in lines['sale']]
        self.assertEqual(sales, [(1400.0, 210.0)])

        closed = self._owed(self._close('2025-03-01', '2025-03-31'))
        closed += self._owed(self._close('2025-03-01', '2025-03-31', company=branch))
        self.assertAlmostEqual(closed, 210.0)
        self.assertAlmostEqual(self._tax_accounts_balance('2025-03-31'), 0.0)

    @unittest.skip("Known issue: a closed period is recognised by the reference of its entry, which is written in the "
                   "language of the user who closed it: a user in another language can close the same period again.")
    def test_a_period_is_closed_once_whatever_the_language(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env['ir.module.module']._load_module_terms(['accounting_pdf_reports'], ['fr_FR'])
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._close('2025-03-01', '2025-03-31')
        wizard = self.env['account.tax.closing.wizard'].with_context(lang='fr_FR').create(
            self._closing_values('2025-03-01', '2025-03-31'))
        with self.assertRaises(UserError):
            wizard.action_close()

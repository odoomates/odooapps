from datetime import date, timedelta
from unittest.mock import patch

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

    def _partially_deductible_tax(self, reverse_charge=False, cash_basis=False):
        tax = self.tax_purchase_a.copy({
            'name': 'Partially deductible tax 20%',
            'amount': 20.0,
        })
        values = {}
        for field_name in ('invoice_repartition_line_ids', 'refund_repartition_line_ids'):
            tax_line = tax[field_name].filtered(lambda line: line.repartition_type == 'tax')
            values[field_name] = [
                Command.update(tax_line.id, {'factor_percent': 80.0}),
                Command.create({'repartition_type': 'tax', 'factor_percent': 20.0, 'account_id': False}),
            ]
            if reverse_charge:
                values[field_name].append(Command.create({
                    'repartition_type': 'tax', 'factor_percent': -100.0,
                    'account_id': self.tax_sale_a[field_name].filtered(
                        lambda line: line.repartition_type == 'tax').account_id.id,
                }))
        if cash_basis:
            transition = self.env['account.account'].create({
                'name': 'Cash Basis Transition', 'code': 'TAXTRANS',
                'account_type': 'asset_current', 'reconcile': True,
            })
            self.env.company.tax_exigibility = True
            values.update(tax_exigibility='on_payment', cash_basis_transition_account_id=transition.id)
        tax.write(values)
        return tax

    def _assert_partial_closing(self, bill, expected):
        closing = self._close('2025-03-01', '2025-03-31')
        self.assertAlmostEqual(self._owed(closing), expected)
        self.assertFalse(closing.line_ids.filtered(
            lambda line: line.account_id == bill.invoice_line_ids.account_id))
        self.assertAlmostEqual(sum(closing.line_ids.mapped('balance')), 0.0)

    def test_partially_deductible_tax_closing(self):
        """ Non-deductible tax amounts must remain on the expense account. """
        tax = self._partially_deductible_tax()
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        bill = self._post('in_invoice', tax, 500.0)
        self.assertAlmostEqual(sum(bill.line_ids.filtered(
            lambda line: line.tax_line_id == tax
            and line.account_id == bill.invoice_line_ids.account_id).mapped('balance')), 20.0)
        self._assert_partial_closing(bill, 70.0)

    def test_partially_deductible_reverse_charge_closing(self):
        """ Only the deductible part of a reverse charge tax is cleared. """
        tax = self._partially_deductible_tax(reverse_charge=True)
        bill = self._post('in_invoice', tax, 1000.0)
        self.assertAlmostEqual(sum(bill.line_ids.filtered(
            lambda line: line.tax_line_id == tax
            and line.account_id == bill.invoice_line_ids.account_id).mapped('balance')), 40.0)
        self._assert_partial_closing(bill, 40.0)

    def test_partially_deductible_cash_basis_closing(self):
        """ Cash basis tax is cleared only after payment, excluding the non-deductible part. """
        tax = self._partially_deductible_tax(cash_basis=True)
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        bill = self._post('in_invoice', tax, 500.0)
        wizard = self.env['account.tax.closing.wizard'].create(
            self._closing_values('2025-03-01', '2025-03-31'))
        self.assertFalse(self.env['account.move.line'].search(
            wizard._get_closing_domain()).filtered(lambda line: line.tax_line_id == tax))
        self.assertAlmostEqual(bill.amount_total, 600.0)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids,
        ).create({
            'payment_date': '2025-03-20',
        })._create_payments()
        partials = bill.line_ids.matched_debit_ids
        self.assertTrue(partials, 'The supplier bill must be reconciled')
        caba_moves = self.env['account.move'].search([
            ('tax_cash_basis_rec_id', 'in', partials.ids),
        ])
        self.assertTrue(caba_moves, 'Payment must generate a cash basis entry')
        self.assertTrue(all(move.state == 'posted' for move in caba_moves))
        deductible_account = tax.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == 'tax' and line.factor_percent == 80.0
        ).account_id
        deductible_lines = caba_moves.line_ids.filtered(
            lambda line: line.tax_line_id == tax and line.account_id == deductible_account)
        self.assertAlmostEqual(sum(deductible_lines.mapped('balance')), 80.0)
        eligible_lines = self.env['account.move.line'].search(
            wizard._get_closing_domain()).filtered(lambda line: line.tax_line_id == tax)
        self.assertAlmostEqual(sum(eligible_lines.mapped('balance')), 80.0,
                               'Only the deductible cash basis tax must enter the closing')
        self._assert_partial_closing(bill, 70.0)

    def test_a_locked_tax_period_is_closed_once(self):
        """ Once a tax period is closed and locked, a late invoice of that period goes to the next open one: its
        tax is closed there, once, and the closed period keeps the tax it was closed with. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._freeze = freeze_time('2025-04-15')
        self._freeze.start()
        self.addCleanup(self._freeze.stop)
        march = self._close('2025-03-01', '2025-03-31')
        self.assertEqual(self._owed(march), 150.0)
        # closing the period locks its taxes
        self.assertEqual(self.env.company.tax_lock_date, date(2025, 3, 31))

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

        # the branch closes its own taxes, then the parent its own; the lock of the parent covers its branch
        closed = self._owed(self._close('2025-03-01', '2025-03-31', company=branch))
        closed += self._owed(self._close('2025-03-01', '2025-03-31'))
        self.assertAlmostEqual(closed, 210.0)
        self.assertAlmostEqual(self._tax_accounts_balance('2025-03-31'), 0.0)
        with self.assertRaisesRegex(UserError, 'Taxes are closed up to'):
            self._close('2025-03-01', '2025-03-31', company=branch)

    def test_a_period_is_closed_once_whatever_the_language(self):
        """ A closed period is known by the tax lock date, not by the words of its entry. """
        self.env['res.lang']._activate_lang('fr_FR')
        self.env['ir.module.module']._load_module_terms(['accounting_pdf_reports'], ['fr_FR'])
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._close('2025-03-01', '2025-03-31')
        wizard = self.env['account.tax.closing.wizard'].with_context(lang='fr_FR').create(
            self._closing_values('2025-03-01', '2025-03-31'))
        with self.assertRaises(UserError):
            wizard.action_close()

    def test_an_earlier_period_and_a_gap(self):
        """ A period inside the tax lock date set by hand is refused, with the way to reopen it; a period that
        leaves days between the lock date and its start is accepted, with a warning. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self.env.company.tax_lock_date = '2025-04-30'
        wizard = self.env['account.tax.closing.wizard'].create(self._closing_values('2025-03-01', '2025-03-31'))
        with self.assertRaisesRegex(UserError, 'Taxes are closed up to .* move the tax lock date back'):
            wizard.action_close()

        self.env.company.tax_lock_date = '2025-01-31'
        gap = self.env['account.tax.closing.wizard'].create(self._closing_values('2025-03-01', '2025-03-31'))
        self.assertTrue(gap.lock_warning)
        self._close('2025-03-01', '2025-03-31')
        self.assertEqual(self.env.company.tax_lock_date, date(2025, 3, 31))
        follows = self.env['account.tax.closing.wizard'].create(self._closing_values('2025-04-01', '2025-04-30'))
        self.assertFalse(follows.lock_warning)
        # closed by the closing itself: no hint about moving the lock date back
        with self.assertRaises(UserError) as error:
            self._close('2025-03-01', '2025-03-31')
        self.assertNotIn('move the tax lock date back', str(error.exception))

    def test_a_closed_period_takes_no_more_tax(self):
        """ Once closed, the taxes of the period cannot change: a taxed entry of the period is refused or moved out
        of it by Odoo. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._close('2025-03-01', '2025-03-31')
        entry = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.company_data['default_journal_misc'].id, 'date': '2025-03-15',
            'line_ids': [
                Command.create({'name': 'taxed', 'account_id': self.company_data['default_account_revenue'].id,
                                'balance': -100.0, 'tax_ids': [Command.set(self.tax_sale_a.ids)]}),
                Command.create({'name': 'cash', 'account_id': self.company_data['default_account_receivable'].id,
                                'partner_id': self.partner_a.id, 'balance': 115.0}),
            ],
        })
        try:
            entry.action_post()
        except UserError:
            self.assertEqual(entry.state, 'draft')
        else:
            self.assertGreater(entry.date, date(2025, 3, 31))
        # what the closing cleared stays cleared
        self.assertAlmostEqual(self._tax_accounts_balance('2025-03-31'), 0.0)

    def test_the_branches_close_their_taxes_first(self):
        """ The lock date of a company covers its branches: it closes its taxes once each branch with taxes on the
        period has closed its own; a branch without taxes does not hold it up. """
        country = self.env.company.country_id
        with_taxes, without_taxes = self.env['res.company'].create([
            {'name': 'Taxed Branch', 'parent_id': self.env.company.id, 'country_id': country.id},
            {'name': 'Quiet Branch', 'parent_id': self.env.company.id, 'country_id': country.id},
        ])
        self.env.user.company_ids |= with_taxes | without_taxes
        self.partner_a.with_company(with_taxes).property_account_receivable_id = \
            self.company_data['default_account_receivable']
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self.env['account.move'].with_company(with_taxes).create({
            'move_type': 'out_invoice', 'partner_id': self.partner_a.id,
            'invoice_date': '2025-03-12', 'date': '2025-03-12',
            'invoice_line_ids': [Command.create({'name': 'branch line', 'price_unit': 400.0,
                                                 'account_id': self.company_data['default_account_revenue'].id,
                                                 'tax_ids': [Command.set(self.tax_sale_a.ids)]})],
        }).action_post()

        self._closing_values('2025-03-01', '2025-03-31')  # the accounts of the closings, outside the savepoint
        with self.assertRaises(UserError) as error:
            self._close('2025-03-01', '2025-03-31')
        self.assertIn('Close the taxes of Taxed Branch for this period first.', str(error.exception))
        self.assertNotIn('Quiet Branch', str(error.exception))
        self.assertFalse(self.env.company.tax_lock_date)

        self.assertEqual(self._owed(self._close('2025-03-01', '2025-03-31', company=with_taxes)), 60.0)
        self.assertEqual(self._owed(self._close('2025-03-01', '2025-03-31')), 150.0)
        self.assertEqual(self.env.company.tax_lock_date, date(2025, 3, 31))

    def _invoice(self, move_type, tax, amount, day):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.partner_a.id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({'name': 'test line', 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        move.action_post()
        return move

    def _wizard(self, date_from, date_to, **values):
        return self.env['account.tax.closing.wizard'].create(dict(self._closing_values(date_from, date_to), **values))

    def _account_lines(self, move, account):
        return move.line_ids.filtered(lambda line: line.account_id == account).sorted('balance').mapped('balance')

    def test_closing_in_steps(self):
        """ The closing entry first, to review, the period still open; then the period is locked. """
        self._post('out_invoice', self.tax_sale_a, 1000.0)
        self._closing_values('2025-03-01', '2025-03-31')  # the accounts of the closings, outside the savepoint
        with self.assertRaises(UserError):
            self._wizard('2025-03-01', '2025-03-31', step='lock').action_close()
        move = self.env['account.move'].browse(self._wizard('2025-03-01', '2025-03-31', step='entry')
                                               .action_close()['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.om_tax_closing_date, date(2025, 3, 31))
        self.assertFalse(self.env.company.tax_lock_date, "the period stays open")
        # once created, the entry is not created again, whatever the step
        for step in ('entry', 'close'):
            with self.assertRaises(UserError):
                self._wizard('2025-03-01', '2025-03-31', step=step).action_close()
        # a draft closing entry could still be deleted: the period is locked once it is posted
        with self.assertRaises(UserError):
            self._wizard('2025-03-01', '2025-03-31', step='lock').action_close()
        move.action_post()
        defaults = self.env['account.tax.closing.wizard'].with_context(
            default_date_from='2025-03-01', default_date_to='2025-03-31').default_get(['step', 'date_to'])
        self.assertEqual(defaults['step'], 'lock', "the entry posted, the wizard proposes to lock the period")
        self._wizard('2025-03-01', '2025-03-31', step='lock').action_close()
        self.assertEqual(self.env.company.tax_lock_date, date(2025, 3, 31))
        self.assertEqual(self._owed(move), 150.0)
        # the closing entry of a locked period stays
        for action in (move.button_draft, move.button_cancel, move.unlink):
            with self.assertRaises(UserError):
                action()

    def test_tax_credit_carried_forward_once(self):
        """ March leaves a credit of 150; April owes 60 and takes the credit: 90 still to recover, which May
        takes in turn: each credit is carried once. """
        self._invoice('in_invoice', self.tax_purchase_a, 1000.0, '2025-03-10')
        march = self._close('2025-03-01', '2025-03-31')
        payable, receivable = self._closing_accounts
        self.assertEqual(self._account_lines(march, receivable), [150.0])
        self._invoice('out_invoice', self.tax_sale_a, 400.0, '2025-04-10')
        april = self.env['account.move'].browse(
            self._wizard('2025-04-01', '2025-04-30', carry_credit=True).action_close()['res_id'])
        self.assertEqual(self._account_lines(april, receivable), [-150.0, 90.0])
        self.assertFalse(self._account_lines(april, payable))
        self.assertTrue(self.env.company.om_tax_carry_credit, 'proposed again next time')
        self._invoice('out_invoice', self.tax_sale_a, 1000.0, '2025-05-10')
        # the April entry is still a draft: its credit would be counted twice
        with self.assertRaises(UserError):
            self._wizard('2025-05-01', '2025-05-31').action_close()
        april.action_post()
        may = self._close('2025-05-01', '2025-05-31')
        self.assertEqual(self._account_lines(may, receivable), [-90.0])
        self.assertEqual(self._owed(may), 60.0)

    def test_tax_credit_asked_for_refund_not_carried(self):
        self.env.company.om_tax_carry_credit = True
        self._invoice('in_invoice', self.tax_purchase_a, 1000.0, '2025-03-10')
        self._close('2025-03-01', '2025-03-31')
        payable, receivable = self._closing_accounts
        refund_asked = self.env['account.account'].create({
            'code': 'TAXREF', 'name': 'Tax Refund Asked', 'account_type': 'asset_current'})
        request = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2025-04-05', 'journal_id': self.company_data['default_journal_misc'].id,
            'line_ids': [Command.create({'name': 'refund asked', 'account_id': refund_asked.id, 'balance': 100.0}),
                         Command.create({'name': 'refund asked', 'account_id': receivable.id, 'balance': -100.0})],
        })
        request.action_post()
        self._invoice('out_invoice', self.tax_sale_a, 400.0, '2025-04-10')
        april = self._close('2025-04-01', '2025-04-30')
        self.assertEqual(self._account_lines(april, receivable), [-50.0])
        self.assertEqual(self._owed(april), 10.0)

    def test_separate_ledger_not_closed(self):
        """ The tax of a separate ledger stays out of the closing and of the credit carried forward. """
        self.env.company.om_tax_carry_credit = True
        ledger = self.env['account.journal.group'].create({'name': 'Tax adjustments'})
        self._invoice('in_invoice', self.tax_purchase_a, 1000.0, '2025-03-10')
        journal = self.company_data['default_journal_purchase'].copy({'journal_group_id': ledger.id})
        bill = self._invoice('in_invoice', self.tax_purchase_a, 600.0, '2025-03-10').copy({
            'journal_id': journal.id, 'invoice_date': '2025-03-10', 'date': '2025-03-10'})
        bill.action_post()
        march = self._close('2025-03-01', '2025-03-31')
        receivable = self._closing_accounts[1]
        self.assertEqual(self._account_lines(march, receivable), [240.0], 'the bills of the statutory journals')
        adjustment = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2025-04-05',
            'journal_id': self.company_data['default_journal_misc'].copy({'journal_group_id': ledger.id}).id,
            'line_ids': [Command.create({'name': 'x', 'account_id': receivable.id, 'balance': 70.0}),
                         Command.create({'name': 'x', 'account_id': self._closing_accounts[0].id, 'balance': -70.0})],
        })
        adjustment.action_post()
        self._invoice('out_invoice', self.tax_sale_a, 2000.0, '2025-04-10')
        april = self._close('2025-04-01', '2025-04-30')
        self.assertEqual(self._account_lines(april, receivable), [-240.0])
        self.assertEqual(self._owed(april), 60.0)

    def test_tax_due_rounded(self):
        gain, loss = self.env['account.account'].create([
            {'code': 'TAXGAIN', 'name': 'Tax Rounding Gain', 'account_type': 'income_other'},
            {'code': 'TAXLOSS', 'name': 'Tax Rounding Loss', 'account_type': 'expense'},
        ])
        rounding = {'rounding': 1.0, 'rounding_gain_account_id': gain.id, 'rounding_loss_account_id': loss.id}
        self._invoice('out_invoice', self.tax_sale_a, 1003.0, '2025-03-10')
        march = self.env['account.move'].browse(
            self._wizard('2025-03-01', '2025-03-31', **rounding).action_close()['res_id'])
        self.assertEqual(self._owed(march), 150.0)
        self.assertEqual(self._account_lines(march, gain), [-0.45])
        self.assertAlmostEqual(sum(march.line_ids.mapped('balance')), 0.0)
        march.action_post()
        self._invoice('out_invoice', self.tax_sale_a, 1006.0, '2025-04-10')
        april = self.env['account.move'].browse(
            self._wizard('2025-04-01', '2025-04-30', **rounding).action_close()['res_id'])
        self.assertEqual(self._owed(april), 151.0)
        self.assertEqual(self._account_lines(april, loss), [0.1])
        # without the rounding accounts the tax due is not rounded silently
        self._invoice('out_invoice', self.tax_sale_a, 1003.0, '2025-05-10')
        with self.assertRaises(UserError):
            self._wizard('2025-05-01', '2025-05-31', rounding=1.0, rounding_gain_account_id=False,
                         rounding_loss_account_id=False).action_close()


@tagged('post_install', '-at_install')
class TestSettingsPrefill(AccountTestInvoicingCommon):
    """ A localization fills the empty settings of the companies from their chart of accounts """

    def _prefill_codes(self, codes):
        def values(company):
            return {name: company._om_prefill_account(code) for name, code in codes.items()}
        return patch.object(type(self.env['res.company']), '_om_prefill_values', values)

    def test_empty_settings_filled_never_overwritten(self):
        company = self.env.company
        payable = self.company_data['default_account_payable']
        chosen = self.company_data['default_account_receivable']
        company.om_tax_receivable_account_id = chosen
        codes = {'om_tax_payable_account_id': payable.code, 'om_tax_receivable_account_id': payable.code,
                 'om_tax_rounding_gain_account_id': 'NO-SUCH-CODE', 'not_a_field': payable.code}
        with self._prefill_codes(codes):
            company._om_prefill_settings()
        self.assertEqual(company.om_tax_payable_account_id, payable)
        self.assertEqual(company.om_tax_receivable_account_id, chosen, "a value the user set stays")
        self.assertFalse(company.om_tax_rounding_gain_account_id, "no account is created")

    def test_companies_created_later(self):
        code = self.company_data['default_account_payable'].code
        with self._prefill_codes({'om_tax_payable_account_id': code}):
            other = self.setup_other_company(name='Later Company')
        company = other['company']
        self.assertEqual(company.om_tax_payable_account_id, company._om_prefill_account(code))
        self.assertEqual(company.om_tax_payable_account_id.company_ids, company, "its own account")

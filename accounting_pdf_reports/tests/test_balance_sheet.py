import importlib.util
from pathlib import Path

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBalanceSheet(AccountTestInvoicingCommon):
    """ What the Balance Sheet of this module reports.

    The tree is:

        Balance Sheet
        |-- Assets
        `-- Liabilities and Equity        (a sum)
            |-- Liabilities               (payable, credit card, liabilities)
            `-- Equity                    (a sum)
                |-- Capital and Reserves  (equity)
                |-- Previous Years Unallocated Earnings
                `-- Current Year Unallocated Earnings

    The liabilities and the equity have credit balances: their sign is reversed, so both
    sides print positive and face each other.
    """

    def _balance_sheet(self, date_to):
        report = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        balances = self.env['report.accounting_pdf_reports.report_financial'].with_context(
            date_from=False, date_to=date_to, state='posted', strict_range=False,
            company_id=self.env.company.id,
        )._compute_report_balance(report.children_ids)
        return {line.name: balances[line.id]['balance'] for line in report.children_ids}

    def _lines(self, date_to=False):
        """ :return: the report lines as they are printed, the sign of each one applied """
        report = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        return self.env['report.accounting_pdf_reports.report_financial'].get_account_lines({
            'account_report_id': (report.id, report.name),
            'used_context': {'date_from': False, 'date_to': date_to, 'state': 'posted',
                             'strict_range': False, 'company_id': self.env.company.id},
            'enable_filter': False,
            'debit_credit': False,
        })

    def _entry(self, date, debit_account, credit_account, amount):
        return self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': date,
            'line_ids': [
                (0, 0, {'name': 'entry', 'balance': amount, 'account_id': debit_account.id}),
                (0, 0, {'name': 'entry', 'balance': -amount, 'account_id': credit_account.id}),
            ],
        }).action_post()

    # -------------------------------------------------------------------------
    # It balances
    # -------------------------------------------------------------------------

    def test_other_expenses_are_in_the_profit_and_loss(self):
        """ The profit of the Profit and Loss is the one of the Balance Sheet """
        other = self.env['account.account'].create({
            'code': 'OTHEXP', 'name': 'Loss on Disposal', 'account_type': 'expense_other',
        })
        self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2025-06-01',
            'line_ids': [
                (0, 0, {'name': 'loss', 'balance': 300.0, 'account_id': other.id}),
                (0, 0, {'name': 'loss', 'balance': -300.0,
                        'account_id': self.company_data['default_account_assets'].id}),
            ],
        }).action_post()
        profit_and_loss = self.env.ref('accounting_pdf_reports.account_financial_report_profitandloss0')
        balances = self.env['report.accounting_pdf_reports.report_financial'].with_context(
            date_from='2025-01-01', date_to='2025-12-31', state='posted', strict_range=True,
            company_id=self.env.company.id,
        )._compute_report_balance(profit_and_loss)
        self.assertAlmostEqual(balances[profit_and_loss.id]['balance'], 300.0)

    def test_migration_adds_the_other_expenses_type(self):
        """ To the sections of the customer adding up the expenses, not to a report that counts it already """
        account = self.env['account.account'].create({
            'code': 'OTHEXP', 'name': 'Loss on Disposal', 'account_type': 'expense_other',
        })
        Report = self.env['account.financial.report']
        expenses = self.env.ref('accounting_pdf_reports.data_account_type_expenses')
        other = self.env.ref('accounting_pdf_reports.data_account_type_other_expenses')

        def section(name):
            root = Report.create({'name': name, 'type': 'sum'})
            return Report.create({'name': name, 'type': 'account_type', 'parent_id': root.id,
                                  'account_type_ids': [(6, 0, expenses.ids)]})

        own, counted = section('Own'), section('Counted')
        Report.create({'name': 'Listed', 'type': 'accounts', 'parent_id': counted.parent_id.id,
                       'account_ids': [(6, 0, account.ids)]})
        path = Path(__file__).parent.parent / 'migrations' / '1.3.15' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('accounting_pdf_reports_post_migrate', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for _run in range(2):  # idempotent
            module.migrate(self.env.cr, '1.3.14')
            self.assertEqual(own.account_type_ids, expenses | other)
            self.assertEqual(counted.account_type_ids, expenses)

    def test_balance_sheet_balances_with_current_year_earnings_postings(self):
        self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-06-01', taxes=[], post=True)
        retained_earnings = self.env['account.account'].create({
            'code': 'RETEARN', 'name': 'Retained Earnings', 'account_type': 'equity',
        })
        # e.g. the transfer of the earnings of 2025, or an opening balance difference
        self._entry('2026-01-01', self.env.company.get_unaffected_earnings_account(),
                    retained_earnings, 1000.0)

        for date_to in ('2025-12-31', '2026-12-31'):
            with self.subTest(date_to=date_to):
                lines = self._balance_sheet(date_to)
                self.assertAlmostEqual(sum(lines.values()), 0.0)
                self.assertAlmostEqual(lines['Assets'], 1000.0)

    def test_a_credit_card_balances(self):
        """ A credit card is money owed: without it on the other side the report does not balance. """
        credit_card = self.env['account.account'].create({
            'code': 'CCARD', 'name': 'Company Card', 'account_type': 'liability_credit_card',
        })
        expense = self.env['account.account'].create({
            'code': 'CCEXP', 'name': 'Card Expense', 'account_type': 'expense',
        })
        self._entry('2025-06-01', expense, credit_card, 250.0)

        self.assertAlmostEqual(sum(self._balance_sheet('2025-12-31').values()), 0.0)

    def test_prepayments_are_assets(self):
        prepayments = self.env['account.account'].create({
            'code': 'PREPAID', 'name': 'Prepaid Rent', 'account_type': 'asset_prepayments',
        })
        self._entry('2025-06-01', prepayments, self.company_data['default_account_payable'], 600.0)

        lines = self._balance_sheet('2025-12-31')
        self.assertAlmostEqual(lines['Assets'], 600.0)
        self.assertAlmostEqual(sum(lines.values()), 0.0)

    # -------------------------------------------------------------------------
    # How it reads
    # -------------------------------------------------------------------------

    def test_the_two_sides_face_each_other(self):
        """ The assets and the liabilities and equity both print positive, and are equal. """
        self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-06-01', taxes=[], post=True)

        printed = [(line['name'], line['level'], line['balance'])
                   for line in self._lines('2025-12-31') if line['type'] == 'report']
        sides = {name: balance for name, level, balance in printed if level == 1}

        self.assertAlmostEqual(sides['Assets'], 1000.0)
        self.assertAlmostEqual(sides['Liabilities and Equity'], 1000.0)
        self.assertAlmostEqual(sides['Assets'], sides['Liabilities and Equity'])
        by_name = dict(((n, l), b) for n, l, b in printed)
        self.assertAlmostEqual(by_name[('Equity', 2)], 1000.0, msg='the profit of the period sits on the side of the owners')
        self.assertAlmostEqual(by_name[('Current Year Unallocated Earnings', 3)], 1000.0)
        self.assertAlmostEqual(by_name[('Previous Years Unallocated Earnings', 3)], 0.0)
        self.assertAlmostEqual(by_name[('Capital and Reserves', 3)], 0.0)

    def test_the_lines_carry_their_level(self):
        """ The sections are indented by their depth in the report, and printed in order. """
        levels = [(line['name'], line['level'])
                  for line in self._lines() if line['type'] == 'report']

        self.assertEqual(levels, [
            ('Balance Sheet', 0),
            ('Assets', 1),
            ('Liabilities and Equity', 1),
            ('Liabilities', 2),
            ('Equity', 2),
            ('Capital and Reserves', 3),
            ('Previous Years Unallocated Earnings', 3),
            ('Current Year Unallocated Earnings', 3),
        ])

        self.env.ref('accounting_pdf_reports.account_financial_report_liability0').style_overwrite = '1'
        promoted = [line['level'] for line in self._lines()
                    if line['name'] == 'Liabilities' and line['type'] == 'report']
        self.assertEqual(promoted, [1], 'a style chosen on the line wins over its depth')

    def test_the_two_sides_are_numbered(self):
        """ The assets print above the liabilities and equity, whatever order the database returns them in. """
        root = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')

        self.assertEqual(root.children_ids.sorted('sequence').mapped('name'), ['Assets', 'Liabilities and Equity'])

    # -------------------------------------------------------------------------
    # What the tree counts, and where
    # -------------------------------------------------------------------------

    def test_nothing_is_counted_on_both_sides(self):
        """ An account type on both sides would be added twice and the report would still
        balance, which is why it is worth a test of its own. """
        assets = self.env.ref('accounting_pdf_reports.account_financial_report_assets0')
        liabilities = self.env.ref('accounting_pdf_reports.account_financial_report_liability0')

        overlap = set(assets.account_type_ids.mapped('type')) & set(liabilities.account_type_ids.mapped('type'))

        self.assertFalse(overlap, 'an account type belongs to one side of the balance sheet')

    def test_the_equity_is_not_among_the_liabilities(self):
        """ The equity accounts are in the Capital and Reserves, the unaffected earnings account in the
        earnings, with the income and the expense: neither is counted among the liabilities. """
        liabilities = self.env.ref('accounting_pdf_reports.account_financial_report_liability0')
        capital = self.env.ref('accounting_pdf_reports.account_financial_report_equity_accounts0')

        liability_types = set(liabilities.account_type_ids.mapped('type'))
        equity_types = set(capital.account_type_ids.mapped('type'))

        self.assertEqual(equity_types, {'equity'},
                         'the unaffected earnings account is in the earnings, with the income and the expense')
        self.assertFalse(equity_types & liability_types, 'nothing is counted on both sides')
        self.assertNotIn('equity_unaffected', liability_types)
        self.assertIn('liability_credit_card', liability_types,
                      'a credit card is money owed: without it the balance sheet does not balance')
        equity = [line.name for line in self.env.ref('accounting_pdf_reports.account_financial_report_equity0')
                  .children_ids.sorted('sequence')]
        self.assertEqual(equity, ['Capital and Reserves', 'Previous Years Unallocated Earnings',
                                  'Current Year Unallocated Earnings'],
                         'the profit not allocated yet belongs to the owners')

    def test_the_sections_keep_their_order(self):
        """ The sections without a sequence print in the order they were created (Assets before the
        liabilities, Income before Expense), not in the order the database happens to return them. """
        for xmlid in ('accounting_pdf_reports.account_financial_report_balancesheet0',
                      'accounting_pdf_reports.account_financial_report_profitandloss0'):
            report = self.env.ref(xmlid)
            sections = report.children_ids.sorted(lambda section: (section.sequence, section.id))
            # an update writes the row anew at the end of the table, where a scan finds it last
            # (the ORM skips a write of the same value: the update is made in SQL)
            self.env.cr.execute("UPDATE account_financial_report SET name = name WHERE id = %s", [sections[0].id])
            printed = report._get_children_by_order().filtered(lambda line: line.parent_id == report)
            # the ids, in order: two recordsets compare equal whatever their order
            self.assertEqual(printed.ids, sections.ids, xmlid)

    def test_a_section_cannot_depend_on_itself(self):
        """ A loop in the sections would make the report recurse forever """
        balance_sheet = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        assets = self.env.ref('accounting_pdf_reports.account_financial_report_assets0')
        with self.assertRaises(ValidationError):
            balance_sheet.parent_id = assets
        with self.assertRaises(ValidationError):
            assets.write({'type': 'account_report', 'account_report_id': balance_sheet.id})
        value = self.env['account.financial.report'].create({
            'name': 'Value', 'type': 'account_report', 'account_report_id': assets.id})
        with self.assertRaises(ValidationError):
            value.account_report_id = value
        # a View that sums a Report Value of itself
        view = self.env['account.financial.report'].create({'name': 'View', 'type': 'sum'})
        with self.assertRaises(ValidationError):
            value.write({'parent_id': view.id, 'account_report_id': view.id})
        # what the standard reports do stays allowed
        value.write({'parent_id': view.id, 'account_report_id': balance_sheet.id})

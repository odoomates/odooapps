import importlib.util
from pathlib import Path

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.accounting_pdf_reports.report.report_cash_flow import TYPE_FLOWS


@tagged('post_install', '-at_install')
class TestBalanceSheet(AccountTestInvoicingCommon):

    def _balance_sheet(self, date_to):
        report = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        balances = self.env['report.accounting_pdf_reports.report_financial'].with_context(
            date_from=False, date_to=date_to, state='posted', strict_range=False,
            company_id=self.env.company.id,
        )._compute_report_balance(report.children_ids)
        return {line.name: balances[line.id]['balance'] for line in report.children_ids}

    def _printed(self, date_to):
        """ :return: {name: amount} as the report prints them, the sign of each line applied """
        report = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        lines = self.env['report.accounting_pdf_reports.report_financial'].with_context(
            date_from=False, date_to=date_to, state='posted', strict_range=False,
            company_id=self.env.company.id,
        ).get_account_lines({
            'account_report_id': (report.id, report.name),
            'used_context': {'date_from': False, 'date_to': date_to, 'state': 'posted',
                             'strict_range': False, 'company_id': self.env.company.id},
            'enable_filter': False,
            'debit_credit': False,
        })
        return {line['name']: line['balance'] for line in lines if line.get('type') == 'report'}

    def test_balance_sheet_balances_with_current_year_earnings_postings(self):
        self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-06-01', taxes=[], post=True)
        retained_earnings = self.env['account.account'].create({
            'code': 'RETEARN', 'name': 'Retained Earnings', 'account_type': 'equity',
        })
        # e.g. the transfer of the earnings of 2025, or an opening balance difference
        self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2026-01-01',
            'line_ids': [
                (0, 0, {'name': 'transfer', 'balance': 1000.0,
                        'account_id': self.env.company.get_unaffected_earnings_account().id}),
                (0, 0, {'name': 'transfer', 'balance': -1000.0, 'account_id': retained_earnings.id}),
            ],
        }).action_post()

        for date_to in ('2025-12-31', '2026-12-31'):
            with self.subTest(date_to=date_to):
                lines = self._balance_sheet(date_to)
                self.assertAlmostEqual(sum(lines.values()), 0.0)
                self.assertAlmostEqual(lines['Assets'], 1000.0)

    def _post_retained_earnings(self):
        retained_earnings = self.env['account.account'].create({
            'code': 'RETACC', 'name': 'Accumulated Retained Earnings', 'account_type': 'equity_retained',
        })
        self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2025-06-01',
            'line_ids': [
                (0, 0, {'name': 'opening', 'balance': 1000.0,
                        'account_id': self.company_data['default_account_assets'].id}),
                (0, 0, {'name': 'opening', 'balance': -1000.0, 'account_id': retained_earnings.id}),
            ],
        }).action_post()
        return retained_earnings

    def test_retained_earnings_type_is_in_the_equity(self):
        self._post_retained_earnings()
        self.assertAlmostEqual(sum(self._balance_sheet('2025-12-31').values()), 0.0)
        self.assertAlmostEqual(self._printed('2025-12-31')['Capital and Reserves'], 1000.0)

    def test_migration_adds_the_retained_earnings_type(self):
        """ To the sections of the customer adding up the equity, not to a report that counts it already """
        account = self._post_retained_earnings()
        Report = self.env['account.financial.report']
        equity = self.env.ref('accounting_pdf_reports.data_account_type_equity')
        retained = self.env.ref('accounting_pdf_reports.data_account_type_retained_earnings')

        def section(name):
            root = Report.create({'name': name, 'type': 'sum'})
            return Report.create({'name': name, 'type': 'account_type', 'parent_id': root.id,
                                  'account_type_ids': [(6, 0, equity.ids)]})

        own, counted = section('Own'), section('Counted')
        Report.create({'name': 'Listed', 'type': 'accounts', 'parent_id': counted.parent_id.id,
                       'account_ids': [(6, 0, account.ids)]})
        path = Path(__file__).parent.parent / 'migrations' / '2.2.22' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('accounting_pdf_reports_post_migrate', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for _run in range(2):  # idempotent
            module.migrate(self.env.cr, '2.2.21')
            self.assertEqual(own.account_type_ids, equity | retained)
            self.assertEqual(counted.account_type_ids, equity)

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

    def test_every_account_type_of_odoo_is_in_the_reports(self):
        """ Fails when Odoo adds an account type: give it a record, a section and a cash flow line """
        types = set(self.env['account.account']._fields['account_type'].get_values(self.env))
        earnings = {account_type for account_type in types if account_type.startswith(('income', 'expense'))}

        def section_types(name):
            sections = self.env.ref(f'accounting_pdf_reports.{name}')._get_children_by_order()
            return [account_type for section in sections.filtered(lambda s: s.type == 'account_type')
                    for account_type in section.account_type_ids.mapped('type')]

        self.assertEqual(set(self.env['account.account.type'].search([]).mapped('type')), types)
        self.assertCountEqual(section_types('account_financial_report_profitandloss0'), earnings)
        # the income, the expense and the unaffected earnings are in the unallocated earnings
        self.assertCountEqual(section_types('account_financial_report_balancesheet0'),
                              types - earnings - {'equity_unaffected', 'off_balance'})
        self.assertEqual(set(TYPE_FLOWS), types - {'asset_cash', 'off_balance'})

    def test_each_account_type_is_on_its_side(self):
        equity_types = self.env.ref('accounting_pdf_reports.account_financial_report_equity_accounts0')\
            .account_type_ids.mapped('type')
        liability_types = self.env.ref('accounting_pdf_reports.account_financial_report_liability0')\
            .account_type_ids.mapped('type')
        self.assertEqual(set(equity_types), {'equity', 'equity_retained'},
                         'the unaffected earnings account is in the earnings, with the income and the expense')
        self.assertFalse(set(equity_types) & set(liability_types), 'nothing is counted on both sides')
        self.assertIn('liability_credit_card', liability_types,
                      'a credit card is money owed: without it the balance sheet does not balance')

        # prepayments are assets
        prepayments = self.env['account.account'].create({
            'code': 'PREPAID', 'name': 'Prepaid Rent', 'account_type': 'asset_prepayments',
        })
        self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2025-06-01',
            'line_ids': [
                (0, 0, {'name': 'rent', 'balance': 600.0, 'account_id': prepayments.id}),
                (0, 0, {'name': 'rent', 'balance': -600.0,
                        'account_id': self.company_data['default_account_payable'].id}),
            ],
        }).action_post()
        lines = self._balance_sheet('2025-12-31')
        self.assertAlmostEqual(lines['Assets'], 600.0)
        self.assertAlmostEqual(sum(lines.values()), 0.0)

    def test_what_is_owed_prints_positive(self):
        """ A balance sheet is read with the liabilities and the equity positive, facing the assets. """
        self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-06-01', taxes=[], post=True)
        printed = self._printed('2025-12-31')
        self.assertGreater(printed['Assets'], 0.0)
        self.assertGreater(printed['Liabilities and Equity'], 0.0,
                           'what the company owes and what belongs to its owners, printed positive')
        self.assertAlmostEqual(printed['Assets'], printed['Liabilities and Equity'],
                               msg='the two sides of the balance sheet face each other')
        self.assertAlmostEqual(printed['Equity'], 1000.0, msg='the profit of the period is in the equity')
        self.assertAlmostEqual(printed['Current Year Unallocated Earnings'], 1000.0)
        self.assertAlmostEqual(printed['Previous Years Unallocated Earnings'], 0.0)
        self.assertAlmostEqual(printed['Capital and Reserves'], 0.0)

    def test_a_credit_card_balances(self):
        """ The credit card accounts belong to the liabilities: the report balances with one in use. """
        credit_card = self.env['account.account'].create({
            'code': 'CCARD', 'name': 'Company Card', 'account_type': 'liability_credit_card',
        })
        expense = self.env['account.account'].create({
            'code': 'CCEXP', 'name': 'Card Expense', 'account_type': 'expense',
        })
        self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2025-06-01',
            'line_ids': [
                (0, 0, {'name': 'card', 'balance': 250.0, 'account_id': expense.id}),
                (0, 0, {'name': 'card', 'balance': -250.0, 'account_id': credit_card.id}),
            ],
        }).action_post()
        lines = self._balance_sheet('2025-12-31')
        self.assertAlmostEqual(sum(lines.values()), 0.0)

    def test_the_lines_carry_their_level(self):
        """ The sections are indented by their depth in the report, the title of the report is not printed. """
        report = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0')
        lines = self.env['report.accounting_pdf_reports.report_financial'].get_account_lines({
            'account_report_id': (report.id, report.name),
            'used_context': {'state': 'posted', 'company_id': self.env.company.id},
            'enable_filter': False,
            'debit_credit': False,
        })
        levels = {line['name']: line['level'] for line in lines if line['type'] == 'report'}
        self.assertEqual(levels, {
            'Balance Sheet': 0,
            'Assets': 1,
            'Liabilities and Equity': 1,
            'Liabilities': 2,
            'Equity': 2,
            'Capital and Reserves': 3,
            'Previous Years Unallocated Earnings': 3,
            'Current Year Unallocated Earnings': 3,
        })
        self.env.ref('accounting_pdf_reports.account_financial_report_equity0').style_overwrite = '1'
        lines = self.env['report.accounting_pdf_reports.report_financial'].get_account_lines({
            'account_report_id': (report.id, report.name),
            'used_context': {'state': 'posted', 'company_id': self.env.company.id},
            'enable_filter': False,
            'debit_credit': False,
        })
        self.assertEqual(next(line['level'] for line in lines if line['name'] == 'Equity'), 1,
                         'a style chosen on the line wins over its depth')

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

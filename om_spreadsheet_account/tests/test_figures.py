from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestFigures(AccountTestInvoicingCommon):
    """ The server side of the OM.ACCOUNT.FIGURE and OM.ACCOUNT.TOP formulas of the finance dashboards. """

    def _fetch(self, date_from, date_to, *figures, filters=None):
        results = self.env['account.move.line'].om_spreadsheet_fetch_figures([
            {'figure': figure, 'date_from': date_from, 'date_to': date_to, 'filters': filters or []}
            for figure in figures
        ])
        return [result['value'] for result in results]

    def _entry(self, date, *lines):
        move = self.env['account.move'].create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': date,
            'line_ids': [Command.create({'account_id': account.id, 'balance': balance}) for account, balance in lines],
        })
        move.action_post()
        return move

    def test_cash_flow_split(self):
        """ The operating, investing and financing figures add up to the change of the cash. """
        bank = self.company_data['default_journal_bank'].default_account_id
        assets, loan, depreciation = self.env['account.account'].create([
            {'name': name, 'code': code, 'account_type': account_type} for name, code, account_type in (
                ('Machines', 'OMF001', 'asset_fixed'), ('Loan', 'OMF002', 'liability_non_current'),
                ('Wear', 'OMF003', 'expense_depreciation'))])
        self._entry('2025-01-10', (bank, 5000.0), (loan, -5000.0))
        self._entry('2025-02-10', (assets, 1200.0), (bank, -1200.0))
        self._entry('2025-02-28', (depreciation, 100.0), (assets, -100.0))
        self._entry('2025-02-28', (self.company_data['default_account_expense'], 300.0), (bank, -300.0))
        figures = ('cash_in', 'cash_out', 'operating', 'investing', 'financing')
        self.assertEqual(self._fetch('2025-01-01', '2025-02-28', *figures), [5000.0, 1500.0, -300.0, -1200.0, 5000.0])
        self.assertEqual(self._fetch('2025-02-01', '2025-02-28', *figures), [0.0, 1500.0, -300.0, -1200.0, 0.0])
        self.assertEqual(self._fetch(False, '2025-01-31', 'cash'), [5000.0])

    def test_tables_open_their_items(self):
        """ The rows add up to the figure, and a row opens the items it adds up, credit notes included. """
        for move_type, partner, amount in (
            ('out_invoice', self.partner_a, 1000.0), ('out_refund', self.partner_a, 200.0),
            ('out_invoice', self.partner_b, 500.0), ('in_invoice', self.partner_b, 300.0),
        ):
            self.init_invoice(move_type, partner=partner, amounts=[amount], taxes=[self.tax_sale_a]
                              if move_type.startswith('out') else [], invoice_date='2025-03-10', post=True)
        self.assertEqual(
            self._fetch('2025-01-01', '2025-12-31', 'revenue', 'invoices', 'invoiced_revenue', 'credited_revenue'),
            [1300.0, 2.0, 1500.0, 200.0])
        self.assertEqual(
            self._fetch('2025-01-01', '2025-12-31', 'revenue', filters=[['partner_id', '=', self.partner_b.id]]),
            [500.0])
        args = {
            'date_from': '2025-01-01', 'date_to': '2025-12-31', 'compare_from': '2024-01-01',
            'compare_to': '2024-12-31',
        }
        lines = self.env['account.move.line']
        customers, categories, taxes, limited = (result['rows'] for result in lines.om_spreadsheet_fetch_top([
            {'figure': 'revenue', 'group_by': 'partner', 'limit': 10, **args},
            {'figure': 'revenue', 'group_by': 'category', 'limit': 10, **args},
            {'figure': 'output_tax', 'group_by': 'tax', 'limit': 10, **args},
            {'figure': 'revenue', 'group_by': 'partner', 'limit': 1, **args},
        ]))
        self.assertEqual([row['value'] for row in customers], [800.0, 500.0])
        self.assertEqual([row['value'] for row in taxes], [195.0])
        self.assertEqual([row['value'] for row in limited], [800.0, 500.0], 'the last row has the others')
        self.assertFalse(limited[-1]['domain'])
        for figure, rows in (('revenue', customers), ('revenue', categories), ('output_tax', taxes)):
            for row in rows:
                items = lines.search([('om_spreadsheet_figure', '=', figure), *row['domain']])
                self.assertAlmostEqual(-sum(items.mapped('balance')), row['value'])

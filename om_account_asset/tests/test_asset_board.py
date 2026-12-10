from datetime import date

from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestAssetBoard(AccountTestInvoicingCommon):
    """ The depreciation board: what it spreads must add up to the value of the asset, in the right years. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Equipment',
            'type': 'purchase',
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': Account.create({
                'code': 'BOARD1', 'name': 'Equipment', 'account_type': 'asset_fixed'}).id,
            'account_depreciation_id': Account.create({
                'code': 'BOARD2', 'name': 'Accumulated Depreciation', 'account_type': 'asset_fixed'}).id,
            'account_depreciation_expense_id': Account.create({
                'code': 'BOARD3', 'name': 'Depreciation Expense', 'account_type': 'expense'}).id,
            'method_number': 12,
            'method_period': 1,
        })

    def test_monthly_degressive_board_follows_the_fiscal_year(self):
        """ The factor applies to the value left at the start of each fiscal year of the company, not of each
        calendar year nor of each year of the asset: a year closing on 31 March gets its share and no more. """
        self.env.company.write({'fiscalyear_last_day': 31, 'fiscalyear_last_month': '3'})
        asset = self.env['account.asset.asset'].create({
            'name': 'Machine',
            'category_id': self.category.id,
            'value': 1200.0,
            'date': date(2025, 1, 1),
            'method': 'degressive',
            'method_progress_factor': 0.4,
            'method_time': 'number',
            'method_number': 60,
            'method_period': 1,
            'date_first_depreciation': 'last_day_period',
            'degressive_year': 'fiscal',
        })
        asset.compute_depreciation_board()
        board = asset.depreciation_line_ids.sorted(lambda line: (line.depreciation_date, line.id))
        amounts = board.mapped('amount')
        # January to March 2025 close the fiscal year 2024-2025: 1200 x 40% for 3 months
        self.assertEqual(amounts[:3], [40.0] * 3)
        # April 2025 to March 2026: 40% of the 1080 left on 1 April, spread over twelve months
        self.assertEqual(amounts[3:15], [36.0] * 12)
        # then 40% of the 648 left on 1 April 2026
        self.assertEqual(amounts[15:27], [21.6] * 12)
        self.assertEqual(board[3].depreciation_date, date(2025, 4, 30))
        # nothing depreciated twice or lost: the board ends on the value of the asset
        self.assertAlmostEqual(sum(amounts), 1200.0)
        self.assertEqual(board[-1].remaining_value, 0.0)

    def test_rate_board(self):
        """ A depreciation rate depreciates its share of the depreciable value every year, the last year what is
        left. """
        asset = self.env['account.asset.asset'].create({
            'name': 'Machine',
            'category_id': self.category.id,
            'value': 1000.0,
            'date': date(2025, 1, 1),
            'method': 'linear',
            'method_time': 'rate',
            'method_rate': 30.0,
            'method_period': 12,
            'date_first_depreciation': 'last_day_period',
        })
        board = asset.depreciation_line_ids.sorted(lambda line: (line.depreciation_date, line.id))
        self.assertEqual(board.mapped('amount'), [300.0, 300.0, 300.0, 100.0])
        self.assertEqual(board.mapped('depreciation_date'),
                         [date(2025, 12, 31), date(2026, 12, 31), date(2027, 12, 31), date(2028, 12, 31)])
        self.assertEqual(board[-1].remaining_value, 0.0)

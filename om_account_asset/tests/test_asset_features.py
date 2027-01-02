import importlib.util
from datetime import date

from dateutil.relativedelta import relativedelta
from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged
from odoo.tools import SQL, file_path

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestAssetFeatures(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.asset_account = Account.create({'code': '151100', 'name': 'Equipment', 'account_type': 'asset_fixed'})
        cls.accumulated_account = Account.create({
            'code': '151900', 'name': 'Accumulated Depreciation', 'account_type': 'asset_fixed'})
        cls.expense_account = Account.create({
            'code': '681100', 'name': 'Depreciation Expense', 'account_type': 'expense_depreciation'})
        cls.gain_account = Account.create({
            'code': '771100', 'name': 'Gain on Asset Sale', 'account_type': 'income_other'})
        cls.loss_account = Account.create({
            'code': '671100', 'name': 'Loss on Asset Disposal', 'account_type': 'expense'})
        cls.counterpart_account = Account.create({
            'code': '106100', 'name': 'Revaluation Reserve', 'account_type': 'equity'})
        cls.env.company.write({
            'asset_gain_account_id': cls.gain_account.id,
            'asset_loss_account_id': cls.loss_account.id,
        })
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Equipment',
            'type': 'purchase',
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': cls.asset_account.id,
            'account_depreciation_id': cls.accumulated_account.id,
            'account_depreciation_expense_id': cls.expense_account.id,
            'method_number': 12,
            'method_period': 1,
            'date_first_depreciation': 'last_day_period',
            'open_asset': True,
        })

    def _create_asset(self, validate_on='2024-12-15', **vals):
        asset = self.env['account.asset.asset'].create({
            'name': 'Laptop',
            'category_id': self.category.id,
            'value': 1200.0,
            'date': date(2025, 1, 1),
            'method': 'linear',
            'method_time': 'number',
            'method_number': 12,
            'method_period': 1,
            'date_first_depreciation': 'last_day_period',
            **vals,
        })
        if validate_on:
            with freeze_time(validate_on):
                asset.validate()
        return asset

    def _autopost(self, until):
        """ What the auto-post job does on `until`. """
        with freeze_time(until):
            self.env['account.move'].search([
                ('state', '=', 'draft'), ('auto_post', '!=', 'no'), ('date', '<=', until),
            ])._post()

    def _board(self, asset):
        return asset._get_board_moves().sorted(lambda m: (m.date, m.id))

    def _drafts(self, asset):
        return self._board(asset).filtered(lambda m: m.state == 'draft')

    def _balances(self, move):
        balances = {}
        for line in move.line_ids:
            balances[line.account_id] = balances.get(line.account_id, 0.0) + line.balance
        return balances

    # -------------------------------------------------------------------------
    # Board computation
    # -------------------------------------------------------------------------

    def test_billing_user_creates_asset_from_form(self):
        billing_user = new_test_user(
            self.env, login='asset_form_billing',
            groups='account.group_account_invoice',
            company_id=self.env.company.id,
            company_ids=[Command.set(self.env.company.ids)],
        )
        Asset = self.env['account.asset.asset'].with_user(billing_user)
        form = Form(Asset, view='om_account_asset.view_account_asset_asset_form')
        form.category_id = self.category
        form.name = 'Billing user asset'
        form.value = 1200.0
        form.date = date(2025, 1, 1)
        form.prorata_mode = 'constant_periods'
        asset = form.save()

        self.assertEqual(asset.state, 'draft')
        self.assertEqual(asset.prorata_mode, 'constant_periods')
        self.assertEqual(asset.account_asset_id, self.category.account_asset_id)
        self.assertEqual(asset.account_depreciation_id, self.category.account_depreciation_id)
        self.assertEqual(asset.account_depreciation_expense_id, self.category.account_depreciation_expense_id)
        self.assertEqual(asset.journal_id, self.category.journal_id)

        with self.assertRaises(AccessError), self.env.cr.savepoint():
            asset.with_user(billing_user).write({'name': 'Forbidden modification'})

    def test_billing_user_creates_asset_with_overrides(self):
        billing_user = new_test_user(
            self.env, login='asset_override_billing',
            groups='account.group_account_invoice',
            company_id=self.env.company.id,
            company_ids=[Command.set(self.env.company.ids)],
        )
        expense = self.env['account.account'].create({
            'code': '681101',
            'name': 'Alternative depreciation expense',
            'account_type': 'expense_depreciation',
        })
        journal = self.env['account.journal'].create({
            'name': 'Alternative asset journal',
            'code': 'AST2',
            'type': 'general',
            'company_id': self.env.company.id,
        })
        asset = self.env['account.asset.asset'].with_user(billing_user).create({
            'name': 'Asset with overridden accounts',
            'category_id': self.category.id,
            'value': 1200.0,
            'date': date(2025, 1, 1),
            'method': 'linear',
            'method_time': 'number',
            'method_number': 12,
            'method_period': 1,
            'prorata_mode': 'constant_periods',
            'account_asset_id': self.accumulated_account.id,
            'account_depreciation_id': self.asset_account.id,
            'account_depreciation_expense_id': expense.id,
            'journal_id': journal.id,
        })

        self.assertEqual(asset.prorata_mode, 'constant_periods')
        self.assertEqual(asset.account_asset_id, self.accumulated_account)
        self.assertEqual(asset.account_depreciation_id, self.asset_account)
        self.assertEqual(asset.account_depreciation_expense_id, expense)
        self.assertEqual(asset.journal_id, journal)
        self.assertEqual(asset.asset_account_override_id, self.accumulated_account)
        self.assertEqual(asset.depreciation_account_override_id, self.asset_account)
        self.assertEqual(asset.expense_account_override_id, expense)
        self.assertEqual(asset.journal_override_id, journal)

    def test_manual_first_depreciation_date_from_form(self):
        with freeze_time('2026-03-15'):
            form = Form(
                self.env['account.asset.asset'],
                view='om_account_asset.view_account_asset_asset_form',
            )
            form.category_id = self.category
            form.name = 'Historical acquisition'
            form.value = 1200.0
            form.date = date(2025, 1, 1)
            form.prorata_mode = 'no_prorata'
            form.date_first_depreciation = 'manual'
            self.assertFalse(form.first_depreciation_manual_date)

            form.first_depreciation_manual_date = date(2025, 2, 15)
            asset = form.save()

        self.assertEqual(asset.first_depreciation_manual_date, date(2025, 2, 15))
        self.assertEqual(asset._get_first_period_end(), date(2025, 2, 15))

    def test_non_depreciable_asset_without_accounts(self):
        category = self.category.copy({
            'name': 'Refundable Deposit',
            'method': 'none',
            'account_depreciation_id': False,
            'account_depreciation_expense_id': False,
        })
        self.assertFalse(category.account_depreciation_id)
        self.assertFalse(category.account_depreciation_expense_id)

        asset = self._create_asset(
            category_id=category.id,
            method='none',
            value=1000.0,
        )
        self.assertEqual(asset.state, 'open')
        self.assertEqual(asset.value_residual, 1000.0)
        self.assertFalse(asset.depreciation_move_ids)

    def test_depreciable_category_requires_accounts(self):
        for field in ('account_depreciation_id', 'account_depreciation_expense_id'):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    self.category.copy({field: False})

    def test_depreciable_asset_requires_accounts(self):
        category = self.category.copy({
            'name': 'Refundable Deposit',
            'method': 'none',
            'account_depreciation_id': False,
            'account_depreciation_expense_id': False,
        })
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._create_asset(
                validate_on=False,
                category_id=category.id,
                method='linear',
            )

        asset = self._create_asset(
            validate_on=False,
            category_id=category.id,
            method='none',
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            asset.method = 'linear'

    def test_category_accounts_protected_by_depreciable_assets(self):
        category = self.category.copy({
            'name': 'Equipment with Existing Assets',
        })
        self._create_asset(
            validate_on=False,
            category_id=category.id,
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            category.write({
                'method': 'none',
                'account_depreciation_id': False,
                'account_depreciation_expense_id': False,
            })

    def test_non_depreciable_asset_ignores_time_method(self):
        for method_time in ('rate', 'end'):
            with self.subTest(method_time=method_time):
                category = self.category.copy({
                    'method': 'none',
                    'method_time': method_time,
                    'method_rate': 0.0,
                    'method_end': False,
                })
                asset = self._create_asset(
                    category_id=category.id,
                    method='none',
                    method_time=method_time,
                    method_rate=0.0,
                    method_end=False,
                )
                self.assertEqual(asset.state, 'open')
                self.assertFalse(asset.depreciation_move_ids)

                draft = self._create_asset(
                    validate_on=False,
                    category_id=category.id,
                    method='none',
                    method_time=method_time,
                    method_rate=0.0,
                    method_end=False,
                )
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    draft.method = 'linear'

    def test_non_depreciable_asset_requires_opening_depreciation_account(self):
        category = self.category.copy({
            'method': 'none',
            'account_depreciation_id': False,
            'account_depreciation_expense_id': False,
        })
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._create_asset(
                validate_on=False,
                category_id=category.id,
                method='none',
                value=1000.0,
                opening_depreciation=200.0,
            )

        asset = self._create_asset(
            validate_on=False,
            category_id=category.id,
            method='none',
            value=1000.0,
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            asset.opening_depreciation = 200.0

        category.account_depreciation_id = self.category.account_depreciation_id
        asset.opening_depreciation = 200.0
        self.assertEqual(asset.value_residual, 800.0)
        self.assertFalse(asset.account_depreciation_expense_id)

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            category.account_depreciation_id = False

        asset.validate()
        self.assertFalse(asset.depreciation_move_ids)

    def test_non_depreciable_asset_disposal_with_opening_depreciation(self):
        category = self.category.copy({
            'method': 'none',
            'account_depreciation_expense_id': False,
        })
        _proceeds, cost = self._gross_disposals()
        for gross in (False, True):
            with self.subTest(gross=gross):
                category.company_id.asset_disposal_gross = gross
                asset = self._create_asset(
                    category_id=category.id,
                    method='none',
                    value=1000.0,
                    opening_depreciation=200.0,
                )
                self.assertEqual(asset.value_residual, 800.0)
                with freeze_time('2025-03-31'):
                    asset.set_to_close(disposal_date=date(2025, 3, 31))
                self.assertEqual(asset.state, 'close')
                move = asset.disposal_move_id
                self.assertTrue(move)
                self.assertEqual(asset.disposal_result, -800.0)
                self.assertEqual(self._balances(move), {
                    self.asset_account: -1000.0,
                    self.accumulated_account: 200.0,
                    (cost if gross else self.loss_account): 800.0,
                })

    def test_activation_moves_the_whole_book_value(self):
        """ A value increase is depreciated with its asset, and the accounts of the first category are cleared. """
        construction = self.category.copy({'name': 'Under Construction', 'method': 'none'})
        building = self.category.copy({
            'name': 'Building',
            'method_number': 10,
            'method_period': 1,
            'prorata': True,
            'account_asset_id': self.asset_account.copy().id,
            'account_depreciation_id': self.accumulated_account.copy().id,
        })
        asset = self._create_asset(category_id=construction.id, method='none', value=1000.0)
        with freeze_time('2025-05-31'):
            for value in (700.0, 1000.0):
                self.env['asset.modify'].with_context(active_id=asset.id).create({
                    'date': date(2025, 3, 31),
                    'note': 'New valuation',
                    'new_depreciable_value': value,
                    'increase_counterpart_account_id': self.loss_account.id,
                }).modify()
            increase = asset.children_ids
            transfer = asset.activate_depreciation(date(2025, 6, 1), building)
        self.assertEqual(self._balances(transfer), {
            building.account_asset_id: 1300.0,
            self.asset_account: -1300.0,
            building.account_depreciation_id: -300.0,
            self.accumulated_account: 300.0,
        })
        self.assertEqual(increase.category_id, building)
        for record, amount in ((asset, 70.0), (increase, 30.0)):
            entries = self._board(record).filtered(lambda m: m.asset_entry_type == 'depreciation')
            self.assertEqual(entries.mapped('asset_depreciation_amount'), [amount] * 10)
            self.assertEqual(entries[0].date, date(2025, 6, 30))
            self.assertEqual(entries[-1].date, date(2026, 3, 31))

        self._autopost('2025-08-31')
        with freeze_time('2025-08-31'):
            asset.set_to_close(disposal_date=date(2025, 8, 31))
        (asset | increase).disposal_move_id.action_post()
        for account in (building.account_asset_id, building.account_depreciation_id, self.accumulated_account):
            lines = self.env['account.move.line'].search([
                ('account_id', '=', account.id), ('parent_state', '=', 'posted')])
            self.assertAlmostEqual(sum(lines.mapped('balance')), 0.0)

    def test_period_of_zero_months_is_refused(self):
        asset = self._create_asset(validate_on=None)
        with self.assertRaises(ValidationError):
            asset.method_period = 0
        with self.assertRaises(ValidationError):
            self.category.method_period = 0

    def test_standard_categories_suggest_no_wrong_account(self):
        wizard = self.env['asset.standard.categories'].new({})
        self.assertIn('depreciation', wizard.account_depreciation_id.name.lower())
        self.assertNotIn('depreciation', wizard.account_asset_id.name.lower())
        fixed = self.env['account.account'].search([('account_type', '=', 'asset_fixed')])
        fixed.name = 'Fixed'
        self.env['account.account'].search([('account_type', '=', 'expense_depreciation')]).account_type = 'expense'
        wizard = self.env['asset.standard.categories'].new({})
        self.assertFalse(wizard.account_depreciation_id or wizard.account_depreciation_expense_id)

    def test_administrator_sees_the_assets_menu(self):
        manager = new_test_user(self.env, 'asset_manager', groups='account.group_account_manager')
        menu = self.env.ref('om_account_asset.menu_action_account_asset_asset_form')
        visible_ids = self.env['ir.ui.menu'].with_user(manager)._visible_menu_ids()
        self.assertIn(menu.id, visible_ids)
        self.assertIn(menu.parent_id.id, visible_ids)

    def test_linear_board(self):
        asset = self._create_asset()
        board = self._board(asset)
        self.assertEqual(board.mapped('asset_depreciation_amount'), [100.0] * 12)
        self.assertEqual(board.mapped('state'), ['draft'] * 12)
        self.assertEqual(set(board.mapped('auto_post')), {'at_date'})
        self.assertEqual(board[0].date, date(2025, 1, 31))
        self.assertEqual(board[1].date, date(2025, 2, 28))
        self.assertEqual(board[-1].date, date(2025, 12, 31))
        self.assertEqual(board[0].asset_depreciable_value, 1100.0)
        self.assertEqual(board[-1].asset_cumulative_depreciation, 1200.0)
        self.assertEqual(board[-1].asset_depreciable_value, 0.0)
        self.assertEqual(self._balances(board[0]), {self.accumulated_account: -100.0, self.expense_account: 100.0})

    def test_prorata_board(self):
        asset = self._create_asset(date=date(2025, 1, 15), prorata=True)
        amounts = self._board(asset).mapped('asset_depreciation_amount')
        # 17 days of January 2025, 11 months, then the 14 days left in January 2026
        self.assertEqual(amounts, [54.84] + [100.0] * 11 + [45.16])
        self.assertEqual(self._board(asset)[-1].date, date(2026, 1, 31))

    def test_prorata_mode_preserves_legacy_values(self):
        for prorata in (False, True):
            for computation in ('constant_periods', 'daily_computation'):
                with self.subTest(prorata=prorata, computation=computation):
                    asset = self._create_asset(
                        validate_on=False, prorata=prorata, prorata_computation_type=computation)
                    self.assertEqual(asset.prorata_mode, computation if prorata else 'no_prorata')
                    self.assertEqual(asset.prorata, prorata)
                    self.assertEqual(asset.prorata_computation_type, computation)
                    asset.prorata_mode = asset.prorata_mode
                    self.assertEqual(asset.prorata_computation_type, computation)

    def test_prorata_mode_updates_existing_fields(self):
        asset = self._create_asset(validate_on=False)
        for record in (self.category, asset):
            for mode in ('daily_computation', 'constant_periods', 'no_prorata'):
                record.prorata_mode = mode
                self.assertEqual(record.prorata, mode != 'no_prorata')
                self.assertEqual(record.prorata_computation_type,
                                 mode if mode != 'no_prorata' else 'constant_periods')

    def test_depreciation_starts_after_acquisition(self):
        asset = self._create_asset(
            date=date(2025, 1, 1), depreciation_start_date=date(2025, 2, 15), prorata=True)
        board = self._board(asset)
        self.assertEqual(asset.date, date(2025, 1, 1))
        self.assertEqual(board[0].date, date(2025, 2, 28))
        self.assertEqual(board.mapped('asset_depreciation_amount'), [50.0] + [100.0] * 11 + [50.0])
        self.assertEqual(board[-1].date, date(2026, 2, 28))

    def test_automatic_first_depreciation_defaults(self):
        for model in ('account.asset.category', 'account.asset.asset'):
            self.assertEqual(self.env[model].default_get(['date_first_depreciation']),
                             {'date_first_depreciation': 'last_day_period'})
        self.env.company.write({'fiscalyear_last_month': '12', 'fiscalyear_last_day': 31})
        for months, first_date, second_date in (
                (1, date(2027, 4, 30), date(2027, 5, 31)),
                (12, date(2027, 12, 31), date(2028, 12, 31))):
            with self.subTest(months=months):
                # Deliberately omit the timing field to exercise the new default.
                asset = self.env['account.asset.asset'].create({
                    'name': 'New asset',
                    'category_id': self.category.id,
                    'value': 3000.0,
                    'date': date(2025, 10, 27),
                    'depreciation_start_date': date(2027, 4, 17),
                    'prorata': True,
                    'method': 'linear',
                    'method_time': 'number',
                    'method_number': 5,
                    'method_period': months,
                })
                self.assertEqual(asset.date_first_depreciation, 'last_day_period')
                self.assertFalse(asset.first_depreciation_manual_date)
                self.assertEqual(asset._get_first_period_end(), first_date)
                with freeze_time('2026-12-31'):
                    asset.validate()
                board = self._board(asset)
                self.assertEqual(board[0].date, first_date)
                self.assertEqual(board[1].date, second_date)
                self.assertEqual(asset.currency_id.round(sum(board.mapped('asset_depreciation_amount'))), 3000.0)

    def test_automatic_first_depreciation_non_calendar_year(self):
        self.env.company.write({'fiscalyear_last_month': '6', 'fiscalyear_last_day': 30})
        asset = self._create_asset(
            validate_on=False, date=date(2025, 1, 1), method_period=12, prorata=True,
            depreciation_start_date=date(2026, 8, 15))
        self.assertEqual(asset._get_first_period_end(), date(2027, 6, 30))

    def test_custom_first_depreciation_legacy_schedule(self):
        asset = self._create_asset(
            validate_on=False, date=date(2025, 1, 1), depreciation_start_date=date(2025, 2, 15),
            prorata=True, date_first_depreciation='manual', first_depreciation_manual_date=date(2025, 2, 20))
        self.assertEqual(asset._get_first_period_end(), date(2025, 2, 20))
        self.assertEqual(asset._get_period_end_after(date(2025, 2, 20)), date(2025, 3, 20))
        with freeze_time('2024-12-15'):
            asset.validate()
        board = self._board(asset)
        self.assertEqual(board[0].date, date(2025, 2, 20))
        self.assertEqual(board[1].date, date(2025, 3, 20))
        self.assertEqual(asset.currency_id.round(sum(board.mapped('asset_depreciation_amount'))), 1200.0)
        # Existing models configured for a custom date still provide that mode to new assets.
        self.category.date_first_depreciation = 'manual'
        vals = asset.onchange_category_id_values(self.category.id)['value']
        self.assertEqual(vals['date_first_depreciation'], 'manual')
        self.assertEqual(self._board(asset), board)

    def test_invalid_depreciation_start_date(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._create_asset(
                validate_on=False, prorata=True, depreciation_start_date=date(2024, 12, 31))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._create_asset(
                validate_on=False, prorata=True, depreciation_start_date=date(2025, 2, 15),
                date_first_depreciation='manual', first_depreciation_manual_date=date(2025, 1, 31))

    def test_confirm_posts_past_entries(self):
        asset = self._create_asset(validate_on='2025-03-15')
        board = self._board(asset)
        self.assertEqual(board.mapped('state'), ['posted'] * 2 + ['draft'] * 10)
        self.assertEqual(asset.value_residual, 1000.0)

    def test_autopost_closes_asset(self):
        asset = self._create_asset()
        self._autopost('2025-11-30')
        self.assertEqual(asset.state, 'open')
        self._autopost('2025-12-31')
        self.assertEqual(asset.state, 'close')
        self.assertEqual(asset.value_residual, 0.0)

    def test_rate_board(self):
        asset = self._create_asset(value=1000.0, method_time='rate', method_rate=30.0, method_period=12)
        board = self._board(asset)
        self.assertEqual(board.mapped('asset_depreciation_amount'), [300.0, 300.0, 300.0, 100.0])
        self.assertEqual(board.mapped('date'),
                         [date(2025, 12, 31), date(2026, 12, 31), date(2027, 12, 31), date(2028, 12, 31)])

    def test_degressive_then_linear_board(self):
        asset = self._create_asset(value=1000.0, method='degressive_then_linear', method_progress_factor=0.4,
                                   method_number=4, method_period=12)
        # degressive 400, 240, then linear once residual / remaining periods is higher: 360 / 2
        self.assertEqual(self._board(asset).mapped('asset_depreciation_amount'), [400.0, 240.0, 180.0, 180.0])

    def test_monthly_degressive_board_follows_the_fiscal_year(self):
        """ The factor applies to the value left at the start of each fiscal year of the company, not of each
        calendar year nor of each year of the asset: a year closing on 31 March gets its share and no more. """
        self.env.company.write({'fiscalyear_last_day': 31, 'fiscalyear_last_month': '3'})
        asset = self._create_asset(method='degressive', method_progress_factor=0.4, method_number=60,
                                   degressive_year='fiscal')
        amounts = self._board(asset).mapped('asset_depreciation_amount')
        # January to March 2025 close the fiscal year 2024-2025: 1200 x 40% for 3 months
        self.assertEqual(amounts[:3], [40.0] * 3)
        # April 2025 to March 2026: 40% of the 1080 left on 1 April, spread over twelve months
        self.assertEqual(amounts[3:15], [36.0] * 12)
        # then 40% of the 648 left on 1 April 2026
        self.assertEqual(amounts[15:27], [21.6] * 12)
        self.assertEqual(self._board(asset)[3].date, date(2025, 4, 30))
        # nothing depreciated twice or lost: the board ends on the value of the asset
        self.assertAlmostEqual(sum(amounts), 1200.0)
        self.assertEqual(self._board(asset)[-1].asset_depreciable_value, 0.0)

    def test_upgrade_to_2_0_0_turns_the_old_board_into_entries(self):
        """ Every line of the board of the versions before 2.0.0 becomes one depreciation entry of its asset: the
        entries already there are linked, not created again, the missing ones are created, and a line posted in
        an entry grouping several assets moves to the depreciation before import. """
        running = self._create_asset(validate_on=False, name='Running')
        grouped_1 = self._create_asset(validate_on=False, name='Grouped 1')
        grouped_2 = self._create_asset(validate_on=False, name='Grouped 2')
        draft = self._create_asset(validate_on=False, name='Draft')
        paused = self._create_asset(validate_on=False, name='Paused')
        increased = self._create_asset(validate_on=False, name='Increased', value=1500.0)
        self.env.cr.execute(SQL("UPDATE account_asset_asset SET state = 'open' WHERE id IN %s",
                                (running | grouped_1 | grouped_2 | increased)._ids))
        self.env.cr.execute(SQL("UPDATE account_asset_asset SET state = 'paused', pause_date = %s WHERE id = %s",
                                date(2025, 3, 15), paused.id))
        self.env.invalidate_all()

        def entry(day, amount, post=True):
            move = self.env['account.move'].create({
                'journal_id': self.company_data['default_journal_misc'].id, 'date': day,
                'line_ids': [
                    Command.create({'account_id': self.accumulated_account.id, 'balance': -amount}),
                    Command.create({'account_id': self.expense_account.id, 'balance': amount}),
                ],
            })
            if post:
                move.action_post()
            return move

        january, february, march = entry('2025-01-31', 100.0), entry('2025-02-28', 100.0), entry('2025-03-31', 100.0,
                                                                                               post=False)
        grouped = entry('2025-01-31', 200.0)
        paused_january = entry('2025-01-31', 100.0)
        increased_january, revaluation = entry('2025-01-31', 100.0), entry('2025-02-15', 150.0)
        increases = entry('2025-01-20', 200.0) | entry('2025-02-10', 100.0)
        # the board of 1.1.0, in its own table, dropped by the end of the upgrade
        self.env.cr.execute(SQL("""
            CREATE TABLE account_asset_depreciation_line (
                id serial PRIMARY KEY, asset_id integer, name varchar, sequence integer, amount numeric,
                depreciation_date date, move_id integer)
        """))
        rows = [(running, f'{running.name} {month}', month, 100.0, date(2025, month, 1) + relativedelta(day=31),
                 {1: january, 2: february, 3: march}.get(month)) for month in range(1, 13)]
        rows += [(asset, asset.name, 1, 100.0, date(2025, 1, 31), grouped) for asset in (grouped_1, grouped_2)]
        rows += [(grouped_1, grouped_1.name, 2, 100.0, date(2025, 2, 28), None)]
        rows += [(draft, draft.name, 1, 100.0, date(2025, 1, 31), None)]
        # a paused asset keeps its lines up to the pause date, the last one depreciating up to that day
        rows += [(paused, paused.name, 1, 100.0, date(2025, 1, 31), paused_january),
                 (paused, paused.name, 2, 100.0, date(2025, 2, 28), None),
                 (paused, paused.name, 3, 50.0, date(2025, 3, 15), None)]
        rows += [(increased, increased.name, 1, 100.0, date(2025, 1, 31), increased_january),
                 (increased, '/re-evaluation', 2, 150.0, date(2025, 2, 15), revaluation),
                 (increased, increased.name, 2, 100.0, date(2025, 2, 28), None)]
        for asset, name, sequence, amount, day, move in rows:
            self.env.cr.execute(SQL(
                "INSERT INTO account_asset_depreciation_line (asset_id, name, sequence, amount, depreciation_date,"
                " move_id) VALUES (%s, %s, %s, %s, %s, %s)", asset.id, name, sequence, amount, day, move and move.id))
        # 19.0: re-evaluation lines are marked, value increases are entries of the asset (its value includes them)
        self.env.cr.execute(SQL("ALTER TABLE account_asset_depreciation_line ADD COLUMN revaluation boolean"))
        self.env.cr.execute(SQL("UPDATE account_asset_depreciation_line SET revaluation = (move_id = %s)",
                                revaluation.id))
        self.env.cr.execute(SQL("ALTER TABLE account_move ADD COLUMN asset_increase_id integer"))
        self.env.cr.execute(SQL("UPDATE account_move SET asset_increase_id = %s WHERE id IN %s",
                                increased.id, increases._ids))

        path = file_path('om_account_asset/migrations/2.0.0/post-migrate.py')
        spec = importlib.util.spec_from_file_location('om_account_asset.migrations.2.0.0.post-migrate', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, '18.0.1.1.0')
        self.env.invalidate_all()

        # twelve lines, twelve entries: the three already there linked, nine created, the value fully depreciated
        board = self._board(running)
        self.assertEqual(len(board), 12)
        self.assertEqual(sum(board.mapped('asset_depreciation_amount')), 1200.0)
        self.assertEqual(board[:3], january | february | march)
        self.assertEqual(board.mapped('date'), [date(2025, month, 1) + relativedelta(day=31) for month in range(1, 13)])
        self.assertEqual(board.mapped('state'), ['posted', 'posted'] + ['draft'] * 10)
        self.assertEqual(set(board[2:].mapped('auto_post')), {'at_date'})
        # the entry of several assets belongs to none: each one counts its share as depreciated before import
        self.assertFalse(grouped.depreciation_asset_id)
        for asset in (grouped_1, grouped_2):
            self.assertEqual(asset.opening_depreciation, 100.0)
        self.assertEqual(self._board(grouped_1).mapped('asset_depreciation_amount'), [100.0])
        self.assertFalse(self._board(grouped_2))
        # a draft asset gets its board computed again when needed
        self.assertFalse(draft.depreciation_move_ids)
        # a paused asset keeps the entries up to its pause date, posted on their date
        board = self._board(paused)
        self.assertEqual(board.mapped('date'), [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 15)])
        self.assertEqual(board.mapped('asset_depreciation_amount'), [100.0, 100.0, 50.0])
        self.assertEqual(board[0], paused_january)
        self.assertEqual(board[1:].mapped('auto_post'), ['at_date', 'at_date'])
        self.assertEqual(board[2].asset_period_start, date(2025, 2, 28))
        # resumed before they are posted: they stay, the rest of the board follows the pause
        paused.resume(date(2025, 5, 1))
        board = self._board(paused)
        self.assertEqual(board[:4].mapped('date'), [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 15),
                                                    date(2025, 5, 31)])
        self.assertAlmostEqual(sum(board.mapped('asset_depreciation_amount')), 1200.0)
        # every value increase is an entry of its asset, outside the board; a re-evaluation is not a period
        self.assertEqual(increases.depreciation_asset_id, increased)
        self.assertEqual(set(increases.mapped('asset_entry_type')), {'value_increase'})
        board = self._board(increased)
        self.assertEqual(board.mapped('asset_entry_type'), ['depreciation', 'revaluation', 'depreciation'])
        self.assertEqual(board[:2], increased_january | revaluation)
        self.assertEqual(board.mapped('asset_period_start'), [date(2024, 12, 31), date(2025, 2, 15), date(2025, 1, 31)])

    def test_already_depreciated_amount_import(self):
        asset = self._create_asset(opening_depreciation=250.0)
        self.assertEqual(asset.value_residual, 950.0)
        board = self._board(asset)
        self.assertEqual(board.mapped('asset_depreciation_amount'), [50.0] + [100.0] * 9)
        self.assertEqual(board[0].date, date(2025, 3, 31))
        self.assertEqual(board[0].asset_cumulative_depreciation, 300.0)
        self.assertEqual(board[0].asset_depreciable_value, 900.0)

    def test_draft_asset_preview(self):
        asset = self._create_asset(validate_on=False)
        asset.compute_depreciation_board()
        board = self._board(asset)
        self.assertEqual(len(board), 12)
        self.assertEqual(set(board.mapped('auto_post')), {'no'})
        with self.assertRaises(UserError):
            board[0]._post()
        asset.method_number = 6
        self.assertEqual(self._board(asset).mapped('asset_depreciation_amount'), [200.0] * 6)
        with freeze_time('2025-02-15'):
            asset.validate()
        self.assertEqual(self._board(asset).mapped('state'), ['posted'] + ['draft'] * 5)

    def test_edit_draft_amount(self):
        asset = self._create_asset()
        january = self._board(asset)[0]
        asset.write({'depreciation_move_ids': [Command.update(january.id, {'asset_depreciation_amount': 150.0})]})

        self.assertEqual(self._balances(january), {self.accumulated_account: -150.0, self.expense_account: 150.0})
        board = self._board(asset)
        self.assertEqual(len(board), 12)
        self.assertAlmostEqual(sum(board.mapped('asset_depreciation_amount')), 1200.0)
        self.assertEqual(board[1].asset_depreciation_amount, 95.45)
        self.assertEqual(board[-1].asset_depreciable_value, 0.0)

    def test_board_entries_protected(self):
        asset = self._create_asset()
        with self.assertRaises(UserError):
            self._board(asset)[0].unlink()

    # -------------------------------------------------------------------------
    # Pause / resume
    # -------------------------------------------------------------------------

    def test_pause_resume(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')

        with freeze_time('2025-03-16'):
            asset.pause(date(2025, 3, 16))
        self.assertEqual(asset.state, 'paused')
        self.assertFalse(self._drafts(asset))
        partial = self._board(asset).filtered(lambda m: m.date == date(2025, 3, 16))
        self.assertEqual(partial.asset_depreciation_amount, 51.61)  # 16 days of the 31 days period
        self.assertEqual(partial.state, 'posted')
        self.assertEqual(asset.value_residual, 948.39)

        with freeze_time('2025-05-16'):
            asset.resume(date(2025, 5, 16))
        self.assertEqual(asset.state, 'open')
        drafts = self._drafts(asset)
        # May 16th to 31st, 8 months, and the rest of the life added by the 2 months on hold
        self.assertEqual(drafts[0].date, date(2025, 5, 31))
        self.assertEqual(drafts[0].asset_depreciation_amount, 51.61)
        self.assertEqual(drafts[1].asset_depreciation_amount, 100.0)
        self.assertEqual(drafts[-1].date, date(2026, 2, 28))
        self.assertAlmostEqual(sum(drafts.mapped('asset_depreciation_amount')), 948.39)
        self.assertEqual(drafts[-1].asset_depreciable_value, 0.0)

    def test_pause_before_lock_date(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        self.env.company.fiscalyear_lock_date = date(2025, 3, 31)
        with freeze_time('2025-04-05'), self.assertRaises(UserError):
            asset.pause(date(2025, 3, 16))

    # -------------------------------------------------------------------------
    # Re-evaluation
    # -------------------------------------------------------------------------

    def _modify(self, asset, **vals):
        wizard = self.env['asset.modify'].with_context(active_id=asset.id).create({
            'note': 'Re-evaluation',
            **vals,
        })
        wizard.modify()
        return wizard

    def test_modify_value_decrease(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-02-28'):
            self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=600.0)

        revaluation = self._board(asset).filtered(lambda m: m.asset_entry_type == 'revaluation')
        self.assertEqual(revaluation.asset_depreciation_amount, 400.0)
        self.assertEqual(revaluation.state, 'posted')
        self.assertEqual(asset.value_residual, 600.0)
        drafts = self._drafts(asset)
        self.assertEqual(drafts.mapped('asset_depreciation_amount'), [60.0] * 10)
        self.assertEqual(drafts[0].date, date(2025, 3, 31))

    def test_modify_value_increase(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-02-28'):
            self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=1300.0,
                         increase_counterpart_account_id=self.counterpart_account.id)

        self.assertEqual(self._drafts(asset).mapped('asset_depreciation_amount'), [100.0] * 10)
        child = asset.children_ids
        self.assertEqual(child.value, 300.0)
        self.assertEqual(child.state, 'open')
        self.assertEqual(child.method_end, date(2025, 12, 31))
        child_board = self._board(child)
        self.assertEqual(child_board.mapped('asset_depreciation_amount'), [30.0] * 10)
        self.assertEqual(child_board[0].date, date(2025, 3, 31))
        self.assertEqual(self._balances(child.increase_move_id),
                         {self.asset_account: 300.0, self.counterpart_account: -300.0})

    def test_modify_duration_keeps_ending_date(self):
        asset = self._create_asset(method_end=date(2030, 1, 1))
        with freeze_time('2025-01-16'):
            wizard = self._modify(asset, date=date(2025, 1, 16), method_number=24)
        # the default value is the value left once January is depreciated up to the 16th
        self.assertEqual(wizard.new_depreciable_value, 1148.39)
        self.assertFalse(asset.children_ids)
        self.assertEqual(asset.method_end, date(2030, 1, 1))
        drafts = self._drafts(asset)
        self.assertEqual(len(drafts), 24)
        self.assertEqual(drafts[0].date, date(2025, 1, 31))
        self.assertEqual(drafts[-1].date, date(2026, 12, 31))
        self.assertAlmostEqual(sum(drafts.mapped('asset_depreciation_amount')), 1148.39)

    # -------------------------------------------------------------------------
    # Sale / disposal
    # -------------------------------------------------------------------------

    def test_sell_with_gain(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        invoice = self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-03-31', post=True)
        revenue_line = invoice.invoice_line_ids

        wizard = self.env['asset.sell'].with_context(active_model='account.asset.asset', active_id=asset.id).create({
            'action': 'sell',
            'date': date(2025, 3, 31),
            'sale_invoice_ids': [Command.set(invoice.ids)],
            'sale_line_ids': [Command.set(revenue_line.ids)],
        })
        with freeze_time('2025-03-31'):
            wizard.action_confirm()

        self.assertEqual(asset.state, 'close')
        self.assertEqual(asset.disposal_date, date(2025, 3, 31))
        self.assertFalse(self._drafts(asset))
        self.assertEqual(asset.disposal_result, 100.0)
        self.assertEqual(asset.disposal_move_id.asset_entry_type, 'sale')
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 300.0,
            revenue_line.account_id: 1000.0,
            self.gain_account: -100.0,
        })

    def test_dispose_with_partial_period(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-03-16'):
            asset.set_to_close(disposal_date=date(2025, 3, 16))

        self.assertEqual(asset.state, 'close')
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 251.61,
            self.loss_account: 948.39,
        })
        # nothing of the asset is left in the books, until the disposal is cancelled
        self.assertEqual((asset.value_residual, asset.book_value), (0.0, 0.0))
        asset.set_to_cancelled()
        self.assertEqual(asset.book_value, 1200.0)

    def test_dispose_ahead_of_its_date(self):
        """ A disposal dated later than today is depreciated up to its date first. """
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-03-10'):
            asset.set_to_close(disposal_date=date(2025, 4, 15))

        self.assertEqual(self._board(asset).mapped('asset_depreciation_amount'), [100.0, 100.0, 100.0, 50.0])
        self.assertEqual(set(self._board(asset).mapped('state')), {'posted'})
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 350.0,
            self.loss_account: 850.0,
        })

    def test_dispose_paused_asset_with_an_entry_not_posted_yet(self):
        for disposal_date, accumulated in ((date(2025, 4, 10), 300.0), (date(2025, 3, 16), 251.61)):
            asset = self._create_asset()
            self._autopost('2025-02-28')
            with freeze_time('2025-03-10'):
                asset.pause(date(2025, 3, 31))
            self.assertEqual(self._drafts(asset).mapped('date'), [date(2025, 3, 31)])
            with freeze_time('2025-04-10'):
                asset.set_to_close(disposal_date=disposal_date)
            self.assertFalse(self._drafts(asset))
            self.assertEqual(self._balances(asset.disposal_move_id)[self.accumulated_account], accumulated)

    def test_partial_disposal_of_a_paused_asset_with_an_entry_not_posted_yet(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-03-10'):
            asset.pause(date(2025, 3, 31))
        with freeze_time('2025-04-10'):
            move = asset._dispose_partially(date(2025, 4, 10), 0.5)
        self.assertEqual(self._balances(move)[self.accumulated_account], 150.0)
        self.assertEqual(asset.book_value, 450.0)

    def test_operations_before_posted_entries(self):
        """ Entries posted after the date would stay in the books once the asset is disposed of or paused. """
        asset = self._create_asset(validate_on='2025-04-15')
        with freeze_time('2025-04-15'):
            with self.assertRaises(UserError):
                asset.set_to_close(disposal_date=date(2025, 2, 15))
            with self.assertRaises(UserError):
                asset._dispose_partially(date(2025, 2, 15), 0.5)
            with self.assertRaises(UserError):
                asset.pause(date(2025, 2, 15))
        self.assertEqual(asset.state, 'open')
        self.assertEqual(asset.value_residual, 900.0)

        # on the date of the last posted entry, nothing is left after it
        with freeze_time('2025-04-15'):
            asset.set_to_close(disposal_date=date(2025, 3, 31))
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 300.0,
            self.loss_account: 900.0,
        })

    def test_sell_fully_depreciated_asset(self):
        """ A written down asset is still in the books: selling it books the price as a gain. """
        asset = self._create_asset()
        self._autopost('2025-12-31')
        self.assertEqual(asset.state, 'close')
        self.assertFalse(asset.disposal_date)

        invoice = self.init_invoice('out_invoice', amounts=[150.0], invoice_date='2025-12-31', post=True)
        revenue_line = invoice.invoice_line_ids
        wizard = self.env['asset.sell'].with_context(active_model='account.asset.asset', active_id=asset.id).create({
            'action': 'sell',
            'date': date(2025, 12, 31),
            'sale_invoice_ids': [Command.set(invoice.ids)],
            'sale_line_ids': [Command.set(revenue_line.ids)],
        })
        with freeze_time('2025-12-31'):
            wizard.action_confirm()

        self.assertEqual(asset.disposal_date, date(2025, 12, 31))
        self.assertEqual(asset.disposal_result, 150.0)
        self.assertEqual(asset.disposal_move_id.asset_entry_type, 'sale')
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 1200.0,
            revenue_line.account_id: 150.0,
            self.gain_account: -150.0,
        })

    def test_dispose_fully_depreciated_asset(self):
        """ Scrapping a written down asset cancels the gross value against the depreciation. """
        asset = self._create_asset()
        self._autopost('2025-12-31')
        with freeze_time('2025-12-31'):
            asset.set_to_close(disposal_date=date(2025, 12, 31))

        self.assertEqual(asset.disposal_date, date(2025, 12, 31))
        self.assertEqual(asset.disposal_result, 0.0)
        self.assertEqual(asset.disposal_move_id.asset_entry_type, 'disposal')
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 1200.0,
        })

    def test_disposed_asset_cannot_be_disposed_again(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        with freeze_time('2025-03-31'):
            asset.set_to_close(disposal_date=date(2025, 3, 31))
            with self.assertRaises(UserError):
                asset.set_to_close(disposal_date=date(2025, 3, 31))

    def test_fully_depreciated_asset_refuses_partial_disposal(self):
        """ A share of a written down asset has nothing left to depreciate on. """
        asset = self._create_asset()
        self._autopost('2025-12-31')
        with freeze_time('2025-12-31'), self.assertRaises(UserError):
            asset._dispose_partially(date(2025, 12, 31), 0.25)

    def test_sell_requires_disposed_gross_increases(self):
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-02-28'):
            self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=1300.0,
                         increase_counterpart_account_id=self.counterpart_account.id)
            invoice = self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-02-28', post=True)
            with self.assertRaises(UserError):
                asset.set_to_close(sale_lines=invoice.invoice_line_ids, disposal_date=date(2025, 2, 28))
            asset.set_to_close(disposal_date=date(2025, 2, 28))
        self.assertEqual(asset.children_ids.state, 'close')

    def test_partial_sale(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        invoice = self.init_invoice('out_invoice', amounts=[325.0], invoice_date='2025-03-31', post=True)
        wizard = self.env['asset.sell'].with_context(active_model='account.asset.asset', active_id=asset.id).create({
            'action': 'sell',
            'scope': 'partial',
            'disposed_percent': 25.0,
            'date': date(2025, 3, 31),
            'sale_invoice_ids': [Command.set(invoice.ids)],
        })
        self.assertEqual(wizard.disposed_value, 300.0)
        with freeze_time('2025-03-31'):
            wizard.action_confirm()

        partial = self._board(asset).filtered(lambda m: m.asset_entry_type == 'partial_disposal')
        self.assertEqual(partial.state, 'posted')
        # a quarter of the gross value (300) and of the depreciation (75) leave the books, sold 325
        self.assertEqual(self._balances(partial), {
            self.asset_account: -300.0,
            self.accumulated_account: 75.0,
            invoice.invoice_line_ids.account_id: 325.0,
            self.gain_account: -100.0,
        })
        self.assertEqual(asset.state, 'open')
        self.assertEqual(asset.value, 900.0)
        self.assertEqual(asset.value_residual, 675.0)
        self.assertEqual(partial.asset_cumulative_depreciation, 225.0)
        self.assertEqual(partial.asset_depreciable_value, 675.0)
        drafts = self._drafts(asset)
        self.assertEqual(drafts.mapped('asset_depreciation_amount'), [75.0] * 9)
        self.assertEqual(drafts[-1].asset_cumulative_depreciation, 900.0)
        with self.assertRaises(UserError):
            partial.button_draft()
        with self.assertRaises(UserError), freeze_time('2025-04-05'):
            partial._reverse_moves(cancel=True)

        self._autopost('2025-06-30')
        with freeze_time('2025-06-30'):
            asset.set_to_close(disposal_date=date(2025, 6, 30))
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -900.0,
            self.accumulated_account: 450.0,
            self.loss_account: 450.0,
        })

        wizard = self.env['asset.depreciation.schedule'].create({
            'date_from': date(2025, 1, 1),
            'date_to': date(2025, 12, 31),
            'category_ids': [Command.set(self.category.ids)],
        })
        line = wizard._get_schedule_data()['register'][0]['lines'][0]
        self.assertEqual((line['cost_additions'], line['cost_disposals'], line['cost_closing']), (1200.0, 1200.0, 0.0))
        self.assertEqual((line['depreciation_charge'], line['depreciation_disposals'], line['depreciation_closing']),
                         (525.0, 525.0, 0.0))
        self.assertTrue(line['is_disposed'])

        # before the final disposal, the asset shows partly disposed
        wizard.date_to = date(2025, 4, 30)
        line = wizard._get_schedule_data()['register'][0]['lines'][0]
        self.assertEqual((line['cost_additions'], line['cost_disposals'], line['cost_closing']), (1200.0, 300.0, 900.0))
        self.assertEqual((line['depreciation_charge'], line['depreciation_disposals'], line['depreciation_closing']),
                         (375.0, 75.0, 300.0))
        self.assertTrue(line['is_partly_disposed'])

    def test_partial_disposal_checks(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        with freeze_time('2025-03-31'):
            with self.assertRaises(UserError):
                asset._dispose_partially(date(2025, 3, 31), 1.0)
            with self.assertRaises(UserError):
                asset._dispose_partially(date(2025, 4, 30), 0.5)
            # paused: nothing to depreciate, the resumed board uses the remaining values
            asset.pause(date(2025, 3, 31))
            asset._dispose_partially(date(2025, 3, 31), 0.5)
        self.assertEqual(asset.state, 'paused')
        self.assertEqual(asset.value_residual, 450.0)
        with freeze_time('2025-04-01'):
            asset.resume(date(2025, 4, 1))
        self.assertAlmostEqual(sum(self._drafts(asset).mapped('asset_depreciation_amount')), 450.0)

    # -------------------------------------------------------------------------
    # Assets from vendor bills
    # -------------------------------------------------------------------------

    def _create_bill(self, **line_vals):
        return self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': '2025-01-01',
            'invoice_line_ids': [Command.create({
                'name': 'Laptop',
                'price_unit': 1000.0,
                'account_id': self.asset_account.id,
                'tax_ids': [],
                **line_vals,
            })],
        })

    def test_asset_first_depreciation_date_from_bill(self):
        for confirm in (False, True):
            for mode in ('manual', 'last_day_period'):
                with self.subTest(confirm=confirm, mode=mode):
                    self.category.write({
                        'create_from_bill': True,
                        'open_asset': confirm,
                        'date_first_depreciation': mode,
                    })
                    bill = self._create_bill()
                    with freeze_time('2025-01-15'):
                        bill.action_post()

                    asset = bill.asset_ids
                    self.assertEqual(len(asset), 1)
                    self.assertEqual(asset.date, date(2025, 1, 1))
                    self.assertEqual(asset.date_first_depreciation, mode)
                    self.assertEqual(asset.state, 'open' if confirm else 'draft')
                    if mode == 'manual':
                        self.assertEqual(asset.first_depreciation_manual_date, asset.date)
                    else:
                        self.assertFalse(asset.first_depreciation_manual_date)

    def test_assets_from_bill_account(self):
        self.category.write({'create_from_bill': True, 'asset_per_unit': True})
        with self.assertRaises(ValidationError):
            self.category.copy()
        billing_user = new_test_user(
            self.env, login='asset_billing', groups='account.group_account_invoice',
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
        bill = self._create_bill(quantity=3.0, price_unit=333.34).with_user(billing_user)
        with freeze_time('2025-01-15'):
            bill.action_post()

        self.assertEqual(bill.invoice_line_ids.asset_category_id, self.category)
        assets = bill.asset_ids.sorted('id')
        self.assertEqual(assets.mapped('value'), [333.34, 333.34, 333.34])
        self.assertEqual(assets.mapped('name'), ['Laptop (1/3)', 'Laptop (2/3)', 'Laptop (3/3)'])
        self.assertEqual(set(assets.mapped('state')), {'open'})

        # the vendor refund keeps the category of the line and creates negative assets, one per refunded asset
        with freeze_time('2025-01-20'):
            refund = bill._reverse_moves()
            refund.invoice_date = date(2025, 1, 20)
            refund.action_post()
        self.assertEqual(refund.invoice_line_ids.asset_category_id, self.category)
        refund_assets = refund.asset_ids.sorted('id')
        self.assertEqual(refund_assets.mapped('value'), [-333.34, -333.34, -333.34])
        self.assertEqual(refund_assets.refunded_asset_id, assets)
        self.assertEqual(len(self.env['account.asset.asset'].search([('category_id', '=', self.category.id)])), 6)

    def test_asset_from_a_bill_in_a_foreign_currency(self):
        """ The asset is worth what the bill booked on the asset account, at the rate of the bill, even when
        the user changed that rate. """
        self.category.create_from_bill = True
        other = self.setup_other_currency('EUR', rates=[('2025-01-01', 2.0)])
        bill = self._create_bill(price_unit=1000.0)
        bill.currency_id = other
        bill.invoice_currency_rate = 2.5
        bill.action_post()
        line = bill.invoice_line_ids
        self.assertEqual(line.balance, 400.0)
        self.assertEqual(bill.asset_ids.value, 400.0)

    def test_asset_from_a_bill_line_with_a_long_label(self):
        """ A label longer than 32 characters, on several lines: the bill posts, the reference of the asset is the
        first line of the label. """
        self.category.create_from_bill = True
        label = '[FURN_6667] Acoustic Bloc Screens for the open space\nNoise-reducing panels, 3 m wide'
        bill = self._create_bill(name=label)
        with freeze_time('2025-01-15'):
            bill.action_post()
        self.assertEqual(bill.asset_ids.code, '[FURN_6667] Acoustic Bloc Screens for the open space')
        self.assertEqual(bill.asset_ids.name, label)

    def test_asset_named_after_the_product_and_its_description(self):
        self.category.create_from_bill = True
        bill = self._create_bill()
        bill.invoice_line_ids.write({'product_id': self.product_a.id, 'account_id': self.asset_account.id})
        bill.invoice_line_ids.name = 'Two metres'
        with freeze_time('2025-01-15'):
            bill.action_post()
        self.assertEqual(bill.asset_ids.name, '%s\nTwo metres' % self.product_a.display_name)
        self.assertEqual(bill.asset_ids.code, self.product_a.display_name)

    def test_dates_of_a_line_with_a_yearly_rate(self):
        self.category.write({'method_time': 'rate', 'method_rate': 20.0})
        line = self._create_bill(asset_category_id=self.category.id).invoice_line_ids
        self.assertEqual(line.asset_end_date, line.asset_start_date + relativedelta(years=5, days=-1))

    def test_views_follow_the_rights_of_the_user(self):
        def nodes(user, view, xpath):
            view = self.env.ref(view)
            arch = self.env[view.model].with_user(user).get_view(view.id, 'form')['arch']
            return etree.fromstring(arch).xpath(xpath)

        administrator = new_test_user(
            self.env, 'asset_administrator', groups='account.group_account_manager,base.group_system')
        billing_user = new_test_user(self.env, 'asset_billing', groups='account.group_account_invoice')
        settings = 'account.res_config_settings_view_form'
        self.assertTrue(nodes(administrator, settings, "//field[@name='asset_gain_account_id']"))
        asset_form = 'om_account_asset.view_account_asset_asset_form'
        category_form = 'om_account_asset.view_account_asset_category_form'
        self.assertFalse(nodes(billing_user, asset_form, '//header//button'))
        self.assertTrue(nodes(administrator, asset_form, "//header//button[@name='validate']"))
        self.assertFalse(nodes(administrator, category_form, "//field[@name='analytic_distribution']"))
        administrator.group_ids += self.env.ref('analytic.group_analytic_accounting')
        self.assertTrue(nodes(administrator, category_form, "//field[@name='analytic_distribution']"))

    def test_assets_from_auto_posted_bill(self):
        """ A bill posted on its date by the auto-post job creates its assets like a bill posted by hand """
        self.category.create_from_bill = True
        bill = self._create_bill()
        bill.auto_post = 'at_date'
        # the accounting date of a bill is the end of its month
        self._autopost(bill.date.isoformat())

        self.assertEqual(bill.state, 'posted')
        self.assertEqual(bill.asset_ids.category_id, self.category)
        self.assertEqual(bill.asset_ids.value, 1000.0)

    def test_bill_account_without_category(self):
        bill = self._create_bill()
        with freeze_time('2025-01-15'):
            bill.action_post()
        self.assertFalse(bill.asset_ids)

    # -------------------------------------------------------------------------
    # Reversal and cancellation
    # -------------------------------------------------------------------------

    def test_bookkeeper_closes_and_reopens_an_asset(self):
        """ The entries change the state of their asset, which a bookkeeper cannot change by hand. """
        bookkeeper = new_test_user(self.env, 'asset_bookkeeper', groups='account.group_account_user')
        asset = self._create_asset()
        self._autopost('2025-11-30')
        last = self._drafts(asset).with_user(bookkeeper)
        with freeze_time('2025-12-31'):
            last._post()
            self.assertEqual(asset.state, 'close')
            last._reverse_moves(cancel=True)
        self.assertEqual(asset.state, 'open')
        self.assertEqual(asset.value_residual, 100.0)

    def test_reverse_depreciation_entry(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        march = self._board(asset).filtered(lambda m: m.date == date(2025, 3, 31))

        with freeze_time('2025-04-05'):
            march._reverse_moves(cancel=True)

        self.assertTrue(march.asset_entry_reversed)
        self.assertEqual(asset.value_residual, 1000.0)
        drafts = self._drafts(asset)
        self.assertEqual(drafts[0].date, date(2025, 4, 30))
        self.assertEqual(drafts[0].asset_depreciation_amount, 200.0)
        self.assertEqual(self._balances(drafts[0]), {self.accumulated_account: -200.0, self.expense_account: 200.0})
        self.assertAlmostEqual(sum(drafts.mapped('asset_depreciation_amount')), 1000.0)

    def test_cancel_asset(self):
        asset = self._create_asset()
        self._autopost('2025-03-31')
        moves = self._board(asset)
        self.env.company.fiscalyear_lock_date = date(2025, 1, 31)

        with freeze_time('2025-04-05'):
            asset.set_to_cancelled()

        self.assertEqual(asset.state, 'cancelled')
        # the locked January entry is reversed, the others are deleted
        self.assertEqual(moves.exists().mapped('date'), [date(2025, 1, 31)])
        self.assertTrue(moves.exists().reversal_move_ids)

    def test_bill_reset_to_draft_cancels_asset(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': '2025-01-01',
            'invoice_line_ids': [Command.create({
                'name': 'Laptop',
                'price_unit': 1200.0,
                'account_id': self.asset_account.id,
                'asset_category_id': self.category.id,
                'tax_ids': [],
            })],
        })
        with freeze_time('2025-01-15'):
            bill.action_post()
        asset = bill.asset_ids
        self.assertEqual(asset.state, 'open')
        self._autopost('2025-01-31')

        with freeze_time('2025-02-05'):
            bill.button_draft()
            self.assertEqual(asset.state, 'cancelled')
            self.assertFalse(asset._get_board_moves().exists())
            bill.action_post()
        new_asset = bill.asset_ids.filtered(lambda a: a.state == 'open')
        self.assertEqual(len(new_asset), 1)
        self.assertNotEqual(new_asset, asset)

    # -------------------------------------------------------------------------
    # Depreciation schedule
    # -------------------------------------------------------------------------

    def test_depreciation_schedule(self):
        running = self._create_asset(name='Running', date=date(2024, 7, 1), validate_on='2025-03-31')
        sold = self._create_asset(name='Sold', validate_on='2025-03-31')
        with freeze_time('2025-03-31'):
            sold.set_to_close(disposal_date=date(2025, 3, 31))
        self._autopost('2025-12-31')

        wizard = self.env['asset.depreciation.schedule'].create({
            'date_from': date(2025, 1, 1),
            'date_to': date(2025, 12, 31),
            'category_ids': [Command.set(self.category.ids)],
        })
        schedule = wizard._get_schedule_data()
        lines = {line['asset']: line for line in schedule['register'][0]['lines']}
        movement_keys = (
            'cost_opening', 'cost_additions', 'cost_disposals', 'cost_closing', 'depreciation_opening',
            'depreciation_acquired', 'depreciation_charge', 'depreciation_disposals', 'depreciation_closing',
            'nbv_opening', 'nbv_closing')
        self.assertDictEqual({key: lines[running][key] for key in movement_keys}, {
            'cost_opening': 1200.0, 'cost_additions': 0.0, 'cost_disposals': 0.0, 'cost_closing': 1200.0,
            'depreciation_opening': 600.0, 'depreciation_acquired': 0.0, 'depreciation_charge': 600.0,
            'depreciation_disposals': 0.0, 'depreciation_closing': 1200.0, 'nbv_opening': 600.0, 'nbv_closing': 0.0,
        })
        self.assertEqual(lines[running]['depreciated_percent'], 100)
        self.assertDictEqual({key: lines[sold][key] for key in movement_keys}, {
            'cost_opening': 0.0, 'cost_additions': 1200.0, 'cost_disposals': 1200.0, 'cost_closing': 0.0,
            'depreciation_opening': 0.0, 'depreciation_acquired': 0.0, 'depreciation_charge': 300.0,
            'depreciation_disposals': 300.0, 'depreciation_closing': 0.0, 'nbv_opening': 0.0, 'nbv_closing': 0.0,
        })
        self.assertTrue(lines[sold]['is_disposed'])
        self.assertEqual(lines[sold]['disposed_nbv'], 900.0)
        self.assertEqual(schedule['total']['cost_closing'], 1200.0)
        self.assertEqual(schedule['categories'], [{'name': self.category.name, 'movements': schedule['total']}])

        # the movement statement adds up: opening + movements = closing, for the cost and the depreciation
        total = schedule['total']
        self.assertEqual(
            total['cost_opening'] + total['cost_additions'] - total['cost_disposals'], total['cost_closing'])
        self.assertEqual(
            total['depreciation_opening'] + total['depreciation_acquired'] + total['depreciation_charge']
            - total['depreciation_disposals'], total['depreciation_closing'])
        rows = wizard._get_statement_rows(schedule['categories'])
        self.assertNotIn('depreciation_acquired', [row[2] for row in rows])
        self.assertEqual(wizard._get_statement_tables(schedule['categories'], total)[-1][-1][1], total)

        html = self.env['ir.actions.report']._render_qweb_html(
            'om_account_asset.report_depreciation_schedule', wizard.ids)[0]
        self.assertIn(b'Depreciation Schedule', html)
        self.assertIn(b'Movement by Category', html)
        self.assertIn(b'Asset Register', html)

    def _increase_on_the_asset(self, asset, day, amount):
        """ A value increase booked on the asset itself, its value raised: as an upgraded 19.0 asset has them. """
        company = asset.company_id
        balance = asset.currency_id._convert(amount, company.currency_id, company, day)
        line_vals = {'name': 'Increase', 'currency_id': asset.currency_id.id}
        move = self.env['account.move'].create({
            'date': day,
            'journal_id': self.category.journal_id.id,
            'move_type': 'entry',
            'depreciation_asset_id': asset.id,
            'asset_entry_type': 'value_increase',
            'line_ids': [
                Command.create({**line_vals, 'account_id': self.asset_account.id, 'balance': balance,
                                'amount_currency': amount}),
                Command.create({**line_vals, 'account_id': self.counterpart_account.id, 'balance': -balance,
                                'amount_currency': -amount}),
            ],
        })
        move.action_post()
        self.env.cr.execute(SQL("UPDATE account_asset_asset SET value = value + %s WHERE id = %s", amount, asset.id))
        self.env.invalidate_all()
        return move

    def _asset_account_balance(self, moves):
        return sum(moves.exists().line_ids.filtered(
            lambda line: line.account_id == self.asset_account and line.parent_state != 'cancel').mapped('balance'))

    def test_value_increases_on_the_asset(self):
        asset = self._create_asset(name='Increased', validate_on='2025-01-15')
        self._autopost('2025-02-28')
        increases = self._increase_on_the_asset(asset, date(2025, 3, 10), 300.0) \
            | self._increase_on_the_asset(asset, date(2025, 6, 10), 300.0)
        self.assertEqual(asset.value, 1800.0)
        self.assertEqual(asset.entry_count, 4)
        self.assertEqual(self.env['account.move'].search(asset.open_entries()['domain']),
                         self._board(asset) | increases)
        # each increase adds to the cost on its date
        movements = []
        for date_from, date_to in ((date(2025, 1, 1), date(2025, 3, 31)), (date(2025, 4, 1), date(2025, 12, 31))):
            wizard = self.env['asset.depreciation.schedule'].create({
                'date_from': date_from, 'date_to': date_to, 'category_ids': [Command.set(self.category.ids)]})
            values = wizard._get_asset_movements(asset)
            movements.append((values['cost_opening'], values['cost_additions'], values['cost_closing']))
        self.assertEqual(movements, [(0.0, 1500.0, 1500.0), (1500.0, 300.0, 1800.0)])
        # cancelled: the increases leave the books with the other entries of the asset
        with freeze_time('2025-06-15'):
            asset.set_to_cancelled()
        self.assertEqual(asset.state, 'cancelled')
        self.assertAlmostEqual(self._asset_account_balance(increases | increases.exists().reversal_move_ids), 0.0)

    def test_dispose_value_increases_on_the_asset(self):
        currency = self.setup_other_currency('EUR', rates=[('2025-01-01', 2.0), ('2025-03-01', 4.0)])
        asset = self._create_asset(name='Increased', currency_id=currency.id, validate_on='2025-01-15')
        increase = self._increase_on_the_asset(asset, date(2025, 3, 10), 300.0)
        with freeze_time('2025-03-31'):
            asset.set_to_close(disposal_date=date(2025, 3, 31))
        # the gross value leaves the asset account as it came in: 1200 at 2.0, then 300 at 4.0
        self.assertAlmostEqual(self._asset_account_balance(increase), 75.0)
        self.assertAlmostEqual(self._asset_account_balance(asset.disposal_move_id), -675.0)

    def test_smart_buttons_of_the_bill_and_the_category(self):
        self.category.write({'create_from_bill': True, 'asset_per_unit': True})
        other_asset = self._create_asset(validate_on=False)
        bill = self._create_bill(quantity=2.0, price_unit=500.0)
        self.assertEqual(bill.asset_count, 0)
        with freeze_time('2025-01-15'):
            bill.action_post()

        self.assertEqual(bill.asset_count, 2)
        action = bill.action_view_assets()
        self.assertEqual(action['res_model'], 'account.asset.asset')
        self.assertEqual(self.env['account.asset.asset'].search(action['domain']), bill.asset_ids)
        self.assertEqual(action['view_mode'], 'list,kanban,form')

        self.assertEqual(self.category.asset_count, 3, 'the assets of the bill and the one created by hand')
        action = self.category.action_view_assets()
        self.assertEqual(self.env['account.asset.asset'].search(action['domain']), bill.asset_ids | other_asset)
        self.assertEqual(action['context']['default_category_id'], self.category.id)

        single_bill = self._create_bill(price_unit=700.0)
        with freeze_time('2025-01-15'):
            single_bill.action_post()
        action = single_bill.action_view_assets()
        self.assertEqual((action['view_mode'], action['res_id']), ('form', single_bill.asset_ids.id),
                         'a single asset opens in its form')

        empty_category = self.category.copy({'create_from_bill': False})
        self.assertEqual(empty_category.asset_count, 0)

        # the billing users see the button, as they can read the assets
        billing_user = new_test_user(
            self.env, login='asset_buttons', groups='account.group_account_invoice',
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
        self.assertEqual(bill.with_user(billing_user).asset_count, 2)
        # the count of the category has no dependency: drop the one read above, before the single bill
        self.category.invalidate_recordset(['asset_count'])
        self.assertEqual(self.category.with_user(billing_user).asset_count, 4)

    def test_depreciation_expense_account_differs(self):
        with self.assertRaises(ValidationError):
            self.category.account_depreciation_expense_id = self.accumulated_account
        with self.assertRaises(ValidationError):
            self.category.account_depreciation_expense_id = self.asset_account
        # depreciating directly on the asset account stays possible
        self.category.account_depreciation_id = self.asset_account
        self.assertEqual(self.category.account_depreciation_expense_id, self.expense_account)

    def _gross_disposals(self):
        Account = self.env['account.account']
        proceeds = Account.create({'code': '775100', 'name': 'Disposal Proceeds', 'account_type': 'income_other'})
        cost = Account.create({'code': '675100', 'name': 'Disposal Cost', 'account_type': 'expense'})
        self.env.company.write({'asset_disposal_gross': True, 'asset_disposal_proceeds_account_id': proceeds.id,
                                'asset_disposal_cost_account_id': cost.id})
        return proceeds, cost

    def test_sell_booked_gross(self):
        """ With the option, the sale price and the book value are booked apart instead of the gain. """
        proceeds, cost = self._gross_disposals()
        asset = self._create_asset()
        self._autopost('2025-03-31')
        invoice = self.init_invoice('out_invoice', amounts=[1000.0], invoice_date='2025-03-31', post=True)
        revenue_line = invoice.invoice_line_ids
        wizard = self.env['asset.sell'].with_context(active_model='account.asset.asset', active_id=asset.id).create({
            'action': 'sell', 'date': date(2025, 3, 31),
            'sale_invoice_ids': [Command.set(invoice.ids)], 'sale_line_ids': [Command.set(revenue_line.ids)],
        })
        with freeze_time('2025-03-31'):
            wizard.action_confirm()
        self.assertEqual(asset.disposal_result, 100.0)
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 300.0,
            revenue_line.account_id: 1000.0,
            proceeds: -1000.0,
            cost: 900.0,
        })

    def test_dispose_booked_gross(self):
        _proceeds, cost = self._gross_disposals()
        asset = self._create_asset()
        self._autopost('2025-02-28')
        with freeze_time('2025-03-16'):
            asset.set_to_close(disposal_date=date(2025, 3, 16))
        self.assertEqual(self._balances(asset.disposal_move_id), {
            self.asset_account: -1200.0,
            self.accumulated_account: 251.61,
            cost: 948.39,
        })

    def _custom_asset_accounts(self):
        Account = self.env['account.account']
        gross = Account.create({'code': '151101', 'name': 'Custom Asset', 'account_type': 'asset_fixed'})
        accumulated = Account.create({
            'code': '151901', 'name': 'Custom Accumulated Depreciation', 'account_type': 'asset_fixed'})
        expense = Account.create({
            'code': '681101', 'name': 'Custom Depreciation Expense', 'account_type': 'expense_depreciation'})
        journal = self.env['account.journal'].create({
            'name': 'Custom Asset Journal', 'code': 'ASTC', 'type': 'general',
            'company_id': self.env.company.id})
        return gross, accumulated, expense, journal

    def test_asset_accounts_are_independent(self):
        gross, accumulated, expense, journal = self._custom_asset_accounts()
        asset = self._create_asset(validate_on=False)
        other = self._create_asset(validate_on=False)
        asset.write({
            'account_asset_id': gross.id,
            'account_depreciation_id': accumulated.id,
            'account_depreciation_expense_id': expense.id,
            'journal_id': journal.id,
        })
        self.assertEqual(asset.account_asset_id, gross)
        self.assertEqual(other.account_asset_id, self.asset_account)
        self.assertEqual(self.category.account_asset_id, self.asset_account)
        self.assertEqual(self.category.account_depreciation_id, self.accumulated_account)
        self.assertEqual(self.category.account_depreciation_expense_id, self.expense_account)
        self.assertEqual(asset.journal_id, journal)
        self.assertEqual(other.journal_id, self.category.journal_id)
        asset.compute_depreciation_board()
        self.assertEqual(self._balances(self._board(asset)[0]), {accumulated: -100.0, expense: 100.0})
        self.assertEqual(self._board(asset)[0].journal_id, journal)
        # Changing the model's default does not overwrite the explicit per-asset override.
        self.category.account_depreciation_id = self.asset_account
        self.assertEqual(asset.account_depreciation_id, accumulated)
        self.assertEqual(other.account_depreciation_id, self.asset_account)

    def test_custom_accounts_acquisition_and_disposal(self):
        gross, accumulated, expense, journal = self._custom_asset_accounts()
        asset = self._create_asset(
            validate_on=False, account_asset_id=gross.id,
            account_depreciation_id=accumulated.id, account_depreciation_expense_id=expense.id,
            journal_id=journal.id)
        wizard = self.env['asset.acquisition'].create({
            'asset_id': asset.id, 'date': asset.date, 'counterpart_account_id': self.counterpart_account.id})
        self.assertEqual(wizard.asset_account_id, gross)
        wizard.action_create()
        self.assertEqual(asset.acquisition_move_id.journal_id, journal)
        self.assertEqual(self._balances(asset.acquisition_move_id), {gross: 1200.0, self.counterpart_account: -1200.0})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            asset.account_asset_id = self.asset_account
        with freeze_time('2025-01-15'):
            asset.acquisition_move_id.action_post()
            asset.validate()
        with self.assertRaises(UserError), self.env.cr.savepoint():
            asset.account_depreciation_id = self.accumulated_account
        self._autopost('2025-03-31')
        with freeze_time('2025-03-31'):
            asset.set_to_close(disposal_date=date(2025, 3, 31))
        self.assertEqual(asset.disposal_move_id.journal_id, journal)
        self.assertEqual(self._balances(asset.disposal_move_id), {
            gross: -1200.0, accumulated: 300.0, self.loss_account: 900.0,
        })

    def test_custom_accounts_carried_to_value_increase(self):
        gross, accumulated, expense, journal = self._custom_asset_accounts()
        asset = self._create_asset(
            account_asset_id=gross.id, account_depreciation_id=accumulated.id,
            account_depreciation_expense_id=expense.id, journal_id=journal.id)
        self._autopost('2025-02-28')
        with freeze_time('2025-02-28'):
            self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=1300.0,
                         increase_counterpart_account_id=self.counterpart_account.id)
        child = asset.children_ids
        self.assertEqual(child.account_asset_id, gross)
        self.assertEqual(child.account_depreciation_id, accumulated)
        self.assertEqual(child.account_depreciation_expense_id, expense)
        self.assertEqual(child.journal_id, journal)
        self.assertEqual(self._balances(child.increase_move_id), {gross: 300.0, self.counterpart_account: -300.0})
        self.assertEqual(self._balances(self._board(child)[0]), {accumulated: -30.0, expense: 30.0})

    def test_acquisition_entry_on_request(self):
        """ An asset entered by hand gets the entry of its gross value on request, once; the board is
        unchanged. """
        asset = self._create_asset(validate_on='2025-03-15')
        board = self._board(asset).mapped('asset_depreciation_amount')
        self.assertTrue(asset.can_create_acquisition)
        wizard = self.env['asset.acquisition'].with_context(
            active_model='account.asset.asset', active_id=asset.id).create(
            {'counterpart_account_id': self.counterpart_account.id})
        self.assertEqual(wizard.date, date(2025, 1, 1))
        move = self.env['account.move'].browse(wizard.action_create()['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(self._balances(move), {self.asset_account: 1200.0, self.counterpart_account: -1200.0})
        self.assertEqual(asset.acquisition_move_id, move)
        self.assertFalse(asset.can_create_acquisition)
        with self.assertRaises(UserError):
            asset._create_acquisition_move(date(2025, 1, 1), self.counterpart_account)
        self.assertEqual(self._board(asset).mapped('asset_depreciation_amount'), board)
        # an asset of a bill is already in the books
        bill = self.init_invoice('in_invoice', amounts=[500.0], invoice_date='2025-01-10', post=True)
        self.assertFalse(self._create_asset(invoice_id=bill.id).can_create_acquisition)

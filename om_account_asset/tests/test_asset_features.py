from datetime import date

from lxml import etree

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestAssetFeatures(AccountTestInvoicingCommon):
    """ Pause, re-evaluation and cancellation of an asset on its depreciation board. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.asset_account = Account.create({'code': 'FEAT1', 'name': 'Equipment', 'account_type': 'asset_fixed'})
        cls.accumulated_account = Account.create({
            'code': 'FEAT2', 'name': 'Accumulated Depreciation', 'account_type': 'asset_fixed'})
        cls.expense_account = Account.create({
            'code': 'FEAT3', 'name': 'Depreciation Expense', 'account_type': 'expense_depreciation'})
        cls.counterpart_account = Account.create({
            'code': 'FEAT4', 'name': 'Revaluation Reserve', 'account_type': 'equity'})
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

    def _create_asset(self, **vals):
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
        asset.validate()
        return asset

    def _board(self, asset):
        return asset.depreciation_line_ids.sorted(lambda line: (line.depreciation_date, line.id))

    def _book_until(self, asset, day):
        self._board(asset).filtered(lambda line: not line.move_check and line.depreciation_date <= day).create_move()

    def _booked(self, asset):
        """ What the posted journal entries of the board depreciate, from the accumulated depreciation account. """
        moves = asset.depreciation_line_ids.move_id.filtered(lambda move: move.state == 'posted')
        return -sum(moves.line_ids.filtered(lambda line: line.account_id == self.accumulated_account).mapped('balance'))

    def test_bookkeeper_posts_and_cancels_the_entries(self):
        """ The entries change the state of their asset, which a bookkeeper cannot change by hand. """
        bookkeeper = new_test_user(self.env, 'asset_bookkeeper', groups='account.group_account_user')
        asset = self._create_asset()
        self._book_until(asset, date(2025, 11, 30))
        self.category.open_asset = False  # the entry is created as a draft
        self._book_until(asset, date(2025, 12, 31))
        last = self._board(asset)[-1].move_id.with_user(bookkeeper)
        self.assertEqual(last.state, 'draft')
        last.button_cancel()
        self.assertEqual(last.state, 'cancel')
        last.button_draft()
        last.action_post()
        self.assertEqual(asset.state, 'close')

    def test_disposed_asset_has_no_book_value(self):
        self.category.account_asset_loss_id = self.expense_account
        asset = self._create_asset(salvage_value=100.0)
        asset.dispose(disposal_date=date(2025, 3, 16))
        self.assertEqual((asset.value_residual, asset.book_value), (0.0, 0.0))

    def test_period_of_zero_months_is_refused(self):
        with self.assertRaises(ValidationError):
            self._create_asset(method_period=0)
        with self.assertRaises(ValidationError):
            self.category.method_period = 0

    def test_standard_categories_suggest_no_wrong_account(self):
        wizard = self.env['asset.standard.categories'].new({})
        self.assertIn('depreciation', wizard.account_depreciation_id.name.lower())
        self.assertNotIn('depreciation', wizard.account_asset_id.name.lower())
        Account = self.env['account.account']
        Account.search([('account_type', '=', 'asset_fixed')]).name = 'Fixed'
        Account.search([('account_type', '=', 'expense_depreciation')]).account_type = 'expense'
        wizard = self.env['asset.standard.categories'].new({})
        self.assertFalse(wizard.account_depreciation_id or wizard.account_depreciation_expense_id)

    def test_views_follow_the_rights_of_the_user(self):
        def nodes(user, view, xpath):
            view = self.env.ref('om_account_asset.%s' % view)
            arch = self.env[view.model].with_user(user).get_view(view.id, 'form')['arch']
            return etree.fromstring(arch).xpath(xpath)

        administrator = new_test_user(self.env, 'asset_administrator', groups='account.group_account_manager')
        bookkeeper = new_test_user(self.env, 'asset_reader', groups='account.group_account_user')
        self.assertFalse(nodes(bookkeeper, 'view_account_asset_asset_form', '//header//button'))
        self.assertTrue(nodes(administrator, 'view_account_asset_asset_form', "//header//button[@name='validate']"))
        analytic = "//field[@name='analytic_distribution']"
        for view in ('view_account_asset_asset_form', 'view_account_asset_category_form'):
            self.assertFalse(nodes(administrator, view, analytic))
        administrator.groups_id += self.env.ref('analytic.group_analytic_accounting')
        for view in ('view_account_asset_asset_form', 'view_account_asset_category_form'):
            self.assertTrue(nodes(administrator, view, analytic))
        for wizard in ('asset.sell', 'asset.modify', 'asset.depreciation.confirmation.wizard'):
            self.assertTrue(self.env[wizard].with_user(administrator).check_access_rights('create', raise_exception=False))
        menu = self.env.ref('om_account_asset.menu_asset_depreciation_confirmation_wizard')
        visible_ids = self.env['ir.ui.menu'].with_user(administrator)._visible_menu_ids()
        while menu:
            self.assertIn(menu.id, visible_ids)
            menu = menu.parent_id

    def test_pause_resume(self):
        asset = self._create_asset()
        self._book_until(asset, date(2025, 2, 28))

        asset.pause(date(2025, 3, 16))
        self.assertEqual(asset.state, 'paused')
        board = self._board(asset)
        # the running period is depreciated up to the pause, the later lines are removed
        self.assertEqual(board[-1].depreciation_date, date(2025, 3, 16))
        self.assertEqual(board[-1].amount, 51.61)  # 16 days of the 31 days period
        self.assertEqual(len(board), 3)

        asset.resume(date(2025, 5, 16))
        self.assertEqual(asset.state, 'open')
        board = self._board(asset).filtered(lambda line: line.depreciation_date > date(2025, 3, 16))
        # May 16th to 31st, 8 months, and the rest of the life added by the 2 months on hold
        self.assertEqual(board[0].depreciation_date, date(2025, 5, 31))
        self.assertEqual(board[0].amount, 51.61)
        self.assertEqual(board[1].amount, 100.0)
        self.assertEqual(board[-1].depreciation_date, date(2026, 2, 28))
        self.assertAlmostEqual(sum(board.mapped('amount')), 948.39)
        self.assertEqual(board[-1].remaining_value, 0.0)
        # computing the board again keeps the time on hold
        amounts = self._board(asset).mapped('amount')
        asset.compute_depreciation_board()
        self.assertEqual(self._board(asset).mapped('amount'), amounts)

    def test_pause_before_lock_date(self):
        asset = self._create_asset()
        self._book_until(asset, date(2025, 3, 31))
        self.env.company.fiscalyear_lock_date = date(2025, 3, 31)
        with self.assertRaises(UserError):
            asset.pause(date(2025, 3, 16))

    def test_paused_asset_is_booked_up_to_its_pause_only(self):
        """ The generation of the entries books the lines of a paused asset up to its pause date, once, and
        nothing after it until it is resumed. """
        asset = self._create_asset()
        self._book_until(asset, date(2025, 2, 28))
        asset.pause(date(2025, 3, 16))
        self.env['account.asset.asset'].compute_generated_entries(date(2025, 12, 31))
        self.env['account.asset.asset'].compute_generated_entries(date(2025, 12, 31))
        self.assertEqual(asset.state, 'paused')
        self.assertTrue(all(self._board(asset).mapped('move_check')))
        self.assertEqual(len(asset.depreciation_line_ids.move_id), 3)
        self.assertAlmostEqual(self._booked(asset), 251.61)
        self.assertAlmostEqual(asset.value_residual, 948.39)
        with self.assertRaises(UserError):
            asset.pause(date(2025, 4, 1))

    def _modify(self, asset, **vals):
        wizard = self.env['asset.modify'].with_context(active_id=asset.id).create({
            'name': 'Re-evaluation',
            'method_number': asset.method_number,
            'method_period': asset.method_period,
            'change_value': True,
            **vals,
        })
        wizard.modify()
        return wizard

    def test_modify_value_decrease(self):
        asset = self._create_asset()
        self._book_until(asset, date(2025, 2, 28))
        self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=600.0)

        revaluation = asset.depreciation_line_ids.filtered('revaluation')
        self.assertEqual(revaluation.amount, 400.0)
        self.assertEqual(revaluation.move_id.state, 'posted')
        self.assertEqual(asset.value_residual, 600.0)
        planned = self._board(asset).filtered(lambda line: not line.move_check)
        self.assertEqual(planned.mapped('amount'), [60.0] * 10)
        # the impairment is booked on the depreciation accounts, the depreciation stays whole
        self.assertAlmostEqual(self._booked(asset), 600.0)
        self.assertAlmostEqual(sum(self._board(asset).mapped('amount')), 1200.0)

    def test_modify_value_increase(self):
        asset = self._create_asset()
        self._book_until(asset, date(2025, 2, 28))
        self._modify(asset, date=date(2025, 2, 28), new_depreciable_value=1300.0,
                     increase_counterpart_account_id=self.counterpart_account.id)

        self.assertEqual(asset.value, 1500.0)
        self.assertEqual(asset.value_residual, 1300.0)
        planned = self._board(asset).filtered(lambda line: not line.move_check)
        self.assertEqual(planned.mapped('amount'), [130.0] * 10)
        balances = {line.account_id: line.balance for line in asset.increase_move_ids.line_ids}
        self.assertEqual(balances, {self.asset_account: 300.0, self.counterpart_account: -300.0})
        self.assertEqual(asset.increase_move_ids.state, 'posted')
        # the increase is one of the entries of the asset
        self.assertEqual(asset.entry_count, len(asset.depreciation_line_ids.move_id) + 1)
        self.assertIn(asset.increase_move_ids.id, asset.open_entries()['domain'][0][2])

    def test_modify_without_new_value_keeps_the_entries(self):
        """ Modify Depreciation without the change of value creates no entry and keeps the board as before. """
        asset = self._create_asset()
        amounts = self._board(asset).mapped('amount')
        wizard = self.env['asset.modify'].with_context(active_id=asset.id).create({
            'name': 'Same', 'method_number': 12, 'method_period': 1, 'new_depreciable_value': 10.0})
        wizard.modify()
        self.assertEqual(self._board(asset).mapped('amount'), amounts)
        self.assertFalse(asset.depreciation_line_ids.move_id | asset.increase_move_ids)
        self.assertEqual(asset.value, 1200.0)

    def test_cancel_asset(self):
        asset = self._create_asset()
        self._book_until(asset, date(2025, 3, 31))
        drafts = self._board(asset)[3:5]
        drafts.create_move(post_move=False)
        posted = asset.depreciation_line_ids.move_id.filtered(lambda move: move.state == 'posted')
        draft_moves = drafts.move_id
        self.env.company.fiscalyear_lock_date = date(2025, 1, 31)

        asset.set_to_cancelled()

        self.assertEqual(asset.state, 'cancelled')
        # no posted entry is deleted: they are all reversed, the draft ones are deleted
        self.assertEqual(posted.exists(), posted)
        self.assertEqual(len(posted.reversal_move_id), 3)
        self.assertFalse(draft_moves.exists())
        self.assertTrue(all(move.date > date(2025, 1, 31) for move in posted.reversal_move_id))
        # the depreciation booked and its reversal cancel out
        moves = posted | posted.reversal_move_id
        self.assertAlmostEqual(sum(moves.line_ids.filtered(
            lambda line: line.account_id == self.accumulated_account).mapped('balance')), 0.0)
        self.assertEqual(asset.depreciation_line_ids, self._board(asset).filtered('move_id'))
        # a cancelled asset is not depreciated any more
        self.env['account.asset.asset'].compute_generated_entries(date(2026, 12, 31))
        self.assertEqual(len(asset.depreciation_line_ids), 3)

    def test_depreciation_schedule(self):
        running = self._create_asset(name='Running', date=date(2024, 7, 1))
        self._book_until(running, date(2025, 12, 31))
        sold = self._create_asset(name='Sold')
        self._book_until(sold, date(2025, 3, 31))
        sold.dispose(date(2025, 3, 31))
        imported = self._create_asset(name='Imported', date=date(2024, 7, 1), opening_depreciation=600.0)
        self._book_until(imported, date(2025, 3, 31))
        self._modify(imported, date=date(2025, 3, 31), new_depreciable_value=500.0,
                     increase_counterpart_account_id=self.counterpart_account.id)
        self._book_until(imported, date(2025, 12, 31))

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
        # the disposal depreciates what is left of the asset
        self.assertDictEqual({key: lines[sold][key] for key in movement_keys}, {
            'cost_opening': 0.0, 'cost_additions': 1200.0, 'cost_disposals': 1200.0, 'cost_closing': 0.0,
            'depreciation_opening': 0.0, 'depreciation_acquired': 0.0, 'depreciation_charge': 1200.0,
            'depreciation_disposals': 1200.0, 'depreciation_closing': 0.0, 'nbv_opening': 0.0, 'nbv_closing': 0.0,
        })
        self.assertTrue(lines[sold]['is_disposed'])
        # the depreciation at import is depreciation before the asset date, a value increase an addition
        self.assertEqual(lines[imported]['cost_opening'], 1200.0)
        self.assertEqual(lines[imported]['cost_additions'], 200.0)
        self.assertEqual(lines[imported]['depreciation_opening'], 600.0)
        self.assertEqual(lines[imported]['depreciation_charge'], 800.0)
        self.assertEqual(lines[imported]['nbv_closing'], imported.book_value)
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

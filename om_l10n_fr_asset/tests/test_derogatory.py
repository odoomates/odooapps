import re
from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestDerogatoryDepreciation(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.asset_account = Account.create({
            'code': '218300', 'name': 'Office Equipment', 'account_type': 'asset_fixed'})
        cls.accumulated_account = Account.create({
            'code': '281830', 'name': 'Depreciation of Office Equipment', 'account_type': 'asset_fixed'})
        cls.expense_account = Account.create({
            'code': '681120', 'name': 'Depreciation Expense', 'account_type': 'expense_depreciation'})
        cls.env.company._create_derogatory_accounts()
        cls.derogatory_account = cls.env.company._get_derogatory_account('derogatory')
        cls.allowance_account = cls.env.company._get_derogatory_account('expense')
        cls.reversal_account = cls.env.company._get_derogatory_account('income')
        cls.gain_account = Account.create({'code': '775100', 'name': 'Gain', 'account_type': 'income_other'})
        cls.loss_account = Account.create({'code': '675100', 'name': 'Loss', 'account_type': 'expense'})
        cls.env.company.write({
            'asset_gain_account_id': cls.gain_account.id,
            'asset_loss_account_id': cls.loss_account.id,
            'fiscalyear_last_month': '12',
            'fiscalyear_last_day': 31,
        })
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Office Equipment',
            'type': 'purchase',
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': cls.asset_account.id,
            'account_depreciation_id': cls.accumulated_account.id,
            'account_depreciation_expense_id': cls.expense_account.id,
            'method_number': 5,
            'method_period': 12,
            'prorata': True,
            'date_first_depreciation': 'last_day_period',
            'derogatory': True,
            'fiscal_method': 'degressive',
            'fiscal_duration': 5,
        })

    def _create_asset(self, validate_on='2025-04-15', **vals):
        asset = self.env['account.asset.asset'].create({
            'name': 'Printer',
            'category_id': self.category.id,
            **self.env['account.asset.asset'].onchange_category_id_values(self.category.id)['value'],
            'value': 10000.0,
            'date': date(2025, 4, 1),
            **vals,
        })
        if validate_on:
            with freeze_time(validate_on):
                asset.validate()
        return asset

    def _autopost(self, until):
        with freeze_time(until):
            self.env['account.move'].search([
                ('state', '=', 'draft'), ('auto_post', '!=', 'no'), ('date', '<=', until),
            ])._post()

    def _balance(self, account, asset=None):
        lines = self.env['account.move.line'].search([
            ('account_id', '=', account.id), ('parent_state', '=', 'posted'),
            ('company_id', '=', (asset.company_id if asset else self.env.company).id),
        ])
        return round(sum(lines.mapped('balance')), 2)

    def _changes(self, asset):
        return [(line.date, line.amount) for line in asset.derogatory_line_ids if line.amount]

    def test_non_depreciable_category_refuses_derogatory(self):
        category = self.category.copy({
            'name': 'Refundable Deposit',
            'method': 'none',
            'derogatory': False,
            'account_depreciation_id': False,
            'account_depreciation_expense_id': False,
        })
        self.assertFalse(category.derogatory)

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            category.derogatory = True

    def _create_construction_asset(self, validate_on='2025-10-01'):
        category = self.category.copy({
            'name': 'Under Construction',
            'method': 'none',
            'derogatory': False,
            'account_depreciation_id': False,
            'account_depreciation_expense_id': False,
        })
        vals = self.env['account.asset.asset'].onchange_category_id_values(
            category.id)['value']
        vals.update({
            'name': 'Building Under Construction',
            'category_id': category.id,
            'value': 50000.0,
            'date': date(2025, 10, 1),
        })
        return self._create_asset(validate_on=validate_on, **vals)

    def test_non_depreciable_asset_refuses_derogatory(self):
        asset = self._create_construction_asset(validate_on=False)
        self.assertEqual(asset.method, 'none')
        self.assertFalse(asset.derogatory)

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            asset.derogatory = True

    def test_activation_starts_fiscal_plan_on_service_date(self):
        asset = self._create_construction_asset()
        service_date = date(2026, 6, 1)

        with freeze_time('2026-06-01'):
            asset.activate_depreciation(service_date, self.category)

        self.assertTrue(asset.derogatory)
        self.assertEqual(asset.fiscal_start_date, service_date)

        self.assertFalse(asset.derogatory_move_ids.filtered(
            lambda m: m.date < service_date
            and m.state != 'cancel'))

        self.assertAlmostEqual(
            sum(amount for start, end, amount
                in asset._get_fiscal_plan()),
            50000.0,
        )

    def test_activation_of_increase_fiscal_plan(self):
        asset = self._create_construction_asset()
        service_date = date(2026, 6, 1)

        with freeze_time('2026-03-01'):
            asset._create_value_increase(
                date(2026, 3, 1),
                20000.0,
                self.loss_account,
            )

        increase = asset.children_ids
        self.assertEqual(len(increase), 1)
        self.assertEqual(increase.method, 'none')
        self.assertFalse(increase.derogatory)

        with freeze_time('2026-06-01'):
            asset.activate_depreciation(service_date, self.category)

        assets = asset | increase
        self.assertEqual(increase.category_id, self.category)

        self.assertTrue(all(
            record.method != 'none' for record in assets
        ))

        self.assertFalse(assets.mapped('derogatory_move_ids').filtered(
            lambda m: m.date < service_date
            and m.state != 'cancel'))

        fiscal_assets = assets.filtered('derogatory')

        for record in fiscal_assets:
            self.assertEqual(record.fiscal_start_date, service_date)

        self.assertAlmostEqual(
            sum(
                amount
                for record in fiscal_assets
                for start, end, amount in record._get_fiscal_plan()
            ),
            70000.0,
        )

    def test_default_fiscal_method_is_linear(self):
        for model in ('account.asset.category', 'account.asset.asset'):
            with self.subTest(model=model):
                defaults = self.env[model].default_get(['fiscal_method'])
                self.assertEqual(defaults['fiscal_method'], 'linear')

    def test_imported_fiscal_depreciation_by_year(self):
        """ Imported fiscal depreciation does not inflate the first displayed fiscal year. """
        asset = self._create_asset(
            validate_on=False, value=12000.0, date=date(2025, 1, 1),
            method='linear', method_time='number', method_number=5,
            method_period=12, prorata=False,
            date_first_depreciation='last_day_period',
            opening_depreciation=2400.0,
            derogatory=True, fiscal_method='linear', fiscal_duration=3,
            fiscal_coefficient=0.0, fiscal_start_date=date(2025, 1, 1),
            fiscal_value=12000.0, derogatory_opening_balance=1600.0,
        )
        asset.compute_depreciation_board()
        rows = asset._compute_derogatory_rows(running=1600.0)
        self.assertEqual(
            [(
                row['date'], row['accounting_amount'], row['fiscal_amount'],
                row['accounting_cumulative'], row['fiscal_cumulative'],
                row['amount'], row['derogatory_balance'],
            ) for row in rows],
            [
                (date(2026, 12, 31), 2400.0, 4000.0, 4800.0, 8000.0, 1600.0, 3200.0),
                (date(2027, 12, 31), 2400.0, 4000.0, 7200.0, 12000.0, 1600.0, 4800.0),
                (date(2028, 12, 31), 2400.0, 0.0, 9600.0, 12000.0, -2400.0, 2400.0),
                (date(2029, 12, 31), 2400.0, 0.0, 12000.0, 12000.0, -2400.0, 0.0),
            ],
        )

    def test_imported_fiscal_depreciation_mid_year(self):
        """ The first fiscal year excludes earlier years, including on a mid-year import. """
        asset = self._create_asset(
            validate_on=False, value=12000.0, date=date(2025, 1, 1),
            method='linear', method_time='number', method_number=60,
            method_period=1, prorata=False,
            date_first_depreciation='last_day_period',
            opening_depreciation=3600.0,
            derogatory=True, fiscal_method='linear', fiscal_duration=3,
            fiscal_coefficient=0.0, fiscal_start_date=date(2025, 1, 1),
            fiscal_value=12000.0, derogatory_opening_balance=2400.0,
        )
        asset.compute_depreciation_board()
        row = asset._compute_derogatory_rows(running=2400.0)[0]
        self.assertEqual(row['date'], date(2026, 12, 31))
        self.assertEqual(row['fiscal_amount'], 4000.0)
        self.assertEqual(row['fiscal_cumulative'], 8000.0)
        self.assertEqual(row['accounting_amount'], 1200.0)
        self.assertEqual(row['accounting_cumulative'], 4800.0)
        self.assertEqual(row['amount'], 800.0)
        self.assertEqual(row['derogatory_balance'], 3200.0)

    def test_category_defaults(self):
        """ The PCG accounts are found once created, the coefficient follows the French duration brackets. """
        self.assertEqual(self.category.derogatory_account_id, self.derogatory_account)
        self.assertEqual(self.category.derogatory_expense_account_id, self.allowance_account)
        self.assertEqual(self.category.derogatory_income_account_id, self.reversal_account)
        self.assertTrue(self.derogatory_account.code.startswith('145'))
        self.assertTrue(self.allowance_account.code.startswith('6872'))
        self.assertTrue(self.reversal_account.code.startswith('7872'))
        accounts = self.env['account.account'].search([('code', '=like', '6872%')])
        self.env.company._create_derogatory_accounts()
        self.assertEqual(self.env['account.account'].search([('code', '=like', '6872%')]), accounts)
        for years, coefficient in ((3, 1.25), (4, 1.25), (5, 1.75), (6, 1.75), (7, 2.25), (10, 2.25)):
            self.category.fiscal_duration = years
            self.assertEqual(self.category.fiscal_coefficient, coefficient)
        self.category.fiscal_method = 'linear'
        self.assertEqual(self.category.fiscal_coefficient, 0.0)
        with self.assertRaises(ValidationError):
            self.category.write({'fiscal_method': 'degressive', 'fiscal_duration': 2})

    def test_linear_accounting_degressive_fiscal(self):
        """ Allowances while the degressive plan is ahead, then reversals: 145 is back to zero at the end. """
        asset = self._create_asset()
        self.assertEqual([round(amount, 2) for dummy, dummy, amount in asset._get_fiscal_plan()],
                         [2625.0, 2581.25, 1677.81, 1557.97, 1557.97])
        self.assertEqual([line.accounting_amount for line in asset.derogatory_line_ids],
                         [1500.0, 2000.0, 2000.0, 2000.0, 2000.0, 500.0])
        self.assertEqual(self._changes(asset), [
            (date(2025, 12, 31), 1125.0),
            (date(2026, 12, 31), 581.25),
            (date(2027, 12, 31), -322.19),
            (date(2028, 12, 31), -442.03),
            (date(2029, 12, 31), -442.03),
            (date(2030, 12, 31), -500.0),
        ])
        allowance = asset.derogatory_line_ids[0].move_id
        self.assertEqual(allowance.journal_id, self.category.journal_id)
        self.assertEqual(allowance.line_ids.filtered(lambda rec: rec.debit).account_id, self.allowance_account)
        self.assertEqual(allowance.line_ids.filtered(lambda rec: rec.credit).account_id, self.derogatory_account)
        reversal = asset.derogatory_line_ids[2].move_id
        self.assertEqual(reversal.line_ids.filtered(lambda rec: rec.debit).account_id, self.derogatory_account)
        self.assertEqual(reversal.line_ids.filtered(lambda rec: rec.credit).account_id, self.reversal_account)

        self._autopost('2026-01-01')
        self.assertEqual(asset.derogatory_balance, 1125.0)
        self.assertEqual(self._balance(self.derogatory_account), -1125.0)
        self._autopost('2031-01-01')
        self.assertEqual(asset.state, 'close')
        self.assertEqual(asset.derogatory_balance, 0.0)
        self.assertEqual(self._balance(self.derogatory_account), 0.0)
        self.assertEqual(self._balance(self.allowance_account), 1706.25)
        self.assertEqual(self._balance(self.reversal_account), -1706.25)
        self.assertEqual(self._balance(self.accumulated_account), -10000.0)

    def test_same_plan_no_entries(self):
        """ A linear fiscal plan over the accounting duration books nothing, whatever the rounding of the board. """
        for vals in ({'method_period': 1, 'method_number': 60},
                     {'method_period': 1, 'method_number': 60, 'prorata_computation_type': 'daily_computation'},
                     {'method_period': 12, 'method_number': 5}):
            asset = self._create_asset(value=1234.57, date=date(2025, 2, 17), fiscal_method='linear', **vals)
            self.assertTrue(asset.derogatory_line_ids)
            self.assertFalse(asset.derogatory_move_ids)
            self.assertFalse(any(asset.derogatory_line_ids.mapped('amount')))

    def test_fiscal_plan_uses_actual_depreciation_start(self):
        if 'depreciation_start_date' not in self.env['account.asset.asset']._fields:
            self.skipTest("Independent depreciation start date is not available")
        service_date = date(2025, 7, 1)
        asset = self._create_asset(
            validate_on=False, fiscal_method='linear', depreciation_start_date=service_date,
            fiscal_start_date=date(2025, 4, 1),
        )
        self.assertFalse(asset._is_fiscal_plan_accounting_plan())
        row = asset._compute_derogatory_rows(running=0.0)[0]
        self.assertEqual(row['fiscal_amount'], 1500.0)
        self.assertEqual(row['accounting_amount'], 1000.0)
        self.assertEqual(row['amount'], 500.0)
        asset.fiscal_start_date = service_date
        self.assertTrue(asset._is_fiscal_plan_accounting_plan())

    def test_derogatory_entry_uses_asset_journal(self):
        if self.env['account.asset.asset']._fields['journal_id'].related:
            self.skipTest("Asset-specific journals are not available")
        journal = self.env['account.journal'].create({
            'name': 'Asset Depreciation Test',
            'type': 'general',
            'code': 'ADPT',
            'company_id': self.env.company.id,
        })
        asset = self._create_asset(validate_on=False, journal_id=journal.id)
        self.assertEqual(asset.journal_id, journal)
        self.assertNotEqual(asset.journal_id, self.category.journal_id)
        for amount in (100.0, -100.0):
            vals = asset._prepare_derogatory_move_vals(amount, date(2025, 12, 31))
            self.assertEqual(vals['journal_id'], journal.id)

    def test_accounting_faster_no_entries(self):
        """ The derogatory depreciation is never negative: an accounting depreciation faster than the fiscal plan
        books nothing (the excess is a tax adjustment outside the books). """
        asset = self._create_asset(method_number=3, fiscal_method='linear', fiscal_duration=5)
        self.assertTrue(asset.derogatory_line_ids)
        self.assertFalse(asset.derogatory_move_ids)
        self.assertEqual(set(asset.derogatory_line_ids.mapped('derogatory_balance')), {0.0})

    def test_without_derogatory(self):
        """ Assets without the option depreciate exactly as before and get no fiscal plan. """
        asset = self._create_asset(derogatory=False)
        self.assertFalse(asset.derogatory_line_ids)
        self.assertFalse(asset.derogatory_move_ids)
        self.assertEqual([move.asset_depreciation_amount for move in asset._get_board_moves().sorted('date')],
                         [1500.0, 2000.0, 2000.0, 2000.0, 2000.0, 500.0])

    def test_prorata_first_year(self):
        """ Linear: prorata temporis from the service date; degressive: from the first day of its month. """
        asset = self._create_asset(value=3600.0, date=date(2025, 4, 15), fiscal_method='linear', fiscal_duration=3)
        first = asset.derogatory_line_ids[0]
        # 8 months and 16 days of 30 out of 36 months, and out of 60 months for the board
        self.assertEqual(first.fiscal_amount, 853.33)
        self.assertEqual(first.accounting_amount, 512.0)
        self.assertEqual(first.amount, 341.33)
        self.assertEqual(sum(asset.derogatory_line_ids.mapped('fiscal_amount')), 3600.0)
        self.assertEqual(sum(asset.derogatory_line_ids.mapped('amount')), 0.0)

        degressive = self._create_asset(date=date(2025, 4, 15), validate_on=False)
        self.assertEqual(degressive._get_fiscal_plan()[0], (date(2025, 1, 1), date(2025, 12, 31), 2625.0))

    def _derogatory_lines(self, move):
        """ (account code, balance) of the derogatory lines of an entry, in their order. """
        prefixes = {self.derogatory_account: '145', self.allowance_account: '6872', self.reversal_account: '7872'}
        return [(prefixes[line.account_id], line.balance) for line in move.line_ids if line.account_id in prefixes]

    def test_disposal_reverses_balance(self):
        """ Disposal while the gap narrows: the part of the year up to the disposal is a reversal, then the balance
        left is reversed; the later years are dropped and 145 ends at zero. """
        asset = self._create_asset()
        self._autopost('2027-06-30')
        self.assertEqual(asset.derogatory_balance, 1706.25)
        with self.assertRaises(UserError):
            with freeze_time('2027-07-01'):
                asset._dispose_partially(date(2027, 6, 30), 0.5)
        with freeze_time('2027-07-01'):
            asset.set_to_close(disposal_date=date(2027, 6, 30))
        disposal = asset.disposal_move_id
        # fiscal 2625 + 2581.25 + 1677.81 * 6 / 12 = 6045.16, accounting 1500 + 2000 + 1000 = 4500
        self.assertEqual(self._derogatory_lines(disposal), [
            ('145', 161.09), ('7872', -161.09),
            ('145', 1545.16), ('7872', -1545.16),
        ])
        self.assertEqual(disposal.derogatory_amount, -1706.25)
        year, left = asset.derogatory_line_ids.filtered(
            lambda rec: rec.move_id == disposal).sorted('line_type', reverse=True)
        self.assertEqual((year.line_type, year.date_from, year.date), ('year', date(2027, 1, 1), date(2027, 6, 30)))
        self.assertEqual((year.fiscal_amount, year.accounting_amount, year.reversal, year.derogatory_balance),
                         (838.91, 1000.0, 161.09, 1545.16))
        self.assertEqual((left.line_type, left.reversal, left.derogatory_balance), ('disposal', 1545.16, 0.0))
        self.assertFalse(asset.derogatory_move_ids.filtered(lambda m: m.state == 'draft' and m != disposal))
        self.assertFalse(asset.derogatory_line_ids.filtered(lambda rec: rec.date > date(2027, 6, 30)))
        with freeze_time('2027-07-01'):
            disposal._post(soft=False)
        self.assertEqual(asset.derogatory_balance, 0.0)
        self.assertEqual(self._balance(self.derogatory_account), 0.0)
        self.assertEqual(self._balance(self.allowance_account), 1706.25)
        self.assertEqual(self._balance(self.reversal_account), -1706.25)

    def test_disposal_allowance_part_year(self):
        """ Disposal while the fiscal plan is still ahead: the part of the year up to the disposal is an allowance
        on 6872, then the whole balance is reversed on 7872. """
        asset = self._create_asset()
        self._autopost('2026-06-30')
        self.assertEqual(asset.derogatory_balance, 1125.0)
        with freeze_time('2026-07-01'):
            asset.set_to_close(disposal_date=date(2026, 6, 30))
            asset.disposal_move_id._post(soft=False)
        # fiscal 2625 + 2581.25 * 6 / 12 = 3915.63, accounting 1500 + 1000 = 2500
        self.assertEqual(self._derogatory_lines(asset.disposal_move_id), [
            ('6872', 290.63), ('145', -290.63),
            ('145', 1415.63), ('7872', -1415.63),
        ])
        self.assertEqual(asset.derogatory_balance, 0.0)
        self.assertEqual(self._balance(self.derogatory_account), 0.0)
        self.assertEqual(self._balance(self.allowance_account), 1415.63)
        self.assertEqual(self._balance(self.reversal_account), -1415.63)

    def test_disposal_book_ahead(self):
        """ Book depreciation ahead of the fiscal plan at the disposal: 145 goes back to zero, never below. """
        asset = self._create_asset(method_number=3, fiscal_method='linear', fiscal_duration=5)
        self._autopost('2026-06-30')
        with freeze_time('2026-07-01'):
            asset.set_to_close(disposal_date=date(2026, 6, 30))
        self.assertFalse(self._derogatory_lines(asset.disposal_move_id))
        self.assertEqual(asset.derogatory_balance, 0.0)

    def test_lock_date(self):
        """ The allowance of a locked fiscal year is posted on the first open day, as the depreciation entries. """
        self.env.company.fiscalyear_lock_date = date(2024, 12, 31)
        asset = self._create_asset(date=date(2024, 4, 1), validate_on='2025-02-15')
        first = asset.derogatory_line_ids[0]
        self.assertEqual(first.date, date(2024, 12, 31))
        self.assertEqual(first.amount, 1125.0)
        self.assertEqual(first.move_id.state, 'posted')
        self.assertGreater(first.move_id.date, date(2024, 12, 31))
        self.assertEqual(asset.derogatory_balance, 1125.0)
        with self.assertRaises(UserError):
            asset.set_to_close(disposal_date=date(2024, 12, 1))

    def test_reversed_entry_taken_again(self):
        """ A reversed allowance is booked again by the next entry of the fiscal plan. """
        asset = self._create_asset()
        self._autopost('2026-01-01')
        first = asset.derogatory_line_ids[0].move_id
        with freeze_time('2026-01-02'):
            first._reverse_moves(cancel=True)
        self.assertEqual(asset.derogatory_balance, 0.0)
        self.assertEqual(asset.derogatory_line_ids.filtered(lambda rec: rec.date == date(2026, 12, 31)).amount, 1706.25)
        self._autopost('2031-01-01')
        self.assertEqual(self._balance(self.derogatory_account), 0.0)

    def test_value_change_refused(self):
        asset = self._create_asset()
        wizard = self.env['asset.modify'].with_context(active_id=asset.id).create({
            'asset_id': asset.id, 'note': 'Impairment', 'date': date(2025, 6, 30), 'method_number': 5})
        wizard.new_depreciable_value = wizard.value_at_date - 1000.0
        with freeze_time('2025-07-01'), self.assertRaises(UserError):
            wizard.modify()

    def test_multi_company(self):
        """ Each company books on its own accounts, an account of another company is refused. """
        company = self.setup_other_company(name='Company FR 2')['company']
        company.write({'asset_gain_account_id': False})
        company._create_derogatory_accounts()
        category = self.env['account.asset.category'].with_company(company).create({
            'name': 'Machines',
            'company_id': company.id,
            'type': 'purchase',
            'journal_id': self.env['account.journal'].search(
                [('company_id', '=', company.id), ('type', '=', 'general')], limit=1).id,
            'account_asset_id': self.env['account.account'].with_company(company).create(
                {'code': '215400', 'name': 'Machines', 'account_type': 'asset_fixed', 'company_ids': company.ids}).id,
            'account_depreciation_id': self.env['account.account'].with_company(company).create(
                {'code': '281540', 'name': 'Dep. Machines', 'account_type': 'asset_fixed',
                 'company_ids': company.ids}).id,
            'account_depreciation_expense_id': self.env['account.account'].with_company(company).create(
                {'code': '681150', 'name': 'Dep. Expense', 'account_type': 'expense_depreciation',
                 'company_ids': company.ids}).id,
            'method_number': 5,
            'method_period': 12,
            'prorata': True,
            'date_first_depreciation': 'last_day_period',
            'derogatory': True,
            'fiscal_method': 'degressive',
            'fiscal_duration': 5,
        })
        self.assertEqual(category.derogatory_account_id, company._get_derogatory_account('derogatory'))
        self.assertNotEqual(category.derogatory_account_id, self.derogatory_account)
        self.assertIn(company, category.derogatory_expense_account_id.company_ids)
        asset = self.env['account.asset.asset'].with_company(company).create({
            'name': 'Lathe',
            'category_id': category.id,
            'company_id': company.id,
            'currency_id': company.currency_id.id,
            **self.env['account.asset.asset'].onchange_category_id_values(category.id)['value'],
            'value': 10000.0,
            'date': date(2025, 4, 1),
        })
        with freeze_time('2025-04-15'):
            asset.with_company(company).validate()
        moves = asset.derogatory_move_ids
        self.assertTrue(moves)
        self.assertEqual(moves.company_id, company)
        self.assertEqual(moves.line_ids.account_id, category.derogatory_account_id
                         | category.derogatory_expense_account_id | category.derogatory_income_account_id)
        with self.assertRaises(UserError):
            category.derogatory_account_id = self.derogatory_account

    def test_schedule_report(self):
        """ The schedule prints the fiscal plan, the allowances and reversals, and the disposal line. """
        asset = self._create_asset()
        self._autopost('2027-06-30')
        with freeze_time('2027-07-01'):
            asset.set_to_close(disposal_date=date(2027, 6, 30))
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_fr_asset.report_derogatory_schedule', asset.ids)[0].decode()
        # amounts without the separators of the language of the user
        digits = re.sub(r'(?<=\d)[\s\xa0.,\u202f](?=\d)', '', html)
        for amount in ('262500', '112500', '58125', '170625'):
            self.assertIn(amount, digits)
        self.assertEqual(asset.derogatory_line_ids[-1].line_type, 'disposal')

    def test_tax_ceiling_addback(self):
        """ A passenger vehicle of 40,000 with a ceiling of 18,300 depreciated 8,000 a year: 3,660 deductible,
        4,340 to add back; no derogatory depreciation and nothing booked for it. """
        asset = self._create_asset(validate_on=False, name='Car', value=40000.0, date=date(2025, 1, 1),
                                   derogatory=False, tax_ceiling=18300.0, prorata=False)
        with freeze_time('2025-01-15'):
            asset.validate()
        self._autopost('2026-12-31')
        entries = asset.depreciation_move_ids
        report = self.env['asset.tax.addback'].create({'date_from': '2025-01-01', 'date_to': '2026-12-31'})
        lines = self.env['asset.tax.addback.line'].search(report.action_show()['domain'])
        self.assertEqual(lines.mapped('date_to'), [date(2025, 12, 31), date(2026, 12, 31)])
        for line in lines:
            self.assertEqual((line.depreciation, line.deductible, line.addback), (8000.0, 3660.0, 4340.0))
        self.assertEqual(asset.depreciation_move_ids, entries, "nothing booked")
        self.assertFalse(asset.derogatory_move_ids)
        # an asset without ceiling is not in the report; a negative ceiling is refused
        self.assertFalse(self._create_asset(validate_on=False)._get_tax_addback_rows(date(2025, 1, 1),
                                                                                    date(2025, 12, 31)))
        with self.assertRaises(ValidationError):
            asset.tax_ceiling = -1.0

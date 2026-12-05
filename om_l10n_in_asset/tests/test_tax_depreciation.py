import io
from datetime import date

import openpyxl
from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestIncomeTaxDepreciation(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.default_company
        Account = cls.env['account.account']
        cls.asset_account = Account.create({'code': '120900', 'name': 'Machinery', 'account_type': 'asset_fixed'})
        cls.accumulated_account = Account.create({
            'code': '120910', 'name': 'Accumulated Depreciation Machinery', 'account_type': 'asset_fixed'})
        cls.expense_account = Account.create({
            'code': '613900', 'name': 'Depreciation', 'account_type': 'expense_depreciation'})
        cls.dta_account = Account.create({'code': '139900', 'name': 'DTA', 'account_type': 'asset_non_current'})
        cls.dtl_account = Account.create({'code': '239900', 'name': 'DTL', 'account_type': 'liability_non_current'})
        cls.dt_expense_account = Account.create({'code': '699900', 'name': 'Deferred Tax', 'account_type': 'expense'})
        cls.company.write({
            'fiscalyear_last_month': '3',
            'fiscalyear_last_day': 31,
            'asset_gain_account_id': Account.create({
                'code': '419900', 'name': 'Gain', 'account_type': 'income_other'}).id,
            'asset_loss_account_id': Account.create({
                'code': '619900', 'name': 'Loss', 'account_type': 'expense'}).id,
            'om_in_deferred_tax_rate': 25.168,
            'om_in_deferred_tax_asset_account_id': cls.dta_account.id,
            'om_in_deferred_tax_liability_account_id': cls.dtl_account.id,
            'om_in_deferred_tax_expense_account_id': cls.dt_expense_account.id,
        })
        cls.plant = cls.env.ref('om_l10n_in_asset.block_plant_general')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Plant and Machinery',
            'type': 'purchase',
            'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': cls.asset_account.id,
            'account_depreciation_id': cls.accumulated_account.id,
            'account_depreciation_expense_id': cls.expense_account.id,
            'method_number': 5,
            'method_period': 12,
            'date_first_depreciation': 'last_day_period',
            'om_in_block_id': cls.plant.id,
        })

    def _asset(self, put_to_use, value, validate=True, **vals):
        asset = self.env['account.asset.asset'].create({
            'name': 'Machine %s' % put_to_use,
            'category_id': self.category.id,
            **self.env['account.asset.asset'].onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id,
            'value': value,
            'date': put_to_use,
            **vals,
        })
        if validate:
            with freeze_time(put_to_use):
                asset.validate()
        return asset

    def _sell(self, asset, on_date, price):
        invoice = self.init_invoice('out_invoice', partner=self.partner_a, invoice_date=on_date, amounts=[price],
                                    taxes=self.env['account.tax'], post=True, company=self.company)
        with freeze_time(on_date):
            asset.set_to_close(sale_lines=invoice.invoice_line_ids, disposal_date=on_date)

    def _register(self, year=2025, **vals):
        return self.env['om.l10n.in.asset.year'].create({'company_id': self.company.id, 'year': year, **vals})

    def _plant_line(self, register):
        return register.line_ids.filtered(lambda line: line.block_id == self.plant)

    def _open(self, register, opening, carry=0.0):
        self.env['om.l10n.in.asset.year.line'].create({
            'year_id': register.id, 'block_id': self.plant.id, 'opening_wdv': opening,
            'additional_carry_in': carry})

    def test_half_rate_under_180_days(self):
        """ An asset used less than 180 days in the year gets half the rate. """
        self._asset(date(2025, 6, 1), 50000.0)
        self._asset(date(2026, 1, 15), 20000.0)
        register = self._register()
        self._open(register, 100000.0)
        register.action_compute()
        line = self._plant_line(register)
        self.assertRecordValues(line, [{
            'opening_wdv': 100000.0, 'additions_full': 50000.0, 'additions_half': 20000.0,
            'depreciation': 24000.0, 'closing_wdv': 146000.0,
        }])
        late = register.detail_ids.filtered(lambda d: d.date == date(2026, 1, 15))
        self.assertEqual(late.days_used, 76)
        self.assertTrue(late.half_rate)

    def test_sales_reduce_written_down_value(self):
        """ The moneys payable reduce the block, first the full rate part, then the half rate additions. """
        old = self._asset(date(2024, 5, 1), 60000.0)
        self._asset(date(2026, 1, 15), 20000.0)
        self._sell(old, date(2025, 9, 30), 30000.0)
        register = self._register()
        self._open(register, 100000.0)
        register.action_compute()
        line = self._plant_line(register)
        self.assertRecordValues(line, [{
            'deductions': 30000.0, 'full_base': 70000.0, 'half_base': 20000.0,
            'depreciation': 12000.0, 'closing_wdv': 78000.0, 'capital_gain': 0.0, 'status': 'normal',
        }])

        # moneys payable above the opening value: the excess comes off the half rate additions
        manual = self.env['om.l10n.in.asset.year.detail'].create({
            'year_id': register.id, 'block_id': self.plant.id, 'kind': 'deduction', 'date': date(2025, 10, 1),
            'amount': 80000.0, 'name': 'Scrap sale'})
        self.assertRecordValues(line, [{'full_base': 0.0, 'half_base': 10000.0, 'depreciation': 750.0,
                                        'closing_wdv': 9250.0}])
        register.action_compute()
        self.assertIn(manual, register.detail_ids, "A manual line is kept when the register is computed again.")

    def test_block_negative_and_block_ceased(self):
        """ Moneys payable above the block: short-term capital gain. No asset left: short-term capital loss. """
        old = self._asset(date(2024, 5, 1), 60000.0)
        self._sell(old, date(2025, 9, 30), 25000.0)
        register = self._register()
        self._open(register, 10000.0)
        register.action_compute()
        line = self._plant_line(register)
        self.assertRecordValues(line, [{
            'status': 'negative', 'capital_gain': 15000.0, 'depreciation': 0.0, 'closing_wdv': 0.0}])

        line.opening_wdv = 50000.0
        self.assertRecordValues(line, [{
            'ceased': True, 'status': 'ceased', 'capital_loss': 25000.0, 'capital_gain': 0.0,
            'depreciation': 0.0, 'closing_wdv': 0.0}])
        # the opening value still covers assets outside the asset register
        line.cease_mode = 'exists'
        self.assertRecordValues(line, [{
            'status': 'normal', 'capital_loss': 0.0, 'depreciation': 3750.0, 'closing_wdv': 21250.0}])

    def test_additional_depreciation_carried_forward(self):
        """ Additional depreciation at half rate under 180 days, the other half the next year; the year can be
        locked and opens the next one. """
        self._asset(date(2025, 11, 1), 100000.0)
        register = self._register(additional_depreciation=True, additional_rate=20.0)
        register.action_compute()
        line = self._plant_line(register)
        self.assertRecordValues(line, [{
            'normal_depreciation': 7500.0, 'additional_depreciation': 10000.0, 'additional_carry_out': 10000.0,
            'depreciation': 17500.0, 'closing_wdv': 82500.0}])
        register.action_lock()
        with self.assertRaises(UserError):
            register.action_compute()
        with self.assertRaises(UserError):
            line.opening_wdv = 1.0

        next_year = self._register(year=2026, additional_depreciation=True, additional_rate=20.0)
        next_year.action_compute()
        self.assertRecordValues(self._plant_line(next_year), [{
            'opening_wdv': 82500.0, 'additional_carry_in': 10000.0, 'normal_depreciation': 12375.0,
            'additional_carry_used': 10000.0, 'additional_carry_out': 0.0,
            'depreciation': 22375.0, 'closing_wdv': 60125.0}])
        next_year.action_lock()
        with self.assertRaises(UserError):
            register.action_reset_to_draft()

    def test_deferred_tax(self):
        """ Book value above the tax written down value gives a deferred tax liability, booked against the
        deferred tax expense. """
        asset = self._asset(date(2025, 4, 1), 100000.0, method_number=10)
        with freeze_time('2026-03-31'):
            self.env['account.move'].search([
                ('depreciation_asset_id', '=', asset.id), ('state', '=', 'draft'), ('date', '<=', '2026-03-31'),
            ])._post()
        book_depreciation = sum(asset.depreciation_move_ids.filtered(
            lambda m: m.state == 'posted' and m.date <= date(2026, 3, 31)).mapped('asset_depreciation_amount'))
        self.assertEqual(book_depreciation, 10000.0)
        register = self._register()
        register.action_compute()
        line = self._plant_line(register)
        # tax 15 % = 15,000 against book 10,000: book value 90,000, tax WDV 85,000
        self.assertRecordValues(line, [{
            'book_depreciation': 10000.0, 'depreciation': 15000.0, 'timing_difference': 5000.0,
            'book_value': 90000.0, 'closing_wdv': 85000.0, 'difference': 5000.0, 'deferred_tax': 1258.4}])
        self.assertEqual(register.closing_deferred_tax, 1258.4)
        self.assertEqual(register.deferred_tax_movement, 1258.4)

        register.action_create_deferred_tax_entry()
        move = register.deferred_tax_move_id
        self.assertEqual(move.date, date(2026, 3, 31))
        self.assertRecordValues(move.line_ids.sorted('balance'), [
            {'account_id': self.dtl_account.id, 'balance': -1258.4},
            {'account_id': self.dt_expense_account.id, 'balance': 1258.4},
        ])
        with self.assertRaises(UserError):
            register.action_compute()

    def test_form3cd_export(self):
        self._asset(date(2025, 6, 1), 50000.0)
        register = self._register()
        self._open(register, 100000.0)
        register.action_compute()
        sheet = openpyxl.load_workbook(io.BytesIO(register._get_form3cd_xlsx())).active
        self.assertEqual(sheet.cell(4, 1).value, '(a) Description of asset / block of assets')
        self.assertEqual(sheet.cell(4, 15).value, '(f) Written down value at the end of the year')
        self.assertEqual([sheet.cell(5, col).value for col in (2, 3, 6, 8, 14, 15)],
                         [15.0, 100000.0, 100000.0, 50000.0, 22500.0, 127500.0])
        self.assertEqual(sheet.cell(6, 7).value.date(), date(2025, 6, 1))

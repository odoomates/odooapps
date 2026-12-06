from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import BaseCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_pk_asset.models.depreciation import compute_asset, tax_consideration
from odoo.addons.om_l10n_pk_asset.models.tax_year import tax_year_dates


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestDepreciationRules(BaseCase):
    """The rules of sections 22 to 25 without the database."""

    def test_wdv_with_initial_allowance(self):
        # plant of 1,000,000 put to use in the year: 25% initial allowance, then 15% on the rest
        result = compute_asset('wdv', 15.0, 1000000.0, 0.0, True, allowance_rate=25.0)
        self.assertEqual((result['initial_allowance'], result['start_wdv'], result['depreciation'],
                          result['closing_wdv']), (250000.0, 750000.0, 112500.0, 637500.0))
        # next year on the written down value
        result = compute_asset('wdv', 15.0, 1000000.0, 637500.0, False, allowance_rate=25.0)
        self.assertEqual((result['initial_allowance'], result['depreciation'], result['closing_wdv']),
                         (0.0, 95625.0, 541875.0))

    def test_business_use(self):
        """Only the business part is deducted; the written down value goes down by the whole depreciation and the
        part not allowed is added back on disposal (section 22(9))."""
        result = compute_asset('wdv', 15.0, 100000.0, 100000.0, False, business_use=60.0)
        self.assertEqual((result['depreciation_full'], result['depreciation'], result['disallowed'],
                          result['closing_wdv'], result['disallowed_out']), (15000.0, 9000.0, 6000.0, 85000.0, 6000.0))
        result = compute_asset('wdv', 15.0, 100000.0, 85000.0, False, disposed=True, consideration=95000.0,
                               disallowed_in=6000.0)
        self.assertEqual((result['depreciation'], result['disposal_wdv'], result['gain'], result['loss']),
                         (0.0, 91000.0, 4000.0, 0.0))

    def test_vehicle_cap_and_buildings(self):
        # 10,000,000 vehicle sold for 6,000,000: consideration scaled by 7.5 / 10 (section 22(10))
        self.assertEqual(tax_consideration(6000000.0, 10000000.0, cost_cap=7500000.0), 4500000.0)
        # a building sold above its cost is taken at its cost (section 22(13)(d))
        self.assertEqual(tax_consideration(5000000.0, 4000000.0, immovable=True), 4000000.0)

    def test_intangible_and_precommencement(self):
        # intangible of 1,500,000 over 10 years, used 183 of 365 days in the first year
        result = compute_asset('intangible', 0.0, 1500000.0, 0.0, True, days_used=183, days_in_year=365,
                               useful_life=10)
        self.assertEqual(result['depreciation'], 75205.48)
        result = compute_asset('precommencement', 20.0, 500000.0, 500000.0, True)
        self.assertEqual(result['depreciation'], 100000.0)
        # never more than what is left
        result = compute_asset('precommencement', 20.0, 500000.0, 50000.0, False)
        self.assertEqual((result['depreciation'], result['closing_wdv']), (50000.0, 0.0))

    def test_tax_year_dates(self):
        self.assertEqual(tax_year_dates(2027, 6), (date(2026, 7, 1), date(2027, 6, 30)))
        # special tax year ending in December is named after the normal tax year it ends in
        self.assertEqual(tax_year_dates(2026, 12), (date(2025, 1, 1), date(2025, 12, 31)))
        self.assertEqual(tax_year_dates(2027, 9), (date(2025, 10, 1), date(2026, 9, 30)))


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestTaxRegister(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    @AccountTestInvoicingCommon.setup_chart_template('pk')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        chart = cls.env['account.chart.template'].with_company(cls.company)
        Account = cls.env['account.account'].with_company(cls.company)
        cls.company.write({
            'fiscalyear_last_month': '6', 'fiscalyear_last_day': 30,
            'asset_gain_account_id': Account.create({'code': '7199901', 'name': 'Gain',
                                                     'account_type': 'income_other'}).id,
            'asset_loss_account_id': Account.create({'code': '6199901', 'name': 'Loss',
                                                     'account_type': 'expense'}).id,
            'om_pk_deferred_tax_liability_account_id': Account.create({
                'code': '2299901', 'name': 'Deferred Taxation', 'account_type': 'liability_non_current'}).id,
            'om_pk_deferred_tax_expense_account_id': Account.create({
                'code': '6499901', 'name': 'Deferred Tax Expense', 'account_type': 'expense'}).id,
        })
        cls.plant = cls.env.ref('om_l10n_pk_asset.asset_class_plant')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Plant and Machinery', 'type': 'purchase', 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': chart.ref('l10n_pk_1110100').id,
            'account_depreciation_id': Account.create({'code': '1119901', 'name': 'Accumulated Depreciation',
                                                       'account_type': 'asset_fixed'}).id,
            'account_depreciation_expense_id': chart.ref('l10n_pk_8120100').id,
            'method_number': 10, 'method_period': 12, 'date_first_depreciation': 'last_day_period',
            'om_pk_class_id': cls.plant.id,
        })

    def asset(self, put_to_use, value, **vals):
        Asset = self.env['account.asset.asset']
        asset = Asset.create({
            'name': 'Loom %s' % put_to_use, 'category_id': self.category.id,
            **Asset.onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id, 'value': value, 'date': put_to_use, **vals})
        with freeze_time(put_to_use):
            asset.validate()
        return asset

    def test_register_of_two_tax_years(self):
        asset = self.asset(date(2025, 9, 1), 1000000.0)
        self.assertEqual((asset.om_pk_class_id, asset.om_pk_allowance_type, asset.om_pk_put_to_use_date),
                         (self.plant, 'initial', date(2025, 9, 1)))
        first = self.env['om.l10n.pk.asset.year'].create({'company_id': self.company.id, 'year': 2026})
        self.assertEqual((first.date_from, first.date_to), (date(2025, 7, 1), date(2026, 6, 30)))
        first.action_compute()
        line = first.line_ids
        self.assertEqual((line.new_in_year, line.initial_allowance, line.depreciation, line.closing_wdv),
                         (True, 250000.0, 112500.0, 637500.0))
        self.assertEqual(first.total_deduction, 362500.0)
        # a manual line of an asset outside the register is carried to the next year
        self.env['om.l10n.pk.asset.year.line'].create({
            'year_id': first.id, 'name': 'Old generator', 'class_id': self.plant.id,
            'put_to_use_date': date(2020, 1, 1), 'actual_cost': 400000.0, 'opening_wdv': 200000.0})
        self.assertEqual(first.closing_wdv, 637500.0 + 170000.0)
        second = self.env['om.l10n.pk.asset.year'].create({'company_id': self.company.id, 'year': 2027})
        with self.assertRaises(UserError):
            second.action_lock()
        second.action_compute()
        lines = {line.name: line for line in second.line_ids}
        self.assertEqual(lines[asset.name].opening_wdv, 637500.0)
        self.assertEqual(lines[asset.name].depreciation, 95625.0)
        self.assertEqual(lines['Old generator'].opening_wdv, 170000.0)
        with self.assertRaises(UserError):
            second.action_lock()  # the year before is not locked
        first.action_lock()
        second.action_lock()
        with self.assertRaises(UserError):
            second.line_ids[0].business_use = 50.0

    def test_excluded_and_deferred_tax(self):
        """An asset whose withholding was not deposited stays out; the deferred tax entry books the difference
        between the book value and the tax written down value."""
        self.asset(date(2025, 8, 1), 500000.0, om_pk_excluded=True)
        asset = self.asset(date(2025, 7, 1), 1000000.0)
        register = self.env['om.l10n.pk.asset.year'].create({'company_id': self.company.id, 'year': 2026})
        register.action_compute()
        self.assertEqual(register.line_ids.asset_id, asset)
        line = register.line_ids
        self.assertEqual(line.closing_wdv, 637500.0)
        self.assertEqual(register.cumulative_difference, line.book_value - 637500.0)
        self.assertEqual(register.closing_deferred_tax,
                         register.currency_id.round(register.cumulative_difference * 0.29))
        if not register.currency_id.is_zero(register.deferred_tax_movement):
            register.action_create_deferred_tax_entry()
            self.assertEqual(register.deferred_tax_move_id.date, date(2026, 6, 30))
            self.assertTrue(register.deferred_tax_move_id.line_ids)

from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import BaseCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_cl_asset.models.tax_register import depreciation_of_year, life_months


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestTaxDepreciationRules(BaseCase):

    def test_lives(self):
        # vehicles: 7 years normal, 2 accelerated; one tenth of 7 years is 8 months, so 12; buildings 50 -> 60 months
        self.assertEqual(life_months('normal', 7, 2), 84)
        self.assertEqual(life_months('accelerated', 7, 2), 24)
        self.assertEqual(life_months('accelerated_tenth', 7, 2), 12)
        self.assertEqual(life_months('accelerated_tenth', 50, 16), 60)
        self.assertEqual(life_months('instant', 7, 2), 0)

    def test_straight_line_from_the_month_of_use(self):
        """Cost 8,400,001 (8,400,000 depreciable, one peso kept) over 84 months, used from October: 3 months the
        first year, 12 the next, the peso left at the end."""
        use = date(2024, 10, 15)
        first = depreciation_of_year(8400001.0, 84, use, 2024)
        self.assertEqual((first['months'], first['depreciation'], first['value_end']), (3, 300000.0, 8100001.0))
        second = depreciation_of_year(8400001.0, 84, use, 2025)
        self.assertEqual((second['months'], second['accumulated_start'], second['depreciation']),
                         (12, 300000.0, 1200000.0))
        last = depreciation_of_year(8400001.0, 84, use, 2031)
        self.assertEqual((last['months'], last['depreciation'], last['value_end']), (9, 900000.0, 1.0))
        self.assertEqual(depreciation_of_year(8400001.0, 84, use, 2032)['depreciation'], 0.0)
        self.assertEqual(depreciation_of_year(8400001.0, 84, use, 2023)['depreciation'], 0.0)

    def test_instant_and_disposal(self):
        instant = depreciation_of_year(5000000.0, 0, date(2026, 11, 1), 2026)
        self.assertEqual((instant['depreciation'], instant['value_end']), (4999999.0, 1.0))
        self.assertEqual(depreciation_of_year(5000000.0, 0, date(2026, 11, 1), 2027)['depreciation'], 0.0)
        disposed = depreciation_of_year(8400001.0, 84, date(2024, 10, 15), 2026, disposed=True)
        self.assertEqual((disposed['depreciation'], disposed['value_disposed'], disposed['value_end']),
                         (0.0, 6900001.0, 0.0))


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestTaxDepreciationRegister(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.vehicles = cls.env.ref('om_l10n_cl_asset.asset_class_a10')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Camionetas', 'type': 'purchase', 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': chart.ref('account_121130').id,
            'account_depreciation_id': chart.ref('account_121330').id,
            'account_depreciation_expense_id': chart.ref('account_420120').id,
            'method_number': 5, 'method_period': 12, 'date_first_depreciation': 'last_day_period',
            'om_cl_class_id': cls.vehicles.id, 'om_cl_method': 'accelerated',
        })

    def asset(self, use_date, value):
        Asset = self.env['account.asset.asset']
        asset = Asset.create({
            'name': 'Camioneta %s' % use_date, 'category_id': self.category.id,
            **Asset.onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id, 'value': value, 'date': use_date})
        with freeze_time(use_date):
            asset.validate()
        return asset

    def register(self, year):
        register = self.env['om.l10n.cl.tax.depreciation'].create({'company_id': self.company.id, 'year': year})
        register.action_compute()
        return register

    def test_register(self):
        """The useful life and the method come from the category: accelerated, 2 years (24 months) from July."""
        asset = self.asset(date(2025, 7, 1), 24000001.0)
        self.assertEqual((asset.om_cl_class_id, asset.om_cl_method, asset.om_cl_use_date),
                         (self.vehicles, 'accelerated', date(2025, 7, 1)))
        first = self.register(2025)
        self.assertEqual((first.line_ids.months, first.line_ids.depreciation), (6, 6000000.0))
        self.assertEqual(first.total_difference, 6000000.0 - first.total_book_depreciation)
        second = self.register(2026)
        self.assertEqual((second.line_ids.accumulated_start, second.line_ids.depreciation), (6000000.0, 12000000.0))
        second.action_lock()
        with self.assertRaises(UserError):
            second.action_compute()
        asset.om_cl_method = 'none'
        self.assertFalse(self.register(2027).line_ids)

from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.tests import BaseCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ke_asset.models.allowance_register import allowance_of_year


def manufacturing(index):
    return 50.0 if index == 0 else 25.0


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestAllowanceRules(BaseCase):

    def test_straight_line_with_first_year_rate(self):
        # machinery used for manufacture: 50% of the cost in the year of first use, then 25% until allowed
        years = [allowance_of_year(1000000.0, manufacturing, index)['allowance'] for index in range(5)]
        self.assertEqual(years, [500000.0, 250000.0, 250000.0, 0.0, 0.0])
        # furniture: 10% of the cost each year, never the reducing balance
        self.assertEqual(allowance_of_year(100000.0, lambda index: 10.0, 3),
                         {'residue_start': 70000.0, 'allowance': 10000.0, 'balancing_deduction': 0.0,
                          'balancing_charge': 0.0, 'residue_end': 60000.0})

    def test_year_of_disposal(self):
        # no allowance; the residue less the consideration is a deduction, or a charge up to the allowances given
        result = allowance_of_year(1000000.0, manufacturing, 1, disposed=True, consideration=200000.0)
        self.assertEqual((result['allowance'], result['balancing_deduction'], result['balancing_charge'],
                          result['residue_end']), (0.0, 300000.0, 0.0, 0.0))
        result = allowance_of_year(1000000.0, manufacturing, 1, disposed=True, consideration=650000.0)
        self.assertEqual((result['balancing_deduction'], result['balancing_charge']), (0.0, 150000.0))
        result = allowance_of_year(1000000.0, manufacturing, 1, disposed=True, consideration=1200000.0)
        self.assertEqual(result['balancing_charge'], 500000.0)


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestAllowanceRegister(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ke')
    @AccountTestInvoicingCommon.setup_chart_template('ke')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        chart = cls.env['account.chart.template'].with_company(cls.company)
        Account = cls.env['account.account'].with_company(cls.company)
        cls.company.write({
            'asset_gain_account_id': Account.create({'code': '4999901', 'name': 'Gain',
                                                     'account_type': 'income_other'}).id,
            'asset_loss_account_id': Account.create({'code': '5999901', 'name': 'Loss',
                                                     'account_type': 'expense'}).id,
        })
        cls.machinery = cls.env.ref('om_l10n_ke_asset.class_manufacturing_machinery')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Plant and Machinery', 'type': 'purchase', 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': chart.ref('ke0050').id,
            'account_depreciation_id': Account.create({'code': '0059901', 'name': 'Accumulated Depreciation',
                                                       'account_type': 'asset_fixed'}).id,
            'account_depreciation_expense_id': chart.ref('ke5205').id,
            'method_number': 10, 'method_period': 12, 'date_first_depreciation': 'last_day_period',
            'om_ke_class_id': cls.machinery.id,
        })

    def asset(self, first_use, value):
        Asset = self.env['account.asset.asset']
        asset = Asset.create({
            'name': 'Mill %s' % first_use, 'category_id': self.category.id,
            **Asset.onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id, 'value': value, 'date': first_use})
        with freeze_time(first_use):
            asset.validate()
        return asset

    def register(self, year):
        register = self.env['om.l10n.ke.allowance.register'].create(
            {'company_id': self.company.id, 'date_from': date(year, 1, 1)})
        register.action_compute()
        return register

    def test_register_and_sale(self):
        """The class comes from the category; the first year rate in the year of first use, then the yearly rate;
        sold in the third year, the asset gets a balancing deduction instead of an allowance."""
        asset = self.asset(date(2024, 9, 1), 1000000.0)
        self.assertEqual((asset.om_ke_class_id, asset.om_ke_first_use_date), (self.machinery, date(2024, 9, 1)))
        first = self.register(2024)
        self.assertEqual((first.line_ids.year_of_use, first.line_ids.rate, first.line_ids.allowance),
                         (1, 50.0, 500000.0))
        self.assertEqual(self.register(2025).line_ids.allowance, 250000.0)
        invoice = self.init_invoice('out_invoice', invoice_date='2026-03-31', amounts=[200000.0], post=True)
        with freeze_time('2026-03-31'):
            asset.set_to_close(sale_lines=invoice.invoice_line_ids, disposal_date=date(2026, 3, 31))
        third = self.register(2026)
        line = third.line_ids
        self.assertEqual((line.consideration, line.allowance, line.balancing_deduction), (200000.0, 0.0, 50000.0))
        self.assertEqual(third.total_deduction, 50000.0)
        self.assertFalse(self.register(2027).line_ids)
        third.action_lock()
        with self.assertRaises(UserError):
            third.action_compute()
        with self.assertRaises(ValidationError):
            self.env['om.l10n.ke.allowance.register'].create(
                {'company_id': self.company.id, 'date_from': date(2028, 4, 1)})

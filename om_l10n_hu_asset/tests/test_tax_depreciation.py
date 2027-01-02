from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestHuTaxDepreciation(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('hu')
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        Account = cls.env['account.account']

        def account(prefix):
            return Account.search([('code', '=like', prefix + '%'), ('company_ids', 'in', cls.company.id)], limit=1)

        cls.company.write({'asset_gain_account_id': account('96').id, 'asset_loss_account_id': account('86').id})
        cls.vehicles = cls.env.ref('om_l10n_hu_asset.class_m20')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Vehicles', 'type': 'purchase', 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id, 'account_asset_id': account('14').id,
            'account_depreciation_id': account('149').id, 'account_depreciation_expense_id': account('571').id,
            'method_number': 10, 'method_period': 12, 'date_first_depreciation': 'last_day_period',
            'om_hu_class_id': cls.vehicles.id,
        })

    def asset(self, use_date, value, **values):
        Asset = self.env['account.asset.asset']
        asset = Asset.create({
            'name': 'Van', 'category_id': self.category.id,
            **Asset.onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id, 'value': value, 'date': use_date, **values})
        with freeze_time(use_date):
            asset.validate()
        return asset

    def register(self, year):
        register = self.env['om.l10n.hu.tax.depreciation'].create(
            {'company_id': self.company.id, 'date_from': date(year, 1, 1)})
        register.action_compute()
        return register

    def test_days_and_limit(self):
        asset = self.asset(date(2023, 7, 1), 7300000.0)
        self.assertEqual((asset.om_hu_class_id, asset.om_hu_use_date), (self.vehicles, date(2023, 7, 1)))
        # 20% of the cost, 184 days of 365 in 2023, then whole years; the leap year 2024 gives the same 20%
        self.assertEqual(self.register(2023).line_ids.depreciation, 736000.0)
        line = self.register(2024).line_ids
        self.assertEqual((line.accumulated_start, line.depreciation), (736000.0, 1460000.0))
        # no register of 2027: worked out from the commissioning; in 2028 only the rest of the cost is left
        line = self.register(2028).line_ids
        self.assertEqual((line.accumulated_start, line.depreciation, line.accumulated_end),
                         (6576000.0, 724000.0, 7300000.0))

    def test_disposal(self):
        asset = self.asset(date(2025, 1, 1), 3650000.0)
        board = asset.depreciation_move_ids.sorted('date')
        board[0].action_post()
        invoice = self.init_invoice('out_invoice', invoice_date='2026-03-31', amounts=[3000000.0], post=True)
        with freeze_time('2026-03-31'):
            asset.set_to_close(sale_lines=invoice.invoice_line_ids, disposal_date=date(2026, 3, 31))
        register = self.register(2026)
        line = register.line_ids
        # tax: 730,000 in 2025, 90 days of 2026, the rest with the disposal
        self.assertEqual((line.accumulated_start, line.depreciation, line.tax_value_disposed),
                         (730000.0, 180000.0, 2740000.0))
        self.assertEqual(register.total_tax_decrease, 2920000.0)
        # books: 365,000 in 2025; what is left of the cost is depreciation or book value of the disposal
        self.assertEqual(register.total_book_increase, 3285000.0)
        self.assertEqual(register.total_difference, 365000.0)
        self.assertFalse(self.register(2027).line_ids)

    def test_prior_depreciation_and_previous_register(self):
        self.asset(date(2024, 1, 1), 1000000.0, om_hu_prior_depreciation=300000.0)
        first = self.register(2026)
        self.assertEqual((first.line_ids.accumulated_start, first.line_ids.accumulated_end), (300000.0, 500000.0))
        self.assertEqual(self.register(2027).line_ids.accumulated_start, 500000.0)

    def test_book_depreciation_accepted(self):
        asset = self.asset(date(2025, 1, 1), 1000000.0, om_hu_class_id=self.env.ref('om_l10n_hu_asset.class_book').id)
        asset.depreciation_move_ids.sorted('date')[0].action_post()
        line = self.register(2025).line_ids
        self.assertEqual((line.depreciation, line.book_depreciation, line.difference), (100000.0, 100000.0, 0.0))

    def test_locked_register_and_tax_year(self):
        register = self.register(2026)
        register.action_lock()
        with self.assertRaises(UserError):
            register.action_compute()
        with self.assertRaises(ValidationError):
            self.env['om.l10n.hu.tax.depreciation'].create({'company_id': self.company.id, 'date_from': date(2027, 4,
                                                                                                             1)})

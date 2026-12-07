from datetime import date

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import UserError, ValidationError
from odoo.tests import BaseCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_id_asset.models.fiscal_depreciation import compute_schedule


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestFiscalDepreciationRules(BaseCase):
    """The rules of art. 11 UU PPh and PMK 72/2023 without the database."""

    def test_straight_line_from_the_month_of_acquisition(self):
        # Kelompok 1 (4 years, 25%) bought in October: 3 months in the first year, the rest in the fifth year
        rows = compute_schedule(12000000.0, date(2024, 10, 15), 4, 'sl', 25.0, 12, 2028)
        self.assertEqual([(row['year'], row['months'], row['depreciation']) for row in rows], [
            (2024, 3, 750000.0), (2025, 12, 3000000.0), (2026, 12, 3000000.0), (2027, 12, 3000000.0),
            (2028, 9, 2250000.0)])
        self.assertEqual(rows[-1]['closing'], 0.0)

    def test_declining_balance_written_off_in_the_last_year(self):
        # Kelompok 1 declining balance 50% bought in January: the value left is written off in the fourth year
        rows = compute_schedule(8000000.0, date(2024, 1, 1), 4, 'db', 50.0, 12, 2027)
        self.assertEqual([row['depreciation'] for row in rows], [4000000.0, 2000000.0, 1000000.0, 1000000.0])
        self.assertTrue(rows[-1]['last_year'])

    def test_disposal_and_opening_figures(self):
        # sold in April 2026: January to March depreciated, the value left is in the fiscal result
        rows = compute_schedule(16000000.0, date(2025, 1, 1), 8, 'sl', 12.5, 12, 2027, disposal=date(2026, 4, 10))
        self.assertEqual([(row['year'], row['depreciation'], row['disposed']) for row in rows],
                         [(2025, 2000000.0, False), (2026, 500000.0, True)])
        # depreciation taken elsewhere up to 2024: the schedule goes on from the value left
        rows = compute_schedule(16000000.0, date(2023, 1, 1), 8, 'sl', 12.5, 12, 2025,
                                opening=(date(2024, 12, 31), 4000000.0))
        self.assertEqual([(row['year'], row['opening'], row['depreciation']) for row in rows],
                         [(2025, 12000000.0, 2000000.0)])


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestFiscalRegister(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('id')
    @AccountTestInvoicingCommon.setup_chart_template('id')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        chart = cls.env['account.chart.template'].with_company(cls.company)
        Account = cls.env['account.account'].with_company(cls.company)
        cls.company.write({
            'om_id_deferred_tax_liability_account_id': Account.create({
                'code': '23999901', 'name': 'Deferred Tax Liability', 'account_type': 'liability_non_current'}).id,
            'om_id_deferred_tax_asset_account_id': Account.create({
                'code': '18999901', 'name': 'Deferred Tax Asset', 'account_type': 'asset_non_current'}).id,
            'om_id_deferred_tax_expense_account_id': Account.create({
                'code': '91999901', 'name': 'Deferred Tax Expense', 'account_type': 'expense'}).id,
        })
        cls.group_1 = cls.env.ref('om_l10n_id_asset.group_group_1')
        cls.permanent = cls.env.ref('om_l10n_id_asset.group_permanent')
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Computers', 'type': 'purchase', 'company_id': cls.company.id,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'account_asset_id': chart.ref('l10n_id_12210210').id,
            'account_depreciation_id': Account.create({'code': '12999901', 'name': 'Accumulated Depreciation',
                                                       'account_type': 'asset_fixed'}).id,
            'account_depreciation_expense_id': chart.ref('l10n_id_67100020').id,
            # book: 2 years, monthly
            'method_number': 24, 'method_period': 1, 'date_first_depreciation': 'last_day_period',
            'om_id_group_id': cls.group_1.id,
            'om_id_code_id': cls.env.ref('om_l10n_id_asset.code_0401').id,
        })

    def asset(self, acquired, value, posted_until=None, **vals):
        Asset = self.env['account.asset.asset']
        asset = Asset.create({
            'name': 'Laptop %s' % acquired, 'category_id': self.category.id,
            **Asset.onchange_category_id_values(self.category.id)['value'],
            'company_id': self.company.id, 'value': value, 'date': acquired, **vals})
        # the depreciation entries up to the date are posted
        with freeze_time(posted_until or acquired):
            asset.validate()
        return asset

    def test_fiscal_fields_from_the_category(self):
        asset = self.asset(date(2025, 7, 1), 24000000.0)
        self.assertEqual((asset.om_id_group_id, asset.om_id_method, asset.om_id_useful_life, asset.om_id_cost,
                          asset.om_id_acquisition_date), (self.group_1, 'sl', 4, 24000000.0, date(2025, 7, 1)))
        with self.assertRaises(ValidationError):
            asset.om_id_useful_life = 5
        with self.assertRaises(ValidationError):
            asset.write({'om_id_group_id': self.permanent.id, 'om_id_method': 'db', 'om_id_useful_life': 20})

    def test_register_and_deferred_tax(self):
        """Fiscal depreciation over 4 years against book depreciation over 2: the correction of the year and the
        deferred tax at 22%."""
        asset = self.asset(date(2025, 7, 1), 24000000.0, posted_until=date(2025, 12, 31))
        register = self.env['om.l10n.id.asset.year'].create({'company_id': self.company.id, 'year': 2025})
        self.assertEqual((register.date_from, register.date_to), (date(2025, 1, 1), date(2025, 12, 31)))
        register.action_compute()
        line = register.line_ids
        self.assertEqual(line.asset_id, asset)
        self.assertEqual((line.depreciation, line.closing_value), (3000000.0, 21000000.0))
        self.assertEqual(line.book_depreciation, 6000000.0)
        self.assertEqual(register.correction, 3000000.0)
        self.assertEqual(register.cumulative_difference, -3000000.0)
        self.assertEqual(register.closing_deferred_tax, -660000.0)
        register.action_create_deferred_tax_entry()
        move = register.deferred_tax_move_id
        self.assertEqual(move.date, date(2025, 12, 31))
        self.assertEqual(sorted(move.line_ids.mapped('balance')), [-660000.0, 660000.0])
        register.action_lock()
        with self.assertRaises(UserError):
            register.action_compute()

    def test_lampiran_9(self):
        """The Lampiran 9 XML lists each asset with its Coretax code, group and methods."""
        self.asset(date(2025, 3, 1), 12000000.0)
        register = self.env['om.l10n.id.asset.year'].create({'company_id': self.company.id, 'year': 2025})
        register.action_compute()
        root = etree.fromstring(register._get_lampiran9_xml())
        values = {node.tag: node.text for node in root.iter() if node.text and node.text.strip()}
        self.assertEqual(values['CodeOfAsset'], '0401')
        self.assertEqual(values['FiscalMethode'], 'GL')
        self.assertEqual(values['FiscalDepretiationThisYear'], '2500000')
        self.assertEqual(values['AcquisitionPrice'], '12000000')

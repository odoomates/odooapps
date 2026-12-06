from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ae_reports.tests.common import uae_books

from ..models import ct_rules


@tagged('post_install', '-at_install')
class TestCorporateTaxRules(TransactionCase):
    """The arithmetic of the return, without the books."""

    def test_band_and_rate(self):
        self.assertEqual(ct_rules.corporate_tax(375000.0, 9.0, 375000.0), 0.0)
        self.assertAlmostEqual(ct_rules.corporate_tax(1000000.0, 9.0, 375000.0), 56250.0)
        self.assertEqual(ct_rules.corporate_tax(-5000.0, 9.0, 375000.0), 0.0)

    def test_qualifying_free_zone_person(self):
        # 0 % on qualifying income and no band on the income taxed at the rate
        self.assertAlmostEqual(ct_rules.corporate_tax(1000000.0, 9.0, 375000.0, qfzp=True,
                                                      qfzp_taxed_income=100000.0), 9000.0)
        self.assertEqual(ct_rules.qfzp_de_minimis(40000.0, 1000000.0, 5.0, 5000000.0), (True, 50000.0))
        self.assertEqual(ct_rules.qfzp_de_minimis(6000000.0, 200000000.0, 5.0, 5000000.0), (False, 5000000.0))

    def test_tax_losses(self):
        result = ct_rules.tax_losses(100000.0, 200000.0, 75.0)
        self.assertEqual(result, {'used': 75000.0, 'taxable_income': 25000.0, 'carried_forward': 125000.0})
        result = ct_rules.tax_losses(-30000.0, 10000.0, 75.0)
        self.assertEqual(result, {'used': 0.0, 'taxable_income': 0.0, 'carried_forward': 40000.0})

    def test_interest_limitation(self):
        result = ct_rules.interest_limitation(500000.0, 1000000.0, 0.0, 100000.0, 30.0)
        self.assertEqual((result['capacity'], result['disallowed'], result['adjustment']), (300000.0, 200000.0,
                                                                                             200000.0))
        # room under the limit takes the interest brought forward
        result = ct_rules.interest_limitation(100000.0, 1000000.0, 250000.0, 100000.0, 30.0)
        self.assertEqual((result['used'], result['carried_forward'], result['adjustment']), (200000.0, 50000.0,
                                                                                             -200000.0))

    def test_small_business_relief(self):
        end = date(2026, 12, 31)
        self.assertEqual(ct_rules.small_business_relief(3000000.0, end, 3000000.0, end, True), (True, False))
        self.assertEqual(ct_rules.small_business_relief(3000001.0, end, 3000000.0, end, True), (False, 'revenue'))
        self.assertEqual(ct_rules.small_business_relief(10.0, date(2027, 3, 31), 3000000.0, end, True),
                         (False, 'period'))
        self.assertEqual(ct_rules.small_business_relief(10.0, date(2027, 3, 31), 3000000.0, False, True),
                         (True, False))
        self.assertEqual(ct_rules.small_business_relief(10.0, end, 3000000.0, end, False), (False, 'earlier'))

    def test_due_date_and_credit(self):
        self.assertEqual(ct_rules.due_date(date(2026, 12, 31)), date(2027, 9, 30))
        self.assertEqual(ct_rules.due_date(date(2026, 3, 31)), date(2026, 12, 31))
        self.assertEqual(ct_rules.due_date(date(2026, 5, 31)), date(2027, 2, 28))
        self.assertEqual(ct_rules.tax_payable(1000.0, 1500.0), (0.0, 1000.0))


@tagged('post_install', '-at_install')
class TestCorporateTaxReturn(AccountTestInvoicingCommon):
    """The return of 2026 of a UAE company from its books: accounting income 199,000 (revenue 500,000, income
    tax 9,000 booked), net interest 11,000, depreciation 24,000."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ae')
    @AccountTestInvoicingCommon.setup_chart_template('ae')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = '100123456700003'
        cls.books = uae_books(cls.env, cls.company)
        chart = cls.env['account.chart.template'].with_company(cls.company)
        # client entertainment on the account of the 36,000 bill: 50 % is added back
        cls.entertainment = chart.ref('uae_account_420100')
        cls.entertainment.tag_ids = [Command.link(cls.env.ref('om_l10n_ae_corporate_tax.tag_entertainment').id)]
        cls.company.om_ae_ct_band = 100000.0

    def _return(self, **values):
        return self.env['om.l10n.ae.ct.return'].create({
            'company_id': self.company.id, 'date_from': '2026-01-01', 'date_to': '2026-12-31', **values})

    def _line(self, record, xmlid):
        return record.line_ids.filtered(lambda line: line.category_id == self.env.ref(xmlid))

    def test_return_from_the_books(self):
        record = self._return()
        record.action_compute()
        self.assertEqual(record.name, 'Corporate Tax 2026')
        self.assertEqual(record.due_date, date(2027, 9, 30))
        self.assertAlmostEqual(record.revenue, 500000.0)
        self.assertAlmostEqual(record.accounting_income, 199000.0)
        self.assertAlmostEqual(record.income_tax_expense, 9000.0)
        self.assertAlmostEqual(record.total_assets, 1406000.0)
        self.assertAlmostEqual(record.total_equity, 859000.0)
        self.assertAlmostEqual(self._line(record, 'om_l10n_ae_corporate_tax.category_corporate_tax').amount, 9000.0)
        self.assertAlmostEqual(self._line(record, 'om_l10n_ae_corporate_tax.category_entertainment').amount, 18000.0)
        self.assertAlmostEqual(record.adjusted_income, 226000.0)
        self.assertAlmostEqual(record.net_interest, 11000.0)
        self.assertAlmostEqual(record.depreciation, 24000.0)
        self.assertFalse(record.interest_disallowed)
        self.assertAlmostEqual(record.taxable_income, 226000.0)
        # 9 % above the band of 100,000 set for the test
        self.assertAlmostEqual(record.tax_payable, 11340.0)

    def test_manual_line_kept_on_compute_again(self):
        record = self._return()
        record.action_compute()
        line = self._line(record, 'om_l10n_ae_corporate_tax.category_entertainment')
        line.amount = 20000.0
        self.assertTrue(line.is_manual)
        record.line_ids.create({'return_id': record.id, 'name': 'Arm length adjustment', 'amount': 5000.0})
        record.action_compute()
        self.assertAlmostEqual(line.amount, 20000.0)
        self.assertAlmostEqual(line.computed_amount, 18000.0)
        self.assertIn('Arm length adjustment', record.line_ids.mapped('name'))
        # a line from the books that nobody changed stays computed
        self.assertFalse(self._line(record, 'om_l10n_ae_corporate_tax.category_corporate_tax').is_manual)
        self.assertAlmostEqual(record.adjusted_income, 199000.0 + 9000.0 + 20000.0 + 5000.0)
        line.action_reset_to_books()
        self.assertAlmostEqual(line.amount, 18000.0)
        self.assertFalse(line.is_manual)

    def test_losses_cap(self):
        record = self._return(losses_bf=200000.0)
        record.action_compute()
        # 75 % of 226,000
        self.assertAlmostEqual(record.losses_used, 169500.0)
        self.assertAlmostEqual(record.taxable_income, 56500.0)
        self.assertAlmostEqual(record.losses_cf, 30500.0)
        self.assertEqual(record.tax_payable, 0.0)
        following = self.env['om.l10n.ae.ct.return'].create({
            'company_id': self.company.id, 'date_from': '2027-01-01', 'date_to': '2027-12-31'})
        following.action_compute()
        self.assertAlmostEqual(following.losses_bf, 30500.0)

    def test_interest_limitation(self):
        self.company.write({'om_ae_ct_interest_threshold': 0.0, 'om_ae_ct_interest_percent': 1.0})
        record = self._return()
        record.action_compute()
        # tax EBITDA 226,000 + 11,000 + 24,000: 1 % is 2,610 of deductible interest
        self.assertAlmostEqual(record.tax_ebitda, 261000.0)
        self.assertAlmostEqual(record.interest_disallowed, 8390.0)
        interest = record.line_ids.filtered(lambda line: line.code == 'interest')
        self.assertAlmostEqual(interest.amount, 8390.0)
        self.assertAlmostEqual(record.adjusted_income, 234390.0)
        self.assertAlmostEqual(record.interest_cf, 8390.0)

    def test_small_business_relief(self):
        record = self._return(sbr_elected=True)
        record.action_compute()
        # earlier periods not confirmed: no relief
        self.assertGreater(record.tax_payable, 0.0)
        self.assertIn('Small Business Relief does not apply', record.checks_html)
        record.sbr_earlier_below = True
        record.action_compute()
        self.assertEqual(record.tax_payable, 0.0)
        self.company.om_ae_ct_sbr_last_date = '2025-12-31'
        record.action_compute()
        self.assertGreater(record.tax_payable, 0.0)

    def test_free_zone(self):
        record = self._return(qfzp=True, qfzp_non_qualifying_revenue=20000.0, qfzp_taxed_income=50000.0)
        record.action_compute()
        self.assertAlmostEqual(record.tax_payable, 4500.0)
        # 5 % of 500,000 is 25,000: above it, the standard rates apply
        record.qfzp_non_qualifying_revenue = 30000.0
        record.action_compute()
        self.assertAlmostEqual(record.tax_payable, 11340.0)
        self.assertIn('de minimis not met', record.checks_html)

    def test_related_parties(self):
        customer = self.books['partners'][0]
        customer.write({'om_ae_related_party': 'related', 'om_ae_relationship': 'Common shareholder'})
        self.company.om_ae_ct_tp_category = 300000.0
        record = self._return()
        record.action_compute()
        line = record.related_line_ids
        self.assertEqual(line.partner_id, customer)
        self.assertAlmostEqual(line.income, 400000.0)
        self.assertIn('Related party income', record.checks_html)

    def test_provision_entry_and_export(self):
        record = self._return()
        record.action_compute()
        self.company.om_ae_ct_payable_account_id = self.books['tax_payable']
        record.action_create_provision()
        move = record.provision_move_id
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.date, date(2026, 12, 31))
        # 11,340 payable minus the 9,000 already booked
        self.assertAlmostEqual(move.amount_total, 2340.0)
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)
        pdf, _type = self.env['ir.actions.report']._render_qweb_pdf(
            'om_l10n_ae_corporate_tax.action_report_ct_return', record.ids)
        self.assertTrue(pdf)

    def test_filed_return_locked(self):
        record = self._return()
        record.action_compute()
        with self.assertRaises(UserError):
            record.action_file()
        record.write({'fta_reference': 'CT-2026-1', 'filing_date': '2027-06-30'})
        record.action_file()
        with self.assertRaises(UserError):
            record.foreign_tax_credit = 100.0
        with self.assertRaises(UserError):
            record.line_ids[0].amount = 1.0
        with self.assertRaises(UserError):
            record.action_compute()
        with self.assertRaises(UserError):
            record.unlink()
        record.action_draft()
        record.foreign_tax_credit = 100.0
        self.assertEqual(record.state, 'draft')

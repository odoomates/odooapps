import io
import zipfile

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_sa_reports.tests.common import saudi_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestSaZakat(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('sa')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.books = saudi_books(cls.env, cls.company)
        cls.zakat = cls.env['om.l10n.sa.zakat.return'].create({
            'company_id': cls.company.id, 'date_from': '2026-01-01', 'date_to': '2026-12-31'})
        cls.zakat.action_compute()

    def amounts(self, section):
        return {line.key or line.name: line.amount for line in self.zakat.line_ids if line.section == section}

    def test_base_from_the_statements(self):
        zakat = self.zakat
        equity = self.amounts('equity')
        self.assertEqual(equity['share_capital'], 1000000.0)
        self.assertEqual(equity['statutory_reserve'], 10000.0)
        # brought forward 200,000 less the 10,000 moved to the statutory reserve
        self.assertEqual(equity['retained_earnings'], 190000.0)
        # profit after zakat 351,000 less the other comprehensive loss of 5,000
        self.assertEqual(equity['net_profit'], 346000.0)
        self.assertEqual(equity['dividends'], -50000.0)
        self.assertEqual(zakat.equity_total, 1496000.0)
        self.assertEqual(self.amounts('liability')['employee_benefits'], 30000.0)
        self.assertEqual(self.amounts('deduction')['ppe'], 270000.0)
        self.assertEqual(self.amounts('adjustment')['zakat_tax'], 12000.0)
        self.assertEqual(zakat.net_profit, 351000.0)
        self.assertEqual(zakat.adjusted_profit, 363000.0)
        # the non-current liabilities are added up to the deducted assets only
        self.assertGreater(zakat.liability_total, zakat.deduction_total)
        self.assertEqual(zakat.liability_added, 270000.0)
        self.assertEqual(zakat.base_calculated, 1508000.0)
        self.assertEqual((zakat.base_rule, zakat.zakat_base), ('calculated', 1508000.0))

    def test_rate_of_the_year(self):
        # Gregorian year of 365 days: 2.5 % / 354 x 365
        self.assertEqual(self.zakat.rate, 2.5777)
        self.assertEqual(self.zakat.zakat_amount, 38871.72)
        self.zakat.year_type = 'hijri'
        self.assertEqual(self.zakat.rate, 2.5)
        self.assertEqual(self.zakat.zakat_amount, 37700.0)
        self.assertEqual(str(self.zakat.date_due), '2027-04-30')

    def test_minimum_and_maximum_limits(self):
        Line = self.env['om.l10n.sa.zakat.line']
        investment = Line.create({'return_id': self.zakat.id, 'section': 'deduction',
                                  'name': 'Investment in a Saudi company', 'amount': 1400000.0})
        self.assertTrue(investment.is_manual)
        # base below the adjusted net profit: the lower of the assets not deducted (+ adjustments) and that profit
        self.assertEqual(self.zakat.base_calculated, 268000.0)
        self.assertEqual(self.zakat.base_minimum, 363000.0)
        self.assertEqual((self.zakat.base_rule, self.zakat.zakat_base), ('minimum', 363000.0))
        investment.unlink()
        # a liability entered by hand above the deducted assets cannot lift the base above equity + adjustments
        Line.create({'return_id': self.zakat.id, 'section': 'equity', 'name': 'Shareholder loan', 'amount': -1600000.0})
        Line.create({'return_id': self.zakat.id, 'section': 'deduction', 'name': 'Deposit', 'amount': -500000.0})
        self.assertEqual(self.zakat.base_maximum, -92000.0)
        self.assertEqual(self.zakat.base_rule, 'maximum')
        self.assertEqual(self.zakat.zakat_base, 0.0)

    def test_manual_lines_kept(self):
        line = self.zakat.line_ids.filtered(lambda line: line.key == 'ppe')
        line.amount = 250000.0
        self.env['om.l10n.sa.zakat.line'].create({'return_id': self.zakat.id, 'section': 'adjustment',
                                                  'name': 'Provisions charged', 'amount': 8000.0})
        self.zakat.action_compute()
        self.assertEqual(line.amount, 250000.0)
        self.assertEqual(line.computed_amount, 270000.0)
        self.assertEqual(self.amounts('adjustment')['Provisions charged'], 8000.0)
        self.assertEqual(self.zakat.adjusted_profit, 371000.0)
        line.action_reset_to_books()
        self.assertEqual(line.amount, 270000.0)

    def test_shareholders(self):
        Shareholder = self.env['om.l10n.sa.zakat.shareholder']
        Shareholder.create([
            {'return_id': self.zakat.id, 'name': 'Saudi Holding', 'kind': 'saudi_gcc', 'share': 70.0},
            {'return_id': self.zakat.id, 'name': 'Foreign Partner', 'kind': 'foreign', 'share': 30.0}])
        self.assertEqual(self.zakat.zakat_share, 70.0)
        self.assertEqual(self.zakat.zakat_amount, 27210.2)
        self.assertEqual(self.zakat.income_tax_amount, 21780.0)
        with self.assertRaises(ValidationError):
            Shareholder.create({'return_id': self.zakat.id, 'name': 'Too much', 'share': 1.0})

    def test_provision_entry(self):
        action = self.zakat.action_create_provision()
        move = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.journal_id.code, 'ZAKAT')
        self.assertEqual(sorted((line.account_id.code, line.balance) for line in move.line_ids),
                         [('210900', -38871.72), ('440910', 38871.72)])
        with self.assertRaises(UserError):
            self.zakat.action_create_provision()

    def test_filed_return_is_locked(self):
        with self.assertRaises(UserError):
            self.zakat.action_file()
        self.zakat.write({'zatca_reference': 'ZK-2026', 'filing_date': '2027-04-20'})
        self.zakat.action_file()
        with self.assertRaises(UserError):
            self.zakat.line_ids[0].amount = 1.0
        with self.assertRaises(UserError):
            self.zakat.action_compute()
        with self.assertRaises(UserError):
            self.zakat.unlink()

    def test_files(self):
        self.zakat.action_generate_xlsx()
        with zipfile.ZipFile(io.BytesIO(self.zakat.xlsx_file.content)) as book:
            self.assertIn('Zakat Base', book.read('xl/workbook.xml').decode())
        html, _type = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_sa_zakat.action_report_zakat_return', self.zakat.ids)
        self.assertIn(b'Zakat base', html)

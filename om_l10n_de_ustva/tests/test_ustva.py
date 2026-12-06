from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class UstvaCase(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.l10n_de_stnr = '2893081508152'
        cls.suffix = cls.company.chart_template[-5:]
        cls.partner = cls.env['res.partner'].create({'name': 'Kunde GmbH', 'company_id': cls.company.id})
        cls.eu_partner = cls.env['res.partner'].create({'name': 'Client SARL', 'company_id': cls.company.id})

    @classmethod
    def tax(cls, name):
        tax = cls.env['account.chart.template'].with_company(cls.company).ref('%s_%s' % (name, cls.suffix))
        tax.active = True
        return tax

    @classmethod
    def move(cls, move_type, day, price, tax_name, partner=None):
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': (partner or cls.partner).id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({
                'name': tax_name, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(cls.tax(tax_name).ids)],
            })],
        })
        move.action_post()
        return move

    @classmethod
    def november_books(cls):
        cls.move('out_invoice', date(2026, 11, 3), 10000.40, 'tax_ust_19')
        cls.move('out_invoice', date(2026, 11, 4), 2000.0, 'tax_ust_7')
        cls.move('out_invoice', date(2026, 11, 5), 5000.0, 'tax_eu_sale', cls.eu_partner)
        cls.move('in_invoice', date(2026, 11, 6), 3000.0, 'tax_vst_19')
        cls.move('in_invoice', date(2026, 11, 7), 1000.0, 'tax_eu_19_purchase', cls.eu_partner)
        # construction service received (§ 13b (2) No. 4 UStG): the recipient owes the tax
        cls.move('in_invoice', date(2026, 11, 8), 2000.0, 'tax_ust_vst_19_purchase_13b_bau')
        # another month, not in the return
        cls.move('out_invoice', date(2026, 10, 30), 777.0, 'tax_ust_19')

    def new_return(self, day=date(2026, 11, 1), **values):
        return self.env['om.l10n.de.ustva'].create({
            'company_id': self.company.id, 'period_type': 'monthly', 'date_from': day, 'extension': False,
            **values})

    def line(self, record, code):
        return record.line_ids.filtered(lambda line: line.report_line_id.code == code)


class UstvaTests:

    def test_return_figures(self):
        self.november_books()
        record = self.new_return()
        record.action_compute()
        expected = {
            'DE_81': (10000.0, 1900.08),    # the base in whole euros, the tax with cents
            'DE_86': (2000.0, 140.0),
            'DE_41': (5000.0, 0.0),
            'DE_89': (1000.0, 190.0),
            'DE_84': (2000.0, 380.0),
            'DE_60': (0.0, 0.0),            # the recipient's § 13b base is Kz 84, not Kz 60
            'DE_66': (0.0, 570.0),
            'DE_61': (0.0, 190.0),
            'DE_67': (0.0, 380.0),
        }
        for code, (base, tax) in expected.items():
            with self.subTest(code=code):
                line = self.line(record, code)
                self.assertAlmostEqual(line.base, base)
                self.assertAlmostEqual(line.tax, tax)
        self.assertEqual(self.line(record, 'DE_81').box, '81')
        self.assertEqual(self.line(record, 'DE_35').box, '35/36')
        self.assertAlmostEqual(self.line(record, 'DE_LINE36').tax, 2610.08)
        self.assertAlmostEqual(record.advance, 1470.08)
        self.assertAlmostEqual(record.amount_due, 1470.08)
        self.assertEqual(record.name, 'UStVA 2026-11')

    def test_kz83_is_the_one_of_the_tax_report(self):
        self.november_books()
        record = self.new_return()
        record.action_compute()
        report = record._om_report()
        self.assertAlmostEqual(record.amount_due, record._om_evaluator()._term(report.id, 'DE_83', 'tax'))

    def test_line_changed_by_hand_is_kept(self):
        self.november_books()
        record = self.new_return()
        record.action_compute()
        line = self.line(record, 'DE_66')
        line.tax = 600.0
        self.assertTrue(line.is_manual)
        record.action_compute()
        self.assertAlmostEqual(line.tax, 600.0)
        self.assertAlmostEqual(line.books_tax, 570.0)
        self.assertAlmostEqual(record.amount_due, 1440.08, msg="Kz 83 follows the figure changed by hand")
        line.action_reset_to_computed()
        self.assertAlmostEqual(line.tax, 570.0)
        self.assertAlmostEqual(record.amount_due, 1470.08)

    def test_base_in_whole_euros_is_checked(self):
        self.november_books()
        record = self.new_return()
        record.action_compute()
        self.line(record, 'DE_81').base = 10000.5
        record.action_run_checks()
        self.assertIn('whole_euros', record.check_ids.mapped('code'))

    def test_special_advance_payment_in_december(self):
        self.env['om.l10n.de.ustva.svz'].create({'company_id': self.company.id, 'year': 2026,
                                                 'previous_total': 44000.0})
        self.move('out_invoice', date(2026, 12, 3), 10000.0, 'tax_ust_19')
        december = self.new_return(date(2026, 12, 1), extension=True)
        december.action_compute()
        self.assertAlmostEqual(december.special_prepayment, 4000.0)
        self.assertAlmostEqual(december.advance, 1900.0)
        self.assertAlmostEqual(december.amount_due, 1900.0 - 4000.0)
        november = self.new_return(date(2026, 11, 1), extension=True)
        november.action_compute()
        self.assertAlmostEqual(november.special_prepayment, 0.0)
        without = self.new_return(date(2026, 12, 1), extension=False, is_correction=True)
        without.action_compute()
        self.assertAlmostEqual(without.special_prepayment, 0.0, msg="no extension, no special advance payment")

    def test_special_advance_payment_from_last_year(self):
        self.move('out_invoice', date(2025, 3, 3), 10000.0, 'tax_ust_19')
        self.move('out_invoice', date(2025, 7, 3), 1000.0, 'tax_ust_19')
        march = self.new_return(date(2025, 3, 1))
        march.action_compute()
        july = self.new_return(date(2025, 7, 1))
        july.action_compute()
        # the July return is corrected: the corrected return replaces it
        self.move('out_invoice', date(2025, 7, 20), 1000.0, 'tax_ust_19')
        july_corrected = self.new_return(date(2025, 7, 1), is_correction=True)
        july_corrected.action_compute()
        prepayment = self.env['om.l10n.de.ustva.svz'].create({'company_id': self.company.id, 'year': 2026})
        prepayment.action_compute()
        self.assertAlmostEqual(prepayment.previous_total, 1900.0 + 380.0)
        self.assertAlmostEqual(prepayment.amount, 207.0, msg="one eleventh, in whole euros")
        prepayment.previous_total = -500.0
        self.assertAlmostEqual(prepayment.amount, 0.0, msg="a surplus gives no special advance payment")

    def test_due_date(self):
        self.assertEqual(self.new_return().date_due, date(2026, 12, 10))
        # 10 January 2027 is a Sunday: the next Monday
        extended = self.new_return(date(2026, 11, 1), extension=True, is_correction=True)
        self.assertEqual(extended.date_due, date(2027, 1, 11))
        extended.extension = False
        self.assertEqual(extended.date_due, date(2026, 12, 10), "the due date follows the extension")
        quarter = self.new_return(date(2026, 7, 1), period_type='quarterly')
        self.assertEqual(quarter.date_to, date(2026, 9, 30))
        self.assertEqual(quarter.date_due, date(2026, 10, 12), "10 October 2026 is a Saturday")

    def test_periods(self):
        self.new_return()
        with self.assertRaises(ValidationError):
            self.new_return()
        self.new_return(is_correction=True)
        with self.assertRaises(ValidationError):
            self.new_return(date(2026, 11, 2), is_correction=True)
        with self.assertRaises(ValidationError):
            self.new_return(date(2026, 2, 1), period_type='quarterly')
        with self.assertRaises(ValidationError):
            self.new_return(date(2026, 1, 1), period_type='yearly')

    def test_checks_and_filing(self):
        self.november_books()
        record = self.new_return()
        record.action_compute()
        codes = record.check_ids.mapped('code')
        self.assertNotIn('company_vat', codes, "the return is filed under the tax number")
        self.assertNotIn('tax_number', codes)
        self.assertNotIn('no_box', codes, "the input VAT reaches Kz 66 through its tax line")
        record.write({'reference': 'et-abc-123', 'filing_date': date(2026, 12, 9)})
        record.action_file()
        self.assertEqual(record.state, 'filed')
        with self.assertRaises(UserError):
            record.offset_requested = True
        with self.assertRaises(UserError):
            self.line(record, 'DE_66').tax = 1.0
        with self.assertRaises(UserError):
            record.unlink()
        # a document entered later goes to a corrected return of the period, without the late-entry error
        self.move('out_invoice', date(2026, 11, 20), 100.0, 'tax_ust_19')
        corrected = self.new_return(is_correction=True)
        corrected.action_compute()
        self.assertNotIn('after_filing', corrected.check_ids.mapped('code'))
        self.assertAlmostEqual(self.line(corrected, 'DE_81').base, 10100.0)

    def test_tax_number_is_required(self):
        self.company.l10n_de_stnr = False
        record = self.new_return()
        record.action_compute()
        self.assertIn('tax_number', record.check_ids.mapped('code'))

    def test_kennzahlen_and_pdf(self):
        self.november_books()
        record = self.new_return(offset_requested=True)
        record.action_compute()
        entries = {kz: value for kz, _name, value in record._de_kennzahlen()}
        self.assertEqual(entries['81'], '10.000')
        self.assertEqual(entries['66'], '570,00')
        self.assertEqual(entries['83'], '1.470,08')
        self.assertEqual(entries['29'], '1')
        html, _type = self.env['ir.actions.report']._render_qweb_html('om_l10n_de_ustva.report_ustva', record.ids)
        html = html.decode()
        self.assertIn('1.900,08', html)
        self.assertIn('10.000', html)
        prepayment = self.env['om.l10n.de.ustva.svz'].create({'company_id': self.company.id, 'year': 2026,
                                                              'previous_total': 44000.0})
        html, _type = self.env['ir.actions.report']._render_qweb_html('om_l10n_de_ustva.report_svz',
                                                                      prepayment.ids)
        self.assertIn('4.000', html.decode())
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUstvaSkr03(UstvaCase, UstvaTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr03')
    def setUpClass(cls):
        super().setUpClass()


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUstvaSkr04(UstvaCase, UstvaTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr04')
    def setUpClass(cls):
        super().setUpClass()

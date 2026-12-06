from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_de_zm.models import bop_csv


class ZmCase(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = 'DE123456788'
        cls.suffix = cls.company.chart_template[-5:]
        cls.french = cls.env['res.partner'].create({
            'name': 'Client SARL', 'vat': 'FR23334175221', 'country_id': cls.env.ref('base.fr').id})
        cls.austrian = cls.env['res.partner'].create({
            'name': 'Kunde Wien GmbH', 'vat': 'ATU13585627', 'country_id': cls.env.ref('base.at').id})
        cls.greek = cls.env['res.partner'].create({
            'name': 'Pelatis AE', 'vat': 'EL094259216', 'country_id': cls.env.ref('base.gr').id})
        cls.no_vat = cls.env['res.partner'].create({'name': 'Client sans TVA', 'country_id': cls.env.ref('base.fr').id})

    @classmethod
    def tax(cls, name):
        tax = cls.env['account.chart.template'].with_company(cls.company).ref('%s_%s' % (name, cls.suffix))
        tax.active = True
        return tax

    @classmethod
    def move(cls, move_type, day, price, tax_name, partner):
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({
                'name': tax_name, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(cls.tax(tax_name).ids)],
            })],
        })
        move.action_post()
        return move

    @classmethod
    def november_books(cls):
        cls.move('out_invoice', date(2026, 11, 3), 5000.75, 'tax_eu_sale', cls.french)
        cls.move('out_invoice', date(2026, 11, 4), 1500.0, 'tax_eu_sale', cls.french)
        cls.move('out_refund', date(2026, 11, 5), 500.0, 'tax_eu_sale', cls.french)
        cls.move('out_invoice', date(2026, 11, 6), 2000.0, 'tax_free_eu', cls.austrian)
        cls.move('out_invoice', date(2026, 11, 7), 3000.0, 'tax_ust_19_3eck_first', cls.greek)
        # domestic sale and another month: not in the report
        cls.move('out_invoice', date(2026, 11, 8), 900.0, 'tax_ust_19', cls.french)
        cls.move('out_invoice', date(2026, 10, 30), 777.0, 'tax_eu_sale', cls.french)

    def new_report(self, day=date(2026, 11, 1), **values):
        return self.env['om.l10n.de.zm'].create({
            'company_id': self.company.id, 'period_type': 'monthly', 'date_from': day, **values})

    def lines(self, record):
        return {(line.kind, line.country_code, line.vat_number): line.base for line in record.line_ids}


class ZmTests:

    def test_lines_per_customer_and_type(self):
        self.november_books()
        record = self.new_report()
        record.action_compute()
        self.assertEqual(self.lines(record), {
            ('L', 'FR', '23334175221'): 6000.0,     # 5000.75 + 1500 - 500, cents dropped
            ('S', 'AT', 'U13585627'): 2000.0,
            ('D', 'EL', '094259216'): 3000.0,
        })
        self.assertAlmostEqual(record.total_goods, 6000.0)
        self.assertAlmostEqual(record.total_services, 2000.0)
        self.assertAlmostEqual(record.total_triangular, 3000.0)
        self.assertEqual(record.date_due, date(2026, 12, 25))

    def test_csv_file(self):
        self.november_books()
        record = self.new_report()
        record.action_compute()
        [content] = record._zm_csv_files()
        self.assertEqual(content.decode('iso-8859-15').split('\r\n'), [
            '#v' + bop_csv.CSV_VERSION,
            'Laenderkennzeichen,USt-IdNr.,Betrag(EUR),Art der Leistung',
            'FR,23334175221,6000,L',
            'AT,U13585627,2000,S',
            'EL,094259216,3000,D',
            '',
        ])
        action = record.action_export_csv()
        self.assertIn('/web/content/', action['url'])

    def test_csv_builder(self):
        rows = [('FR', '1%010d' % index, 10, 'L') for index in range(1500)] + [('FR', '10000000000', 5, 'L')]
        files = bop_csv.build_files(rows)
        self.assertEqual(len(files), 2, "1,000 lines per file at most")
        first = files[0].decode('iso-8859-15').splitlines()
        self.assertEqual(len(first), 1002)
        self.assertIn('FR,10000000000,15,L', first, "lines alike but for the amount are added up")
        self.assertEqual(bop_csv.build_files([('FR', '123456789', 0, 'L')]), [], "zero lines are left out")
        self.assertEqual(bop_csv.split_vat('GR 094259216'), ('EL', '094259216'))
        self.assertEqual(bop_csv.split_vat('094259216', 'GR'), ('EL', '094259216'))
        self.assertEqual(bop_csv.line_problem('DE', '123456789', 'L'), 'country')
        self.assertEqual(bop_csv.line_problem('XI', '123456789', 'S'), 'xi')
        self.assertEqual(bop_csv.line_problem('FR', '', 'L'), 'vat')
        self.assertIsNone(bop_csv.line_problem('FR', '23334175221', 'L'))

    def test_customer_without_vat_is_refused(self):
        self.move('out_invoice', date(2026, 11, 3), 1000.0, 'tax_eu_sale', self.no_vat)
        record = self.new_report()
        record.action_compute()
        self.assertIn('line_vat', record.check_ids.mapped('code'))
        with self.assertRaises(UserError):
            record._zm_csv_files()
        record.write({'reference': 'zm-1', 'filing_date': date(2026, 12, 20)})
        with self.assertRaises(UserError):
            record.action_file()

    def test_line_changed_by_hand_and_adjustment(self):
        self.november_books()
        record = self.new_report()
        record.action_compute()
        line = record.line_ids.filtered(lambda line: line.kind == 'S')
        line.base = 2100.0
        self.assertTrue(line.is_manual)
        record.action_compute()
        self.assertAlmostEqual(line.base, 2100.0)
        self.assertIn('books_s', record.check_ids.mapped('code'), "the lines no longer match grid 21")
        line.action_reset_to_computed()
        self.assertAlmostEqual(line.base, 2000.0)
        goods = record.line_ids.filtered(lambda line: line.kind == 'L')
        self.env['om.l10n.de.zm.adjustment'].create({
            'return_id': record.id, 'line_id': goods.id, 'reason': 'correction', 'base': -250.0})
        self.assertAlmostEqual(goods.base, 5750.0)
        record.action_compute()
        self.assertAlmostEqual(goods.base, 5750.0, "the adjustment stays when computed again")

    def test_filing_and_late_documents(self):
        self.november_books()
        record = self.new_report()
        record.action_compute()
        record.write({'reference': 'zm-1', 'filing_date': date(2026, 12, 20)})
        self.move('out_invoice', date(2026, 11, 20), 100.0, 'tax_eu_sale', self.austrian)
        with self.assertRaises(UserError):
            record.action_file()
        record.action_compute()
        record.action_file()
        self.assertEqual(record.state, 'filed')
        with self.assertRaises(UserError):
            record.line_ids[0].base = 1.0

    def test_quarter_limit(self):
        self.move('out_invoice', date(2026, 7, 3), 30000.0, 'tax_eu_sale', self.french)
        self.move('out_invoice', date(2026, 8, 3), 25000.0, 'tax_ust_19_3eck_first', self.greek)
        record = self.new_report(date(2026, 7, 1), period_type='quarterly')
        record.action_compute()
        [check] = record.check_ids.filtered(lambda check: check.code == 'quarter_limit')
        self.assertIn('31.08.2026', check.message)
        self.assertEqual(record.date_due, date(2026, 10, 26), "25 October 2026 is a Sunday")

    def test_periods(self):
        self.new_report()
        with self.assertRaises(ValidationError):
            self.new_report()
        with self.assertRaises(ValidationError):
            self.new_report(date(2026, 2, 1), period_type='quarterly')
        with self.assertRaises(ValidationError):
            self.new_report(date(2026, 1, 1), period_type='yearly')

    def test_working_papers(self):
        self.november_books()
        record = self.new_report()
        record.action_compute()
        data = record._om_export_data()
        self.assertEqual(len(data['boxes']), 3)
        self.assertEqual(len(data['details']), 5, "the items customer by customer, once each")
        html, _type = self.env['ir.actions.report']._render_qweb_html('om_l10n_de_zm.report_zm', record.ids)
        self.assertIn('23334175221', html.decode())
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestZmSkr03(ZmCase, ZmTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr03')
    def setUpClass(cls):
        super().setUpClass()


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestZmSkr04(ZmCase, ZmTests):
    allow_inherited_tests_method = True

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr04')
    def setUpClass(cls):
        super().setUpClass()

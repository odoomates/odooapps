import io
import zipfile
from collections import defaultdict
from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_de_datev.models import datev_format as fmt


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestDatevExport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('de')
    @AccountTestInvoicingCommon.setup_chart_template('de_skr03')
    def setUpClass(cls):
        super().setUpClass()
        # the messages checked below are the English ones, whatever the language of the database
        cls.env = cls.env(context=dict(cls.env.context, lang='en_US'))
        cls.company = cls.company_data['company'].with_env(cls.env)
        cls.company.write({
            'name': 'Schwarzwald Testwerk GmbH', 'city': 'Freiburg', 'zip': '79098',
            'country_id': cls.env.ref('base.de').id,
            'om_datev_consultant_number': 29098, 'om_datev_client_number': 55003,
        })
        ref = cls.env['account.chart.template'].with_company(cls.company).ref
        cls.vat19, cls.vat7, cls.input19 = ref('tax_ust_19_skr03'), ref('tax_ust_7_skr03'), ref('tax_vst_19_skr03')
        cls.eu_supply = ref('tax_eu_sale_skr03')
        Partner = cls.env['res.partner']
        cls.customer = Partner.create({'name': 'Müller & Söhne KG', 'vat': 'DE811569869', 'street': 'Hauptstraße 5',
                                       'zip': '79100', 'city': 'Freiburg', 'country_id': cls.env.ref('base.de').id})
        cls.eu_customer = Partner.create({'name': 'Outils Lyon SARL', 'vat': 'FR23334175221',
                                          'country_id': cls.env.ref('base.fr').id})
        cls.vendor = Partner.create({'name': 'Stahlhandel Süd GmbH', 'zip': 'D-70173'})

    def account(self, code, company=None):
        company = company or self.company
        return self.env['account.account'].with_company(company).search(
            [('code', '=', code), ('company_ids', 'in', company.id)], limit=1)

    def document(self, move_type, partner, day, lines, ref=None):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day, 'date': day, 'ref': ref,
            'invoice_line_ids': [Command.create({
                'name': name, 'account_id': self.account(code).id, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(taxes.ids)],
            }) for name, code, price, taxes in lines],
        })
        move.action_post()
        return move

    def export(self, content='booking', **values):
        if not self.company.fiscalyear_lock_date:
            self.company.fiscalyear_lock_date = date(2026, 10, 31)
        wizard = self.env['om.l10n.de.datev.export'].create({
            'company_id': self.company.id, 'date_from': date(2026, 10, 1), 'date_to': date(2026, 10, 31),
            'content': content, **values})
        files, issues = wizard._om_build()
        return wizard, files, issues

    def booking_rows(self, files):
        rows = []
        for kind, _name, text, _count in files:
            if kind == 'booking':
                rows += fmt.read_rows(text)[2:]
        return rows

    def balances(self, rows):
        """ Account balances (debit positive) the rows give in DATEV, without the tax DATEV adds itself. """
        result = defaultdict(float)
        for row in rows:
            value = float(row[0].replace(',', '.'))
            sign = 1 if row[1] == 'S' else -1
            result[row[6]] += sign * value
            result[row[7]] -= sign * value
        return {key: round(value, 2) for key, value in result.items() if round(value, 2)}

    def test_invoice_gross_with_tax_key(self):
        """ An invoice line with a tax that has a DATEV key is exported gross with the key on the revenue account
        (Gegenkonto) against the customer's personal account; the tax line is left out (DATEV books it). """
        invoice = self.document('out_invoice', self.customer, date(2026, 10, 3), [
            ('Fräsen', '8400', 1000.0, self.vat19), ('Fachbuch', '8300', 50.0, self.vat7)])
        _wizard, files, issues = self.export()
        self.assertFalse(issues['error'])
        rows = self.booking_rows(files)
        number = str(self.customer.with_company(self.company).om_datev_customer_account)
        self.assertEqual(number, '10000', "first number of the customer range for account length 4")
        self.assertEqual([r[:11] for r in rows], [
            ['1190,00', 'S', '', '', '', '', number, '8400', '3', '0310', invoice.name],
            ['53,50', 'S', '', '', '', '', number, '8300', '2', '0310', invoice.name],
        ])
        self.assertEqual(rows[0][116], invoice.invoice_date_due.strftime('%d%m%Y'), "due date in Fälligkeit")
        self.assertEqual(rows[0][113], '1', "a locked period is locked in DATEV (Festschreibung)")

    def test_rows_rebuild_the_odoo_balances(self):
        """ Payments, refunds, bills, a bill without tax and a three-line entry: the rows give every account the
        balance it has in Odoo, the gross lines carrying their tax. """
        invoice = self.document('out_invoice', self.customer, date(2026, 10, 3), [('A', '8400', 1000.0, self.vat19)])
        self.document('out_refund', self.customer, date(2026, 10, 20), [('B', '8400', 100.0, self.vat19)])
        self.document('in_invoice', self.vendor, date(2026, 10, 5), [
            ('Stahl', '3400', 400.0, self.input19), ('Papier', '4930', 30.0, self.input19),
            ('Fracht', '4930', 0.01, self.input19)], ref='RE 2026.0815')
        self.document('in_invoice', self.vendor, date(2026, 10, 6), [('Ohne Steuer', '3400', 300.0, self.env['account.tax'])])
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create(
            {'payment_date': date(2026, 10, 25)})._create_payments()
        misc = self.env['account.move'].create({'journal_id': self.company_data['default_journal_misc'].id,
            'date': date(2026, 10, 31), 'line_ids': [
                Command.create({'name': 'AfA', 'account_id': self.account('4830').id, 'debit': 250.0}),
                Command.create({'name': 'AfA Kfz', 'account_id': self.account('4832').id, 'debit': 150.0}),
                Command.create({'name': 'Maschinen', 'account_id': self.account('0210').id, 'credit': 400.0})]})
        misc.action_post()
        _wizard, files, issues = self.export()
        self.assertFalse(issues['error'])
        rows = self.booking_rows(files)
        expected = defaultdict(float)
        company = self.company
        moves = self.env['account.move'].search([('company_id', '=', company.id), ('state', '=', 'posted')])
        for line in moves.line_ids:
            if line.tax_line_id.l10n_de_datev_code:
                continue  # booked by DATEV from the gross line
            if line.account_id.account_type in ('asset_receivable', 'liability_payable'):
                kind = 'customer' if line.account_id.account_type == 'asset_receivable' else 'vendor'
                key = str(line.partner_id.with_company(company)['om_datev_%s_account' % kind])
            else:
                key = str(int(line.account_id.code))
            gross = line.balance
            if line.tax_ids.l10n_de_datev_code and not line.tax_line_id:
                gross += sum(moves.line_ids.filtered(
                    lambda l, m=line.move_id, t=line.tax_ids: l.move_id == m and l.tax_line_id == t).mapped('balance')) \
                    * line.balance / sum(line.move_id.line_ids.filtered(
                        lambda l, t=line.tax_ids: t in l.tax_ids and not l.tax_line_id).mapped('balance'))
            expected[key] += gross
        expected = {key: round(value, 2) for key, value in expected.items() if round(value, 2)}
        self.assertEqual(self.balances(rows), expected)
        payment_row = next(r for r in rows if r[9] == '2510')
        self.assertEqual(payment_row[6:8], ['10000', str(int(invoice.matched_payment_ids.outstanding_account_id.code))])
        self.assertEqual(payment_row[10], invoice.name, "the payment carries the invoice number (open item key)")
        bill_row = next(r for r in rows if r[13] == 'Stahl')
        self.assertEqual(bill_row[:2], ['476,00', 'H'])
        tax_cents = sum(float(r[0].replace(',', '.')) for r in rows if r[13] in ('Papier', 'Fracht'))
        self.assertAlmostEqual(tax_cents, 35.71, 2, "the tax of a bill is split over its lines to the cent")

    def test_open_period_needs_consent_and_is_not_locked(self):
        self.document('out_invoice', self.customer, date(2026, 11, 3), [('A', '8400', 100.0, self.vat19)])
        self.company.fiscalyear_lock_date = date(2026, 10, 31)
        wizard = self.env['om.l10n.de.datev.export'].create({
            'company_id': self.company.id, 'date_from': date(2026, 11, 1), 'date_to': date(2026, 11, 30)})
        with self.assertRaisesRegex(UserError, 'not locked'):
            wizard._om_build()
        wizard.allow_open_period = True
        files, _issues = wizard._om_build()
        booking = next(text for kind, _n, text, _c in files if kind == 'booking')
        header = fmt.read_rows(booking)[0]
        self.assertEqual(header[20], '0', "an open period is never locked in DATEV")
        self.assertEqual(fmt.read_rows(booking)[2][113], '0')

    def test_settings_and_fiscal_year_are_checked(self):
        with self.assertRaisesRegex(UserError, 'one fiscal year'):
            self.export(date_from=date(2026, 12, 1), date_to=date(2027, 1, 31), allow_open_period=True)
        self.company.om_datev_client_number = 0
        with self.assertRaisesRegex(UserError, 'Mandantennummer'):
            self.export()
        with self.assertRaises(ValidationError):
            self.company.om_datev_consultant_number = 999

    def test_personal_accounts_kept_and_unique(self):
        self.document('out_invoice', self.customer, date(2026, 10, 3), [('A', '8400', 100.0, self.vat19)])
        self.document('out_invoice', self.eu_customer, date(2026, 10, 4), [('B', '8125', 100.0, self.eu_supply)])
        self.document('in_invoice', self.vendor, date(2026, 10, 5), [('C', '3400', 100.0, self.input19)])
        self.export('partner')
        customer = self.customer.with_company(self.company)
        self.assertEqual((customer.om_datev_customer_account, self.eu_customer.with_company(self.company)
                          .om_datev_customer_account), (10000, 10001))
        self.assertEqual(self.vendor.with_company(self.company).om_datev_vendor_account, 70000)
        self.assertFalse(customer.om_datev_vendor_account)
        _wizard, files, issues = self.export('all')
        self.assertEqual(customer.om_datev_customer_account, 10000, "numbers are kept between exports")
        with self.assertRaises(ValidationError):
            self.vendor.with_company(self.company).om_datev_vendor_account = 69999
        with self.assertRaises(ValidationError):
            self.eu_customer.with_company(self.company).om_datev_customer_account = 10000
        partners = fmt.read_rows(next(t for k, _n, t, _c in files if k == 'partner'))[2:]
        by_number = {row[0]: row for row in partners}
        self.assertEqual(by_number['10001'][8:10], ['FR', '23334175221'], "EU VAT split in country and number")
        self.assertEqual(by_number['10000'][1], 'Müller & Söhne KG')
        self.assertEqual(by_number['70000'][17], '', "a postcode with letters is left out")
        self.assertIn('postcode', ' '.join(issues['warning']))
        eu_row = next(r for r in self.booking_rows(files) if r[7] == '8125')
        self.assertEqual(eu_row[39], 'FR23334175221', "EU VAT number of the customer on an EU sale")

    def test_automatic_accounts(self):
        """ On a DATEV automatic account the tax key is left out when Odoo booked the tax, and key 40 cancels the
        automatic tax when Odoo booked none. """
        self.company.om_datev_auto_account_ids = self.account('8400') | self.account('3400')
        self.document('out_invoice', self.customer, date(2026, 10, 3), [('A', '8400', 100.0, self.vat19)])
        self.document('in_invoice', self.vendor, date(2026, 10, 5), [('B', '3400', 100.0, self.env['account.tax'])])
        rows = self.booking_rows(self.export()[1])
        self.assertEqual([(r[0], r[7], r[8]) for r in rows], [('119,00', '8400', ''), ('100,00', '3400', '40')])

    def test_files_pass_the_format_checks(self):
        """ Every file of an export passes the checker of the DATEV format description, in both character sets;
        an export of several files is a ZIP. """
        self.document('out_invoice', self.customer, date(2026, 10, 3), [('Fräsen "Spezial"; €', '8400', 10.0, self.vat19)])
        for encoding in ('cp1252', 'utf-8'):
            wizard = self.export('all', encoding=encoding)[0]
            wizard.action_export()
            self.assertTrue(wizard.datev_file, wizard.check_html)
            self.assertTrue(wizard.datev_filename.endswith('.zip'))
            archive = zipfile.ZipFile(io.BytesIO(wizard.datev_file))
            self.assertEqual(len(archive.namelist()), 3)
            for name in archive.namelist():
                data = archive.read(name)
                self.assertEqual(fmt.check(data)[0], [], name)
                if encoding == 'utf-8':
                    self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
            booking = next(n for n in archive.namelist() if 'Buchungsstapel' in n)
            self.assertEqual(fmt.read_rows(archive.read(booking))[2][13], 'Fräsen "Spezial"; €')

    def test_month_files_and_skr04(self):
        company = self.env['res.company'].create({'name': 'Bodensee Testwerk GmbH', 'country_id': self.env.ref('base.de').id,
                                                   'currency_id': self.env.ref('base.EUR').id})
        self.env.user.company_ids |= company
        self.env['account.chart.template'].try_loading('de_skr04', company=company, install_demo=False)
        self.assertEqual(company.chart_template, 'de_skr04')
        company.write({'om_datev_consultant_number': 29098, 'om_datev_client_number': 55004,
                       'fiscalyear_lock_date': date(2026, 12, 31)})
        company.fiscalyear_lock_date = False
        Move = self.env['account.move'].with_company(company)
        for day in (date(2026, 10, 3), date(2026, 11, 3)):
            Move.create({'move_type': 'out_invoice', 'partner_id': self.customer.id, 'invoice_date': day,
                         'invoice_line_ids': [Command.create({'name': 'X', 'price_unit': 100.0,
                             'account_id': self.account('4400', company).id,
                             'tax_ids': [Command.set(self.env['account.chart.template'].with_company(company)
                                                     .ref('tax_ust_19_skr04').ids)]})]}).action_post()
        wizard = self.env['om.l10n.de.datev.export'].with_company(company).create({
            'company_id': company.id, 'date_from': date(2026, 10, 1), 'date_to': date(2026, 11, 30)})
        company.fiscalyear_lock_date = date(2026, 12, 31)
        files, issues = wizard._om_build()
        self.assertFalse(issues['error'])
        bookings = [(name, fmt.read_rows(text)) for kind, name, text, _c in files if kind == 'booking']
        self.assertEqual([name for name, _rows in bookings], [
            'EXTF_Buchungsstapel_20261001_20261031.csv', 'EXTF_Buchungsstapel_20261101_20261130.csv'])
        header = bookings[0][1][0]
        self.assertEqual((header[14], header[15], header[26], header[11]), ('20261001', '20261031', '04', '55004'))
        self.assertEqual(bookings[1][1][2][7], '4400')

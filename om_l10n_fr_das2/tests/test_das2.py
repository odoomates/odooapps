from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_fr_das2.models import das2_file


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestDas2(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('fr')
    @AccountTestInvoicingCommon.setup_chart_template('fr_comp')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({
            'name': 'Atelier Héloïse SARL', 'street': '25 bis rue des Acacias', 'zip': '75011', 'city': 'Paris',
            'country_id': cls.env.ref('base.fr').id, 'l10n_fr_siret': '73282932000074', 'ape': '6201Z',
        })
        cls.bank = cls.company_data['default_journal_bank']
        cls.outstanding = cls.env['account.account'].create({
            'code': '580900', 'name': 'Outstanding payments', 'account_type': 'asset_current', 'reconcile': True,
            'company_ids': [Command.link(cls.company.id)]})
        cls.vat20 = cls.env['account.chart.template'].with_company(cls.company).ref('tva_acq_normale')
        address = {'street': '3 avenue Foch', 'zip': '69006', 'city': 'Lyon', 'country_id': cls.env.ref('base.fr').id}
        Partner = cls.env['res.partner']
        cls.lawyer = Partner.create({'name': 'Jean DUPONT', 'om_das2_profession': 'Avocat', **address})
        cls.agency = Partner.create({'name': 'Agence Martin', 'vat': 'FR83404833048', 'l10n_fr_siret': '40483304800022',
                                     'om_das2_profession': 'Agent commercial', **address})
        cls.author = Partner.create({'name': 'Claire Leroy', 'om_das2_type': 'copyright',
                                     'om_das2_profession': 'Auteur', **address})

    def account(self, code):
        return self.env['account.account'].with_company(self.company).search(
            [('code', '=', code), ('company_ids', 'in', self.company.id)], limit=1)

    def bill(self, partner, date, lines, move_type='in_invoice'):
        """A posted bill: lines (account code, price, taxed)."""
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'name': code, 'account_id': self.account(code).id, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(self.vat20.ids if taxed else [])],
            }) for code, price, taxed in lines],
        })
        move.action_post()
        return move

    def pay(self, moves, date, amount=None):
        """A payment with its journal entry (outstanding account on the method), reconciled with the documents."""
        line = self.bank.outbound_payment_method_line_ids[:1]
        line.payment_account_id = self.outstanding
        values = {'payment_date': date, 'journal_id': self.bank.id, 'payment_method_line_id': line.id}
        if amount:
            values['amount'] = amount
        return self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=moves.ids).create(values)._create_payments()

    def declaration(self, year=2026, **values):
        declaration = self.env['om.l10n.fr.das2'].create({
            'year': year, 'company_id': self.company.id, 'contact_name': 'Anne Petit',
            'contact_phone': '+33 1 23 45 67 89', 'contact_email': 'anne@example.com', **values})
        declaration.action_compute()
        return declaration

    def line(self, declaration, partner):
        return declaration.line_ids.filtered(lambda line: line.partner_id == partner)

    # ------------------------------------------------------------------
    # Collection
    # ------------------------------------------------------------------

    def test_default_accounts(self):
        declaration = self.env['om.l10n.fr.das2'].create({'year': 2026})
        self.assertEqual(sorted(declaration.account_ids.mapped('code')),
                         ['622100', '622200', '622600', '622800', '651600'])

    def test_paid_in_the_year_with_vat(self):
        bill = self.bill(self.lawyer, '2025-11-20', [('622600', 3000, True)])
        self.pay(bill, '2026-01-15')
        self.assertFalse(self.declaration(2025).line_ids, "not paid in 2025: nothing to declare")
        line = self.line(self.declaration(2026), self.lawyer)
        self.assertEqual(line.amount_fees, 3600.0)
        self.assertEqual(line.amount_total, 3600.0)
        self.assertEqual((line.last_name, line.first_name, line.profession), ('DUPONT', 'Jean', 'Avocat'))
        self.assertEqual(line.move_ids, bill)

    def test_partial_payments_over_two_years(self):
        bill = self.bill(self.lawyer, '2026-10-01', [('622600', 5000, True)])
        self.pay(bill, '2026-12-20', amount=3000)
        self.pay(bill, '2027-01-10')
        self.assertEqual(self.line(self.declaration(2026), self.lawyer).amount_fees, 3000.0)
        self.assertEqual(self.line(self.declaration(2027), self.lawyer).amount_fees, 3000.0)

    def test_payment_without_journal_entry(self):
        """With full accounting a payment of a method without an outstanding account has no entry until it is
        matched with a bank transaction: it counts at its date."""
        bill = self.bill(self.lawyer, '2026-03-01', [('622600', 2500, False)])
        method = self.bank.outbound_payment_method_line_ids[:1]
        method.payment_account_id = False
        Move = type(self.env['account.move'])
        with patch.object(Move, '_get_invoice_in_payment_state', lambda self: 'in_payment'):
            payment = self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=bill.ids).create({
                    'payment_date': '2026-03-10', 'journal_id': self.bank.id,
                    'payment_method_line_id': method.id})._create_payments()
            self.assertFalse(payment.move_id)
            self.assertEqual(bill.payment_state, 'in_payment')
            self.assertEqual(self.line(self.declaration(), self.lawyer).amount_fees, 2500.0)
            self.assertFalse(self.declaration(2027).line_ids)

    def test_only_the_share_of_the_fee_accounts(self):
        bill = self.bill(self.agency, '2026-02-01', [('622200', 3000, True), ('606300', 3000, True)])
        self.pay(bill, '2026-02-15')
        line = self.line(self.declaration(), self.agency)
        self.assertEqual(line.amount_commissions, 3600.0, "only the commission part, with its VAT")
        self.assertEqual(line.amount_total, 3600.0)

    def test_credit_note_is_not_a_payment(self):
        bill = self.bill(self.lawyer, '2026-04-01', [('622600', 5000, False)])
        refund = self.bill(self.lawyer, '2026-04-05', [('622600', 1000, False)], move_type='in_refund')
        (bill | refund).line_ids.filtered(lambda line: line.display_type == 'payment_term').reconcile()
        self.pay(bill, '2026-04-20')
        self.assertEqual(self.line(self.declaration(), self.lawyer).amount_fees, 4000.0)

    def test_expense_paid_from_the_bank(self):
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.bank.id, 'date': '2026-06-30',
            'line_ids': [
                Command.create({'account_id': self.account('622600').id, 'debit': 2600, 'partner_id': self.lawyer.id,
                                'name': 'Fees'}),
                Command.create({'account_id': self.bank.default_account_id.id, 'credit': 2600, 'name': 'Fees'}),
            ],
        })
        move.action_post()
        self.assertEqual(self.line(self.declaration(), self.lawyer).amount_fees, 2600.0)

    def test_category_by_partner_then_account(self):
        self.pay(self.bill(self.author, '2026-01-10', [('622600', 3000, False)]), '2026-01-20')
        self.pay(self.bill(self.agency, '2026-01-10', [('622200', 2500, False), ('651600', 2500, False)]),
                 '2026-01-20')
        declaration = self.declaration()
        self.assertEqual(self.line(declaration, self.author).amount_copyright, 3000.0, "the partner type wins")
        agency = self.line(declaration, self.agency)
        self.assertEqual((agency.amount_commissions, agency.amount_copyright), (2500.0, 2500.0))

    def test_excluded_partner_and_other_accounts(self):
        self.agency.om_das2_excluded = True
        self.pay(self.bill(self.agency, '2026-05-01', [('622600', 9000, False)]), '2026-05-02')
        self.pay(self.bill(self.lawyer, '2026-05-01', [('622700', 9000, False)]), '2026-05-02')
        self.assertFalse(self.declaration().line_ids)

    def test_threshold(self):
        self.pay(self.bill(self.lawyer, '2026-03-01', [('622600', 2400, False)]), '2026-03-02')
        self.pay(self.bill(self.agency, '2026-03-01', [('622600', 2400.01, False)]), '2026-03-02')
        declaration = self.declaration()
        self.assertEqual(declaration.line_ids.partner_id, self.agency, "above 2,400 only")
        self.assertEqual((declaration.below_count, declaration.below_amount), (1, 2400.0))
        lower = self.declaration(threshold=1200)
        self.assertEqual(lower.line_ids.partner_id, self.agency | self.lawyer)

    def test_edited_lines_are_kept(self):
        self.pay(self.bill(self.lawyer, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        self.pay(self.bill(self.agency, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        declaration = self.declaration()
        self.line(declaration, self.lawyer).amount_allowances = 150
        manual = self.env['om.l10n.fr.das2.line'].create({
            'declaration_id': declaration.id, 'partner_id': self.author.id, 'amount_copyright': 5000})
        declaration.action_compute()
        lawyer = self.line(declaration, self.lawyer)
        self.assertEqual((lawyer.amount_fees, lawyer.amount_allowances, lawyer.is_manual), (3000.0, 150.0, True))
        self.assertIn(manual, declaration.line_ids)
        self.assertFalse(self.line(declaration, self.agency).is_manual)
        self.assertEqual(len(declaration.line_ids), 3)

    def test_declared_is_locked(self):
        self.pay(self.bill(self.agency, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        declaration = self.declaration()
        declaration.action_generate_file()
        declaration.action_done()
        with self.assertRaises(UserError):
            declaration.line_ids.amount_fees = 1
        with self.assertRaises(UserError):
            declaration.action_compute()
        declaration.action_draft()
        declaration.line_ids.amount_fees = 3100
        self.assertEqual(declaration.line_ids.amount_fees, 3100.0)

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def test_checks_block_the_file(self):
        nowhere = self.env['res.partner'].create({'name': 'Paul', 'country_id': self.env.ref('base.fr').id})
        self.pay(self.bill(nowhere, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        self.pay(self.bill(self.agency, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        self.agency.l10n_fr_siret = False
        declaration = self.declaration()
        issues = self.line(declaration, nowhere)._om_issues()
        errors = [message for level, message in issues if level == 'error']
        self.assertIn("The postal code must have 5 digits.", errors)
        self.assertIn("The city is missing.", errors)
        self.assertIn("The first name is missing.", errors)
        agency_issues = self.line(declaration, self.agency)._om_issues()
        self.assertIn(('warning', "The SIRET is missing."), agency_issues)
        self.assertGreaterEqual(declaration.error_count, 3)
        with self.assertRaises(UserError):
            declaration.action_generate_file()
        nowhere.write({'name': 'Paul Durand', 'zip': '13001', 'city': 'Marseille', 'street': '1 rue X'})
        self.company.l10n_fr_siret = False
        with self.assertRaisesRegex(UserError, 'SIRET of the company'):
            declaration.action_generate_file()

    # ------------------------------------------------------------------
    # File
    # ------------------------------------------------------------------

    def test_file_records(self):
        foreign = self.env['res.partner'].create({
            'name': 'Studio Berlin GmbH', 'vat': 'DE123456788', 'street': 'Kirchenstrasse 132', 'zip': '10115',
            'city': 'Berlin', 'country_id': self.env.ref('base.de').id, 'om_das2_profession': 'Design'})
        self.pay(self.bill(self.lawyer, '2026-03-01', [('622600', 2500.50, False)]), '2026-03-02')
        self.pay(self.bill(self.agency, '2026-03-01', [('622200', 2600.49, False)]), '2026-03-02')
        self.pay(self.bill(foreign, '2026-03-01', [('622600', 4000.50, False)]), '2026-03-02')
        declaration = self.declaration(activity='Conseil en informatique')
        declaration.action_generate_file()
        self.assertRegex(declaration.das2_filename, r'^DSAL_2026_732829320_000_\d{14}\.txt$')
        raw = declaration.das2_file.content
        text = raw.decode('ascii')
        self.assertTrue(text.endswith('\n'))
        records = text.split('\n')[:-1]
        self.assertTrue(all(len(record) == 672 for record in records))
        self.assertTrue(all(0x20 <= byte <= 0x7E or byte == 0x0A for byte in raw))
        self.assertEqual([record[21:24] for record in records], ['010', '020', '210', '210', '210', '300', '310'])
        head, establishment, *fees, total, company_total = records
        indicative = '73282932000074' + '01' + '2026' + '1'
        self.assertEqual(head[:24], '732829320' + '0' * 12 + '010')
        self.assertEqual(head[234], 'X')
        self.assertEqual(head[235:249], '73282932000074')
        self.assertEqual(head[47:97].rstrip(), 'ATELIER HELOISE SARL')
        self.assertEqual(head[130:162], '0025B RUE  DES ACACIAS          ')
        self.assertEqual(head[194:226].rstrip(), '75011 PARIS')
        self.assertTrue(all(record[:21] == indicative for record in [establishment, *fees, total]))
        self.assertEqual((establishment[370], establishment[374]), ('N', 'N'))
        self.assertEqual(establishment[277:317].rstrip(), 'CONSEIL EN INFORMATIQUE')
        by_name = {record[38:68].strip() or record[88:138].strip(): record for record in fees}
        lawyer, agency, studio = by_name['DUPONT'], by_name['AGENCE MARTIN'], by_name['STUDIO BERLIN GMBH']
        self.assertEqual(lawyer[68:88].rstrip(), 'JEAN')
        self.assertEqual(lawyer[138:168].rstrip(), 'AVOCAT')
        self.assertEqual(lawyer[297:307], '0000002501', "2,500.50 rounded up")
        self.assertEqual(agency[24:38], '40483304800022')
        self.assertEqual(agency[307:317], '0000002600', "2,600.49 rounded down")
        self.assertEqual(studio[201:233], '0000  KIRCHENSTRASSE 132        ')
        self.assertEqual(studio[265:297].rstrip(), '99999 GERMANY')
        # totals are the sums of the rounded amounts
        self.assertEqual(total[168:180], '%012d' % (2501 + 4001))
        self.assertEqual(total[180:192], '%012d' % 2600)
        self.assertEqual(total[476:526].rstrip(), 'ANNE PETIT')
        self.assertEqual(total[526:536], '0123456789')
        self.assertEqual(total[536:596].rstrip(), 'anne@example.com')
        self.assertEqual(company_total[:24], '732829320' + '9' * 12 + '310')
        self.assertEqual((company_total[24:29], company_total[29:35], company_total[35:41]),
                         ('00001', '000000', '000003'))
        self.assertEqual(company_total[185:197], total[168:180])
        self.assertEqual(company_total[197:209], total[180:192])

    def test_record_layout(self):
        """Every zone at its position of the specification; nothing overlaps; the length is always 672."""
        with self.assertRaises(das2_file.FileError):
            das2_file.record([(1, 3, 'X', 'abc'), (3, 2, 'X', 'de')])
        with self.assertRaises(das2_file.FileError):
            das2_file.record([(1, 2, 'N', 123)])
        self.assertEqual(len(das2_file.record([(670, 3, 'N', 7)])), 672)
        self.assertEqual(das2_file.split_street('25 bis rue des Acacias'), (25, 'B', 'RUE', 'DES ACACIAS'))
        self.assertEqual(das2_file.split_street('5-1 rue Traversière'), (5, '1', 'RUE', 'TRAVERSIERE'))
        self.assertEqual(das2_file.split_street('allée du canal'), (0, ' ', 'ALL', 'DU CANAL'))
        self.assertEqual(das2_file.split_street('route nationale 13'), (0, ' ', 'N', '13'))
        block = das2_file.address_block({'street': 'Rue de Révérend Père Jean-Charles de la Morinerie',
                                         'zip': '14230', 'city': 'Deux-Jumeaux', 'country_code': 'FR'})
        self.assertEqual(len(block), 129)
        self.assertEqual(block[33:64], '0000  RUE  DE LA MORINERIE     ')
        self.assertEqual(block[97:], '14230 DEUX JUMEAUX              ')
        monaco = das2_file.address_block({'street': '2 boulevard Albert', 'zip': '98000', 'city': 'Monaco',
                                          'country_code': 'MC', 'country_name': 'Monaco'})
        self.assertEqual(monaco[65:71] + monaco[97:103], '99138 99138 ')
        self.assertTrue(das2_file.siret_valid('73282932000074'))
        self.assertFalse(das2_file.siret_valid('73282932000075'))
        self.assertEqual((das2_file.euros(2.5), das2_file.euros(2.49)), (3, 2))
        self.assertEqual(das2_file.phone_digits('+33 6 12 34 56 78'), '0612345678')
        self.assertEqual(fields.Date.to_date('2026-12-31'), self.env['om.l10n.fr.das2'].new({'year': 2026}).date_to)

    def test_pdf_summary(self):
        self.pay(self.bill(self.agency, '2026-03-01', [('622600', 3000, False)]), '2026-03-02')
        declaration = self.declaration()
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_fr_das2.action_report_das2', declaration.ids)[0].decode()
        self.assertIn('Agence Martin', html)
        self.assertIn('3 000', html)

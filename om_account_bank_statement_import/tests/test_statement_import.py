from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

QIF_FILE = """!Type:Bank
D01/02/2026
T-100.50
PSupermarket
MGroceries of the week
^
D15/02/2026
T2500.00
PCustomer payment
N0001
^
"""

OFX_FILE = """OFXHEADER:100
DATA:OFXSGML
VERSION:102

<OFX>
<BANKMSGSRSV1><STMTTRNRS><TRNUID>1<STATUS><CODE>0<SEVERITY>INFO</STATUS>
<STMTRS><CURDEF>USD
<BANKACCTFROM><BANKID>123456<ACCTID>987654321<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20260201<DTEND>20260228
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260203<TRNAMT>-45.20<FITID>OFX-1<NAME>Coffee Shop<MEMO>Card payment</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260210<TRNAMT>1200.00<FITID>OFX-2<NAME>Salary</STMTTRN>
</BANKTRANLIST>
<LEDGERBAL><BALAMT>3154.80<DTASOF>20260228</LEDGERBAL>
</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

OFX_FOREIGN_FILE = """OFXHEADER:100
DATA:OFXSGML
VERSION:102

<OFX>
<BANKMSGSRSV1><STMTTRNRS><TRNUID>1<STATUS><CODE>0<SEVERITY>INFO</STATUS>
<STMTRS><CURDEF>USD
<BANKACCTFROM><BANKID>123456<ACCTID>987654321<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20260301<DTEND>20260331
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260302<TRNAMT>545.00<FITID>FX-1<NAME>Euro Customer
<ORIGCURRENCY><CURRATE>1.09<CURSYM>EUR</ORIGCURRENCY></STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260303<TRNAMT>-100.00<FITID>FX-2<NAME>Paris Hotel
<CURRENCY><CURRATE>1.09<CURSYM>EUR</CURRENCY></STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260304<TRNAMT>-20.00<FITID>FX-3<NAME>Local Shop</STMTTRN>
</BANKTRANLIST>
<LEDGERBAL><BALAMT>416.00<DTASOF>20260331</LEDGERBAL>
</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

CSV_FOREIGN_FILE = """Date,Label,Amount,Original Amount,Original Currency
01/02/2026,Transfer from Europe,545.00,500.00,EUR
02/02/2026,Hotel in Paris,-109.00,100.00,eur
03/02/2026,Local shop,-20.00,,
04/02/2026,Same currency,-30.00,-30.00,USD
"""

CAMT_FOREIGN_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">
  <BkToCstmrStmt>
    <GrpHdr><MsgId>FX</MsgId><CreDtTm>2026-04-05T02:00:00</CreDtTm></GrpHdr>
    <Stmt>
      <Id>FX-STMT</Id>
      <Acct><Id><Othr><Id>987654321</Id></Othr></Id><Ccy>USD</Ccy></Acct>
      <Ntry>
        <Amt Ccy="USD">109.00</Amt><CdtDbtInd>DBIT</CdtDbtInd>
        <BookgDt><Dt>2026-04-02</Dt></BookgDt>
        <AcctSvcrRef>CAMT-FX-1</AcctSvcrRef>
        <NtryDtls><TxDtls>
          <AmtDtls><InstdAmt><Amt Ccy="EUR">100.00</Amt></InstdAmt></AmtDtls>
          <RltdPties><Cdtr><Nm>Paris Hotel</Nm></Cdtr></RltdPties>
        </TxDtls></NtryDtls>
      </Ntry>
    </Stmt>
  </BkToCstmrStmt>
</Document>
"""


@tagged('post_install', '-at_install')
class TestStatementImport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data['default_journal_bank']
        cls.journal.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': '987654321',
            'partner_id': cls.env.company.partner_id.id,
        })

    def _import(self, content, filename, **values):
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'raw': content.encode() if isinstance(content, str) else content,
        })
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return wizard.action_import()

    def _statements_of(self, action):
        return self.env['account.bank.statement'].search(action['domain'])

    def test_import_qif(self):
        action = self._import(QIF_FILE, 'statement.qif',
                              journal_id=self.journal.id, date_format='%d/%m/%Y')
        statement = self._statements_of(action)
        self.assertEqual(len(statement), 1)
        self.assertEqual(statement.journal_id, self.journal)
        self.assertEqual(statement.reference, 'statement.qif')
        lines = statement.line_ids.sorted('date')
        self.assertEqual(lines.mapped('amount'), [-100.5, 2500.0])
        self.assertEqual(lines.mapped('payment_ref'), ['Supermarket', 'Customer payment'])
        self.assertEqual(str(lines[0].date), '2026-02-01')
        self.assertEqual(str(lines[1].date), '2026-02-15')
        self.assertTrue(all(lines.mapped('unique_import_id')))
        # the file stays attached to the statement
        self.assertTrue(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'account.bank.statement'), ('res_id', '=', statement.id)]))

    def test_import_in_a_credit_card_journal(self):
        """ A credit card journal takes its statements as a bank journal does, chosen or found by its account. """
        card = self.env['account.journal'].create({
            'name': 'Company Card', 'type': 'credit', 'code': 'CARD',
            'bank_account_id': self.env['res.partner.bank'].create({
                'account_number': '555500001111', 'partner_id': self.env.company.partner_id.id}).id,
        })
        action = self._import(QIF_FILE, 'card.qif', journal_id=card.id, date_format='%d/%m/%Y')
        statement = self._statements_of(action)
        self.assertEqual(statement.journal_id, card)
        self.assertEqual(statement.line_ids.mapped('journal_id'), card)
        self.assertEqual(sorted(statement.line_ids.mapped('amount')), [-100.5, 2500.0])

        # the account number of the file finds the card journal
        action = self._import(OFX_FILE.replace('987654321', '555500001111'), 'card.ofx')
        self.assertEqual(self._statements_of(action).journal_id, card)

    def test_the_same_transactions_are_imported_once(self):
        self._import(QIF_FILE, 'statement.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import(QIF_FILE, 'statement.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')

        # a file with one new transaction only brings that one in
        extended = QIF_FILE + 'D20/02/2026\nT-75.00\nPElectricity\n^\n'
        action = self._import(extended, 'statement2.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        statement = self._statements_of(action)
        self.assertEqual(statement.line_ids.mapped('payment_ref'), ['Electricity'])

    def test_no_transaction_is_imported_twice_nor_lost_across_journals(self):
        """ A transaction is known by its journal: the same file is taken by two journals, each once; two files
        overlapping in one import bring the shared transactions once. """
        other_journal = self.env['account.journal'].create({'name': 'Second Bank', 'type': 'bank', 'code': 'BNK9'})
        Line = self.env['account.bank.statement.line']
        self._import(QIF_FILE, 'statement.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        self._import(QIF_FILE, 'statement.qif', journal_id=other_journal.id, date_format='%d/%m/%Y')
        for journal in (self.journal, other_journal):
            lines = Line.search([('journal_id', '=', journal.id), ('unique_import_id', '!=', False)])
            self.assertEqual(sorted(lines.mapped('amount')), [-100.5, 2500.0], journal.name)
        # again in either journal: refused, nothing doubled
        for journal in (self.journal, other_journal):
            with self.assertRaisesRegex(UserError, 'already imported'):
                self._import(QIF_FILE, 'statement.qif', journal_id=journal.id, date_format='%d/%m/%Y')
        self.assertEqual(Line.search_count([('journal_id', 'in', (self.journal | other_journal).ids),
                                            ('unique_import_id', '!=', False)]), 4)

        # two OFX files of the account in one import, the second one repeating a transaction of the first
        overlapping = OFX_FILE.replace(
            '<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260203<TRNAMT>-45.20<FITID>OFX-1<NAME>Coffee Shop<MEMO>Card payment'
            '</STMTTRN>',
            '<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260215<TRNAMT>-60.00<FITID>OFX-3<NAME>Bookshop</STMTTRN>')
        attachments = self.env['ir.attachment'].create([
            {'name': 'february.ofx', 'raw': OFX_FILE.encode()},
            {'name': 'february-2.ofx', 'raw': overlapping.encode()},
        ])
        self.env['account.statement.import'].create({'attachment_ids': [Command.set(attachments.ids)]}).action_import()
        ofx_lines = Line.search([('journal_id', '=', self.journal.id), ('unique_import_id', 'like', '-OFX-')])
        self.assertEqual(sorted(ofx_lines.mapped('amount')), [-60.0, -45.2, 1200.0])

    def test_an_overlapping_qif_export_brings_only_the_new_transactions(self):
        """ A QIF transaction has no identifier: an export starting earlier than the one imported before brings
        only the transactions the journal does not have yet, told by their date, amount and label. """
        self._import(QIF_FILE, 'statement.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        earlier = '!Type:Bank\nD25/01/2026\nT-12.00\nPBakery\n^\n' + QIF_FILE.split('\n', 1)[1]
        action = self._import(earlier, 'statement2.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        self.assertEqual(self._statements_of(action).line_ids.mapped('payment_ref'), ['Bakery'])

    def test_identical_qif_transactions_of_one_day_are_all_imported_once(self):
        """ Two coffees of the same price on the same day are two transactions: both are imported, an export
        repeating them brings neither again, and one with a third coffee brings that one only. """
        coffee = 'D03/02/2026\nT-3.50\nPCoffee\n^\n'
        Line = self.env['account.bank.statement.line']

        def coffees():
            return Line.search_count([('journal_id', '=', self.journal.id), ('payment_ref', '=', 'Coffee')])

        self._import('!Type:Bank\n' + coffee * 2, 'coffees.qif', journal_id=self.journal.id, date_format='%d/%m/%Y')
        self.assertEqual(coffees(), 2)
        # an export starting a day earlier: the coffees are known, only the stamp is new
        action = self._import('!Type:Bank\nD02/02/2026\nT-1.00\nPStamp\n^\n' + coffee * 2, 'coffees2.qif',
                              journal_id=self.journal.id, date_format='%d/%m/%Y')
        self.assertEqual(self._statements_of(action).line_ids.mapped('payment_ref'), ['Stamp'])
        self.assertEqual(coffees(), 2)
        self._import('!Type:Bank\nD02/02/2026\nT-9.00\nPLunch\n^\n' + coffee * 3, 'coffees3.qif',
                     journal_id=self.journal.id, date_format='%d/%m/%Y')
        self.assertEqual(coffees(), 3)

    def test_import_ofx_finds_the_journal_by_its_account_number(self):
        action = self._import(OFX_FILE, 'statement.ofx')
        statement = self._statements_of(action)
        self.assertEqual(statement.journal_id, self.journal)
        self.assertEqual(statement.balance_end_real, 3154.80)
        lines = statement.line_ids.sorted('date')
        self.assertEqual(lines.mapped('amount'), [-45.2, 1200.0])
        self.assertEqual(lines.mapped('payment_ref'), ['Coffee Shop', 'Salary'])
        self.assertEqual(lines[0].transaction_type, 'debit')
        self.assertEqual(str(lines[1].date), '2026-02-10')

    def test_a_file_of_another_journal_is_refused(self):
        other = self.env['account.journal'].create({
            'name': 'Second Bank', 'type': 'bank', 'code': 'BNK2',
        })
        with self.assertRaisesRegex(UserError, 'not to'):
            self._import(OFX_FILE, 'statement.ofx', journal_id=other.id)

    def test_a_statement_in_another_currency_is_refused(self):
        foreign = self.setup_other_currency('EUR')
        self.journal.currency_id = foreign
        with self.assertRaisesRegex(UserError, 'USD'):
            self._import(OFX_FILE, 'statement.ofx')

    # -------------------------------------------------------------------------
    # Foreign currency of the lines
    # -------------------------------------------------------------------------
    def _foreign_map(self):
        return self.env['account.statement.import.map'].create({
            'name': 'Foreign Map',
            'date_format': '%d/%m/%Y',
            'column_date': 'Date',
            'column_label': 'Label',
            'column_amount': 'Amount',
            'column_amount_currency': 'Original Amount',
            'column_foreign_currency': 'Original Currency',
        })

    def _foreign_values(self, lines):
        return [(line.amount, line.foreign_currency_id.name or False, line.amount_currency)
                for line in lines.sorted('date')]

    def test_import_csv_with_a_foreign_amount(self):
        """ A row in another currency keeps its foreign amount, with the sign of its amount; a row in the
        currency of the journal has none. """
        self.setup_other_currency('EUR')
        action = self._import(CSV_FOREIGN_FILE, 'foreign.csv', journal_id=self.journal.id,
                              map_id=self._foreign_map().id)
        lines = self._statements_of(action).line_ids
        self.assertEqual(self._foreign_values(lines), [
            (545.0, 'EUR', 500.0),
            (-109.0, 'EUR', -100.0),
            (-20.0, False, 0.0),
            (-30.0, False, 0.0),
        ])

    def test_an_unknown_foreign_currency_is_refused(self):
        content = CSV_FOREIGN_FILE.replace(',eur', ',XYZ')
        with self.assertRaisesRegex(UserError, 'XYZ, which is unknown'):
            self._import(content, 'foreign.csv', journal_id=self.journal.id, map_id=self._foreign_map().id)

    def test_an_inactive_foreign_currency_is_refused(self):
        self.env.ref('base.CHF').active = False
        content = CSV_FOREIGN_FILE.replace(',eur', ',CHF').replace(',EUR', ',CHF')
        with self.assertRaisesRegex(UserError, 'Activate'):
            self._import(content, 'foreign.csv', journal_id=self.journal.id, map_id=self._foreign_map().id)

    def test_import_camt_with_an_instructed_amount(self):
        self.setup_other_currency('EUR')
        action = self._import(CAMT_FOREIGN_FILE, 'foreign.xml')
        statement = self._statements_of(action)
        self.assertEqual(statement.journal_id, self.journal)
        self.assertEqual(self._foreign_values(statement.line_ids), [(-109.0, 'EUR', -100.0)])

    def test_import_ofx_with_a_currency(self):
        """ ORIGCURRENCY: the amount was converted, CURRENCY: the amount is the foreign one. """
        self.setup_other_currency('EUR')
        action = self._import(OFX_FOREIGN_FILE, 'foreign.ofx')
        self.assertEqual(self._foreign_values(self._statements_of(action).line_ids), [
            (545.0, 'EUR', 500.0),
            (-109.0, 'EUR', -100.0),
            (-20.0, False, 0.0),
        ])

    def test_a_journal_is_needed(self):
        self.journal.bank_account_id = False
        with self.assertRaisesRegex(UserError, 'No journal'):
            self._import(QIF_FILE, 'statement.qif', date_format='%d/%m/%Y')

    def test_an_unknown_format_is_refused(self):
        with self.assertRaisesRegex(UserError, 'not supported'):
            self._import('nothing a bank would ever send', 'notes.txt', journal_id=self.journal.id)

    def test_a_format_added_by_a_module(self):
        """ A module adds a format and the way the accounts of its files are found; a file of that format that is
        wrong stops the import with its own message, without trying the other formats. """
        Wizard = type(self.env['account.statement.import'])

        def parse(data, filename, options):
            if not data.startswith(b'MYFORMAT'):
                return None
            if b'WRONG' in data:
                raise StatementFileError('line 2 is wrong')
            return [{'account_number': 'acct/7', 'transactions': [
                {'date': date(2026, 3, 1), 'payment_ref': 'My format', 'amount': 12.5}]}]

        def match_journal(wizard, statement):
            if statement['account_number'] == 'acct/7':
                return self.journal
            return self.env['account.journal']

        with patch.object(Wizard, '_get_parsers', lambda wizard: [parse]), \
                patch.object(Wizard, '_match_journal', match_journal):
            statement = self._statements_of(self._import('MYFORMAT\n', 'statement.my'))
            self.assertEqual(statement.journal_id, self.journal)
            self.assertEqual(statement.line_ids.mapped('amount'), [12.5])
            with self.assertRaisesRegex(UserError, 'statement.my cannot be imported: line 2 is wrong'):
                self._import('MYFORMAT\nWRONG\n', 'statement.my')

    def _import_csv_with_partners(self, rows):
        """ Import a CSV file of transactions given as (other party, its bank account, amount) """
        file_map = self.env['account.statement.import.map'].create({
            'name': 'Bank with the other party', 'date_format': '%d/%m/%Y',
            'column_date': 'Date', 'column_label': 'Label', 'column_amount': 'Amount',
            'column_partner': 'Counter Party', 'column_account_number': 'Account',
        })
        content = 'Date,Label,Amount,Counter Party,Account\n' + ''.join(
            f'01/03/2026,Transaction {index},{amount},{name},{account}\n'
            for index, (name, account, amount) in enumerate(rows, start=1))
        action = self._import(content, 'statement.csv', journal_id=self.journal.id, map_id=file_map.id)
        return self._statements_of(action).line_ids.sorted('payment_ref')

    def test_the_partner_is_found_from_the_name_of_the_other_party(self):
        """ Only a company, a contact of its own with a VAT number, is matched by name """
        Partner = self.env['res.partner']
        bluebell = Partner.create({'name': 'Bluebell Telecom Ltd', 'vat': 'GB123456789'})
        harbour = Partner.create({'name': 'Harbour  Print', 'vat': 'GB123456789'})
        Partner.create({'name': 'Harbour Print Services', 'vat': 'GB123456789'})
        acme = Partner.create({'name': 'Acme Corporation', 'vat': 'GB123456789'})
        Partner.create({'name': 'Jane Whitfield', 'parent_id': acme.id})
        Partner.create({'name': 'Northwind Traders', 'vat': 'GB123456789'})
        Partner.create({'name': 'NORTHWIND TRADERS', 'vat': 'GB123456789'})
        Partner.create({'name': 'Ravenmoor Council', 'vat': 'GB123456789'})
        Partner.create({'name': 'Old Supplier Ltd', 'vat': 'GB123456789', 'active': False})
        Partner.create({'name': 'Sister Company Ltd', 'vat': 'GB123456789',
                        'company_id': self.setup_other_company()['company'].id})

        lines = self._import_csv_with_partners([
            ('BLUEBELL TELECOM LTD', '', -10),        # 1. the exact name, whatever the case
            ('harbour print', '', -25),               # 2. and whatever the spaces; not the longer name
            ('BLUEBELL TELECOM', '', -15),            # 3. part of a name only: not certain
            ('Jane Whitfield', '', 120),              # 4. a person is not matched by name
            ('Northwind Traders', '', -80),           # 5. two companies: none rather than the wrong one
            ('Ravenmoor Council Tax', '', -150),      # 6. more than the name: not certain
            ('City Parking Fines', '', -60),          # 7. no such partner
            ('Old Supplier Ltd', '', -50),            # 8. an archived partner is left out
            ('Sister Company Ltd', '', -5),           # 9. a partner of another company is left out
        ])
        self.assertEqual([line.partner_id for line in lines], [bluebell, harbour] + [Partner] * 7)
        # the name written by the bank is kept
        self.assertEqual(lines[2].partner_name, 'BLUEBELL TELECOM')

    def test_the_partner_is_found_from_the_bank_account_of_the_other_party(self):
        Partner = self.env['res.partner']
        supplier = Partner.create({'name': 'Paper Mill Ltd', 'vat': 'GB123456789'})
        PartnerBank = self.env['res.partner.bank']
        PartnerBank.create({'account_number': 'GB29 NWBK 6016 1331 9268 19', 'partner_id': supplier.id})
        Partner.create({'name': 'Paper Mill Trading', 'vat': 'GB123456789'})
        contractor = Partner.create({'name': 'Kestrel Builders', 'vat': 'GB123456789'})
        person = Partner.create({'name': 'Tom Kestrel', 'parent_id': contractor.id})
        PartnerBank.create({'account_number': 'GB94 BARC 1020 1530 0934 59', 'partner_id': person.id})
        for owner in Partner.create([{'name': 'Shared One', 'vat': 'GB123456789'}, {'name': 'Shared Two'}]):
            PartnerBank.create({'account_number': 'DE89 3704 0044 0532 0130 00', 'partner_id': owner.id})

        lines = self._import_csv_with_partners([
            ('PM LTD', 'gb29 nwbk 6016 1331 9268 19', -200),            # 1. the owner of the account
            ('Paper Mill Ltd', 'GB29NWBK60161331926819', -100),         # 2. the account and the name agree
            ('Paper Mill Trading', 'GB29NWBK60161331926819', -300),     # 3. they disagree: none
            ('T KESTREL', 'GB94BARC10201530093459', -400),              # 4. a contact's account: their company
            ('Shared One', 'DE89370400440532013000', -50),              # 5. two owners: none, whatever the name
        ])
        self.assertEqual([line.partner_id for line in lines], [supplier, supplier, Partner, contractor, Partner])

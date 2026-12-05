from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_l10n_ae_bank_statement.parsers import banks, narration, uae_bank
from odoo.addons.om_l10n_ae_bank_statement.parsers.uae_bank import UaeReader

DATA = 'om_l10n_ae_bank_statement/tests/data/'
ENBD_IBAN = 'AE180260001012345678901'
ADCB_IBAN = 'AE600300012345678920001'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = uae_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


class TestUaeBankFiles(TransactionCase):

    def test_enbd(self):
        """ Emirates NBD: the IBAN above the table is the account, the opening balance row and the closing balance
        below are not transactions, two transfers of the same amount on the same day stay two. """
        statement = parse('enbd_statement.xlsx')
        self.assertEqual((statement['om_ae_bank'], statement['account_number'], statement['currency_code']),
                         ('enbd', ENBD_IBAN, 'AED'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (250000.0, 214619.5))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 52500.0), (date(2026, 11, 3), -4200.0), (date(2026, 11, 3), -18375.5),
            (date(2026, 11, 3), -4200.0), (date(2026, 11, 28), -61000.0), (date(2026, 11, 30), -105.0),
        ])
        fts, ipi, cheque = statement['transactions'][:3]
        self.assertEqual((fts['partner_name'], fts['ref'], fts['transaction_type']),
                         ('GULF STAR TRADING LLC', 'FT2631012345', 'UAEFTS'))
        self.assertEqual((ipi['partner_name'], ipi['transaction_type']), ('AHMED ALI HASSAN', 'Instant payment'))
        self.assertEqual(cheque['ref'], '000123')
        self.assertIn('Value date: 2026-11-04', cheque['narration'])
        self.assertEqual(len({line['unique_import_id'] for line in statement['transactions']}), 6)
        self.assertFalse(statement['match_by_content'])

    def test_adcb(self):
        """ ADCB: a CSV with the account number only, dates written 04-Nov-2026, a summary of titles above
        amounts below the table. """
        statement = parse('adcb_statement.csv')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('adcb', '12345678920001'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 4), -823.4), (date(2026, 11, 9), 12600.0), (date(2026, 11, 15), 3500.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (18400.0, 33676.6))
        card, cheque, aani = statement['transactions']
        self.assertEqual((card['transaction_type'], card['partner_name']), ('Card', None))
        self.assertEqual(cheque['ref'], '000456')
        self.assertEqual(aani['partner_name'], 'FATIMA OMAR')

    def test_fab(self):
        """ FAB: an old Excel file, recognised by its SWIFT code and its IBAN, columns named with (AED). """
        statement = parse('fab_statement.xls')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('fab', 'AE310350003001234567890'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [-36720.0, 15000.0, -2310.25])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (97250.75, 73220.5))
        self.assertEqual([line['partner_name'] for line in statement['transactions']],
                         ['SHENZHEN PARTS CO LTD', 'NILE FOODS SAE', None])

    def test_mashreq(self):
        """ Mashreq: newest first, the amount with Dr/Cr, a masked account. """
        statement = parse('mashreq_statement.csv')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('mashreq', 'XXXXXXXX4321'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), -1200.0), (date(2026, 11, 8), 10000.0), (date(2026, 11, 15), -500.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (5000.0, 13300.0))
        self.assertTrue(statement['transactions'][0]['unique_import_id'].endswith(':3800.00'))
        self.assertEqual(statement['transactions'][1]['partner_name'], 'DESERT ROSE GENERAL TRADING LLC')

    def test_dib(self):
        """ DIB: Excel dates, the transaction id of the bank, the opening balance written above the table. """
        statement = parse('dib_statement.xlsx')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('dib', '001520012345'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (30500.0, 273700.0))
        self.assertIn('DIB2611020001', statement['transactions'][0]['unique_import_id'])
        self.assertEqual(statement['transactions'][2]['ref'], '000789')

    def test_rakbank_and_another_bank(self):
        """ RAKBANK: an HTML table named .xls, dates with dots, a balance followed by Cr, a narration on two rows
        and a total below; a bank we do not know, by its IBAN and the names of its columns. """
        statement = parse('rakbank_statement.xls')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('rakbank', '0332012345601'))
        self.assertEqual(lines(statement), [(date(2026, 11, 4), 1500.0), (date(2026, 11, 9), -3200.0)])
        self.assertEqual(statement['transactions'][0]['payment_ref'], 'CASH DEPOSIT AL NAKHEEL BRANCH CDM')
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (12000.0, 10300.0))
        statement = parse('other_bank_statement.csv')
        self.assertEqual((statement['om_ae_bank'], statement['account_number']), ('other', 'AE590460000007700112233'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [750.0, -52.5])
        # the bank from the code in its IBAN, its SWIFT code, or its name
        self.assertEqual(banks.detect_bank('statement.csv', ENBD_IBAN), ('enbd', 'iban'))
        self.assertEqual(banks.detect_bank('statement.csv', 'AE590460000007700112233'), (None, None))
        self.assertEqual(banks.detect_bank('SWIFT: DUIBAEADXXX'), ('dib', 'swift'))
        self.assertEqual(banks.detect_bank('rakbank_statement.xls'), ('rakbank', 'name'))

    def test_wrong_files(self):
        """ A file whose balances do not follow, or whose written balances differ, is refused with the reason. """
        content = read('adcb_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'balance of row 9'):
            parse('adcb_statement.csv', content.replace('"12,600.00"', '"12,700.00"').encode())
        with self.assertRaisesRegex(StatementFileError, 'closing balance 33000.00'):
            parse('adcb_statement.csv', content.replace('"16,100.00","33,676.60"', '"16,100.00","33,000.00"').encode())
        with self.assertRaisesRegex(StatementFileError, "Row 10 .* date '31-Abc-2026' cannot be read"):
            parse('adcb_statement.csv', content.replace('15-Nov-2026', '31-Abc-2026', 1).encode())

    def test_other_formats(self):
        """ The files of the other formats, and a table without balance of a bank we do not know, are left to the
        other parsers; ours are not taken by theirs. """
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'<?xml version="1.0"?><Document/>',
                     b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', b':20:STARTUMS\n:25:AE070331234567890123456\n',
                     b'Date,Description,Debit,Credit\n2026-10-01,Coffee,2.50,\n', b'', b'%PDF-1.4'):
            self.assertIsNone(uae_bank.parse(data, 'file.csv', {}), data)
        # the statement of a bank of another country is left to the other readers; in dirhams, it is read
        table = b'Date,Description,Debit,Credit,Balance\n01/11/2026,Transfer,100.00,,900.00\n'
        self.assertIsNone(uae_bank.parse(b'Account Number,31234567890\nIFSC,SBIN0070123\n' + table, 'file.csv', {}))
        statement = parse('file.csv', b'Account Number,31234567890\nCurrency,AED\n' + table)
        self.assertEqual((statement['om_ae_bank'], statement['balance_start']), ('other', 1000.0))
        for name in ('adcb_statement.csv', 'mashreq_statement.csv', 'rakbank_statement.xls'):
            for parser in (camt, ofx, mt940, qif):
                self.assertIsNone(parser.parse(read(name), name, {}), (name, parser.__name__))

    def test_narrations(self):
        cases = [
            ('IPI TRANSFER FROM AHMED ALI HASSAN REF IPI26110512345', ('Instant payment', 'AHMED ALI HASSAN',
                                                                        'IPI26110512345', None)),
            ('UAEFTS INWARD REMITTANCE FROM GULF TRADERS LLC REF FT2631012345', ('UAEFTS', 'GULF TRADERS LLC',
                                                                                'FT2631012345', None)),
            ('OUTWARD TT TO SHENZHEN PARTS CO LTD / AE070331234567890123456', ('Remittance', 'SHENZHEN PARTS CO LTD',
                                                                                None, None)),
            ('CLEARING CHEQUE NO 000456', ('Cheque', None, None, '000456')),
            # never a name of one word, nor one made of the words of the bank
            ('IPI TRANSFER TO NOON REF IPI26110512346', ('Instant payment', None, 'IPI26110512346', None)),
            ('TRANSFER TO OWN ACCOUNT 1234', ('Transfer', None, None, None)),
            # a card payment has no other party
            ('POS PURCHASE CARD 4XXXXXXXXXXX1234 FROM DUBAI MALL', ('Card', None, None, None)),
        ]
        for text, (channel, partner, ref, cheque) in cases:
            values = narration.parse(text)
            self.assertEqual((values['channel'], values['partner_name'], values['ref'], values['cheque']),
                             (channel, partner, ref, cheque), text)
        self.assertEqual(narration.parse('OUTWARD TT TO SHENZHEN PARTS CO LTD / AE070331234567890123456')['iban'],
                         'AE070331234567890123456')
        self.assertEqual(narration.parse('PROFIT CREDITED'), {})


@tagged('post_install', '-at_install')
class TestUaeBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ae')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.enbd = cls.company_data['default_journal_bank']
        cls.enbd.bank_account_id = Bank.create({'account_number': ENBD_IBAN, 'partner_id': partner.id})
        # the IBAN on the journal, the account number in the file
        cls.adcb = cls.env['account.journal'].create({
            'name': 'ADCB', 'type': 'bank', 'code': 'ADCB',
            'bank_account_id': Bank.create({'account_number': ADCB_IBAN, 'partner_id': partner.id}).id,
        })
        cls.mashreq = cls.env['account.journal'].create({
            'name': 'Mashreq', 'type': 'bank', 'code': 'MSHQ',
            'bank_account_id': Bank.create({'account_number': '019100054321', 'partner_id': partner.id}).id,
        })
        # a company: a partner with its own TRN
        cls.gulf_star = cls.env['res.partner'].create({'name': 'Gulf Star Trading LLC', 'vat': '100123456700003'})

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the UAE files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_ae_bank_statement')])
        self.assertTrue(module.auto_install)
        self.assertEqual(set(module.dependencies_id.filtered('auto_install_required').mapped('name')),
                         {'om_account_bank_statement_import', 'l10n_ae'})
        self.assertIn(UaeReader, [type(reader) for reader in Wizard._om_bank_table_readers()])

    def test_import_enbd(self):
        """ The IBAN finds its journal; balances, lines and partner are set; a second import brings nothing. """
        statement = self._import('enbd_statement.xlsx')
        self.assertEqual(statement.journal_id, self.enbd)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (250000.0, 214619.5))
        self.assertTrue(statement.is_complete)
        self.assertEqual(len(statement.line_ids), 6)
        fts = statement.line_ids.filtered(lambda line: line.amount == 52500.0)
        self.assertEqual((fts.partner_name, fts.partner_id), ('GULF STAR TRADING LLC', self.gulf_star))
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('enbd_statement.xlsx')

    def test_import_account_number_of_an_iban(self):
        """ The account number of the file is the account part of the IBAN of the journal; it is refused in the
        journal of another account. """
        statement = self._import('adcb_statement.csv')
        self.assertEqual(statement.journal_id, self.adcb)
        self.assertEqual(len(statement.line_ids), 3)
        with self.assertRaisesRegex(UserError, 'belongs to the journal'):
            self._import('enbd_statement.xlsx', journal_id=self.adcb.id)

    def test_match_journal(self):
        Wizard = self.env['account.statement.import']
        # an IBAN of the file, the account number on the journal
        self.assertEqual(Wizard._match_journal({'account_number': 'AE490330000019100054321', 'om_ae_bank': 'x'}),
                         self.mashreq)
        # a masked account: the only journal ending with its digits
        masked = {'account_number': 'XXXXXXXX4321', 'om_ae_bank': 'mashreq'}
        self.assertEqual(Wizard._match_journal(masked), self.mashreq)
        self.assertFalse(Wizard._match_journal(dict(masked, account_number='XXXXXXXXX321')))
        self.assertFalse(Wizard._match_journal(dict(masked, om_ae_bank=None)))
        # another IBAN with the same account part, at another bank, is another account
        self.assertFalse(Wizard._match_journal({'account_number': 'AE710240001012345678901', 'om_ae_bank': 'dib'}))
        self.adcb.bank_account_id = self.env['res.partner.bank'].create({
            'account_number': '9900004321', 'partner_id': self.env.company.partner_id.id})
        self.assertFalse(Wizard._match_journal(masked))
        with self.assertRaisesRegex(UserError, 'No journal was found for the account XXXXXXXX4321'):
            self._import('mashreq_statement.csv')
        statement = self._import('mashreq_statement.csv', journal_id=self.mashreq.id)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (5000.0, 13300.0))

    def test_a_wrong_file_stops_the_import(self):
        content = read('adcb_statement.csv').replace(b'"12,600.00"', b'"12,700.00"')
        with self.assertRaisesRegex(UserError, 'adcb_statement.csv cannot be imported: The balance of row 9'):
            self._import('adcb_statement.csv', content, journal_id=self.adcb.id)

    def test_a_file_map_still_reads_the_file(self):
        """ With a file map, the file is read by the map as before. """
        file_map = self.env['account.statement.import.map'].create({
            'name': 'Other bank', 'date_format': '%d/%m/%Y', 'column_date': 'Date', 'column_label': 'Description',
            'column_amount': 'Amount (AED)', 'delimiter': ';', 'skip_rows': 3,
        })
        statement = self._import('other_bank_statement.csv', journal_id=self.enbd.id, map_id=file_map.id)
        self.assertEqual(len(statement.line_ids), 2)
        self.assertFalse(any('AE:2026' in (line.unique_import_id or '') for line in statement.line_ids))

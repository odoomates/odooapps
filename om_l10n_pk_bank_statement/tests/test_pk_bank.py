from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_l10n_pk_bank_statement.parsers import banks, narration, pakistan_bank

DATA = 'om_l10n_pk_bank_statement/tests/data/'
HBL_IBAN = 'PK16HABB0001237900123403'
MCB_IBAN = 'PK91MUCB0000003456789012'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = pakistan_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


@tagged('post_install', '-at_install')
class TestPakistanBankFiles(TransactionCase):

    def test_hbl(self):
        """ HBL: the IBAN above the table, the opening and closing rows are not transactions, two transfers of the
        same amount on one day stay two, the other party and the reference read from the narration. """
        statement = parse('hbl_statement.xlsx')
        self.assertEqual((statement['om_pk_bank'], statement['account_number'], statement['currency_code']),
                         ('hbl', HBL_IBAN, 'PKR'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (2500000.0, 2147144.5))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 525000.0), (date(2026, 11, 3), -42000.0), (date(2026, 11, 3), -183750.5),
            (date(2026, 11, 3), -42000.0), (date(2026, 11, 28), -610000.0), (date(2026, 11, 30), -105.0)])
        ibft, raast, cheque = statement['transactions'][:3]
        self.assertEqual((ibft['partner_name'], ibft['ref'], ibft['transaction_type']),
                         ('KARACHI COTTON TRADERS', '630512345678', 'IBFT'))
        self.assertEqual((raast['partner_name'], raast['transaction_type']), ('AHMED ALI KHAN', 'Raast'))
        self.assertEqual(cheque['ref'], '00012345')
        self.assertEqual(len({line['unique_import_id'] for line in statement['transactions']}), 6)

    def test_ubl_meezan_mcb(self):
        """ UBL: a CSV with dates written 04-Nov-2026 and a summary below the table; Meezan: newest first, the
        amount with Dr/Cr, a masked account; MCB: an old Excel file with RTGS and home remittances. """
        statement = parse('ubl_statement.csv')
        self.assertEqual((statement['om_pk_bank'], statement['balance_start'], statement['balance_end_real']),
                         ('ubl', 184000.0, 336766.0))
        self.assertEqual([line['amount'] for line in statement['transactions']], [-8234.0, 126000.0, 35000.0])
        statement = parse('meezan_statement.csv')
        self.assertEqual((statement['om_pk_bank'], statement['account_number']), ('meezan', 'XXXXXXXX4321'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), -12000.0), (date(2026, 11, 8), 100000.0), (date(2026, 11, 15), -5000.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (50000.0, 133000.0))
        statement = parse('mcb_statement.xls')
        self.assertEqual((statement['om_pk_bank'], statement['account_number']), ('mcb', MCB_IBAN))
        self.assertEqual([line['partner_name'] for line in statement['transactions']],
                         ['SIALKOT SURGICAL CO', 'RASHID MEHMOOD', None])

    def test_abl_alfalah_and_another_bank(self):
        statement = parse('abl_statement.xlsx')
        self.assertEqual((statement['om_pk_bank'], statement['balance_start'], statement['balance_end_real']),
                         ('abl', 305000.0, 2737000.0))
        statement = parse('alfalah_statement.xls')
        self.assertEqual((statement['om_pk_bank'], statement['balance_start'], statement['balance_end_real']),
                         ('alfalah', 120000.0, 103000.0))
        # a bank we do not know, by its PK IBAN and the names of its columns
        statement = parse('other_bank_statement.csv')
        self.assertEqual((statement['om_pk_bank'], statement['account_number']), ('other', 'PK80BAHL0001050009876543'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [7500.0, -525.0])
        # the bank from the code in its IBAN, its SWIFT code, or its name
        self.assertEqual(banks.detect_bank('statement.csv', HBL_IBAN), ('hbl', 'iban'))
        self.assertEqual(banks.detect_bank('statement.csv', 'PK80BAHL0001050009876543'), (None, None))
        self.assertEqual(banks.detect_bank('SWIFT: MEZNPKKA'), ('meezan', 'swift'))
        self.assertEqual(banks.detect_bank('Allied Bank Limited - Statement'), ('abl', 'name'))

    def test_wrong_files(self):
        """ A file whose balances do not follow is refused with the reason. """
        content = read('ubl_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'balance'):
            parse('ubl_statement.csv', content.replace('"126,000.00"', '"127,000.00"').encode())

    def test_other_formats(self):
        """ The files of the other formats, and a table of another country, are left to the other parsers; ours
        are not taken by theirs. """
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'<?xml version="1.0"?><Document/>',
                     b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', b'', b'%PDF-1.4',
                     b'Date,Description,Debit,Credit\n2026-10-01,Tea,2.50,\n'):
            self.assertIsNone(pakistan_bank.parse(data, 'file.csv', {}), data)
        table = b'Date,Description,Debit,Credit,Balance\n01/11/2026,Transfer,100.00,,900.00\n'
        self.assertIsNone(pakistan_bank.parse(b'Account Number,31234567890\nCurrency,AED\n' + table, 'file.csv', {}))
        statement = parse('file.csv', b'Account Number,31234567890\nCurrency,PKR\n' + table)
        self.assertEqual((statement['om_pk_bank'], statement['balance_start']), ('other', 1000.0))
        for name in ('ubl_statement.csv', 'meezan_statement.csv', 'hbl_statement.xlsx'):
            for parser in (camt, ofx, mt940, qif):
                self.assertIsNone(parser.parse(read(name), name, {}), (name, parser.__name__))

    def test_narrations(self):
        cases = [
            ('IBFT FROM AHMED ALI KHAN REF 123456789012', ('IBFT', 'AHMED ALI KHAN', '123456789012', None)),
            ('RAAST P2P TRANSFER TO BILAL TEXTILE MILLS REF RAAST2611051234',
             ('Raast', 'BILAL TEXTILE MILLS', 'RAAST2611051234', None)),
            ('RTGS INWARD FROM KARACHI COTTON TRADERS REF RTGS26110500012',
             ('RTGS', 'KARACHI COTTON TRADERS', 'RTGS26110500012', None)),
            ('CHQ DEP 00012345', ('Cheque', None, None, '00012345')),
            # never a name of one word, nor one made of the words of the bank
            ('IBFT TO DARAZ REF 123456789013', ('IBFT', None, '123456789013', None)),
            ('FUNDS TRANSFER TO OWN ACCOUNT 1234', ('Transfer', None, None, None)),
            ('POS PURCHASE CARD 4XXXXXXXXXXX1234 FROM IMTIAZ LAHORE', ('Card', None, None, None)),
        ]
        for text, (channel, partner, ref, cheque) in cases:
            values = narration.parse(text)
            self.assertEqual((values['channel'], values['partner_name'], values['ref'], values['cheque']),
                             (channel, partner, ref, cheque), text)
        self.assertEqual(narration.parse('FUNDS TRANSFER TO SIALKOT SURGICAL CO / PK36SCBL0000001123456702')['iban'],
                         'PK36SCBL0000001123456702')
        self.assertEqual(narration.parse('PROFIT CREDITED'), {})


@tagged('post_install', '-at_install')
class TestPakistanBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.hbl = cls.company_data['default_journal_bank']
        cls.hbl.bank_account_id = Bank.create({'account_number': HBL_IBAN, 'partner_id': partner.id})
        cls.meezan = cls.env['account.journal'].create({
            'name': 'Meezan', 'type': 'bank', 'code': 'MEZN',
            'bank_account_id': Bank.create({'account_number': '0101234567894321', 'partner_id': partner.id}).id,
        })
        cls.cotton = cls.env['res.partner'].create({'name': 'Karachi Cotton Traders'})

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Pakistani files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        self.assertTrue(any(isinstance(reader, pakistan_bank.PakistanReader)
                            for reader in Wizard._om_bank_table_readers()))
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_pk_bank_statement')])
        self.assertTrue(module.auto_install)

    def test_import_hbl(self):
        """ The IBAN finds its journal; balances, lines and partner are set; a second import brings nothing. """
        statement = self._import('hbl_statement.xlsx')
        self.assertEqual(statement.journal_id, self.hbl)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (2500000.0, 2147144.5))
        self.assertTrue(statement.is_complete)
        self.assertEqual(len(statement.line_ids), 6)
        ibft = statement.line_ids.filtered(lambda line: line.amount == 525000.0)
        self.assertEqual(ibft.partner_name, 'KARACHI COTTON TRADERS')
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('hbl_statement.xlsx')

    def test_import_masked_account(self):
        """ A masked account goes to the only journal ending with its digits. """
        statement = self._import('meezan_statement.csv')
        self.assertEqual(statement.journal_id, self.meezan)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (50000.0, 133000.0))

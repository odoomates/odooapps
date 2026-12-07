from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_l10n_id_bank_statement.parsers import banks, indonesian_bank, narration

DATA = 'om_l10n_id_bank_statement/tests/data/'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = indonesian_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


@tagged('post_install', '-at_install')
class TestIndonesianBankFiles(TransactionCase):

    def test_bca(self):
        """ BCA: dates without the year take the year of the period, the side in the column after the amount, the
        pending row is left for the next statement, the summary below the table gives the balances. """
        statement = parse('bca_statement.csv')
        self.assertEqual((statement['om_id_bank'], statement['account_number'], statement['currency_code']),
                         ('bca', '1234567890', 'IDR'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (15000000.0, 18163000.0))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), 1500000.0), (date(2026, 11, 3), -72000.0), (date(2026, 11, 3), 2250000.0),
            (date(2026, 11, 15), -500000.0), (date(2026, 11, 30), -15000.0)])
        received, sent, skn = statement['transactions'][:3]
        self.assertEqual((received['partner_name'], received['transaction_type']), ('PT MAJU JAYA ABADI', 'Transfer'))
        self.assertEqual(sent['partner_name'], 'CV SUMBER REJEKI')
        self.assertEqual(skn['transaction_type'], 'SKN')
        self.assertEqual(len({line['unique_import_id'] for line in statement['transactions']}), 5)

    def test_bca_period_over_the_new_year(self):
        """ A day and a month without the year in a period from December to January. """
        content = read('bca_statement.csv').decode().replace('01/11/2026 - 30/11/2026', '15/12/2026 - 14/01/2027')
        content = content.replace("'01/11,", "'20/12,").replace("'03/11,", "'28/12,").replace(
            "'15/11,", "'05/01,").replace("'30/11,", "'14/01,")
        statement = parse('bca_statement.csv', content.encode())
        self.assertEqual([line['date'] for line in statement['transactions']], [
            date(2026, 12, 20), date(2026, 12, 28), date(2026, 12, 28), date(2027, 1, 5), date(2027, 1, 14)])

    def test_mandiri_bri_bni(self):
        """ Mandiri: amounts written 3.500.000,00 and the description in two columns; BRI: an old Excel file with
        the opening balance below the table; BNI: separated by semicolons, the amounts written 1,250,000.00 with
        D / K, the newest first and a masked account. """
        statement = parse('mandiri_statement.xlsx')
        self.assertEqual((statement['om_id_bank'], statement['account_number']), ('mandiri', '1230009876543'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (48250000.5, 46900000.5))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 3500000.0), (date(2026, 11, 5), -12650000.0), (date(2026, 11, 20), 7800000.0)])
        bifast, transfer, cheque = statement['transactions']
        self.assertEqual((bifast['partner_name'], bifast['transaction_type']), ('BUDI SANTOSO', 'BI-FAST'))
        self.assertIn('DARI BUDI SANTOSO', bifast['payment_ref'])
        self.assertEqual(transfer['partner_name'], 'PT ANGIN SEGAR')
        self.assertEqual(cheque['transaction_type'], 'Cheque / giro')
        statement = parse('bri_statement.xls')
        self.assertEqual((statement['om_id_bank'], statement['account_number']), ('bri', '034101000123456'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (7350000.0, 32263750.0))
        self.assertEqual([line['partner_name'] for line in statement['transactions']],
                         ['PT NUSANTARA RAYA', None, None])
        statement = parse('bni_statement.csv')
        self.assertEqual((statement['om_id_bank'], statement['account_number']), ('bni', 'XXXXXX7788'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), 1250000.0), (date(2026, 11, 8), -10000.0), (date(2026, 11, 12), -650000.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (2000000.0, 2590000.0))

    def test_another_bank(self):
        """ A bank we do not know, by the rupiah in the names of its columns. """
        statement = parse('other_bank_statement.csv')
        self.assertEqual((statement['om_id_bank'], statement['account_number']), ('other', '0099887766'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [300000.0, -125000.0])
        self.assertEqual(banks.detect_bank('SWIFT: CENAIDJA'), ('bca', 'swift'))
        self.assertEqual(banks.detect_bank('PT Bank Mandiri (Persero) Tbk'), ('mandiri', 'name'))
        self.assertEqual(banks.detect_bank('statement.csv'), (None, None))

    def test_amounts(self):
        """ Both ways of writing amounts, with or without decimals. """
        cases = {'1.500.000,00': 1500000.0, '1,500,000.00': 1500000.0, '1.500.000': 1500000.0,
                 '1,500,000': 1500000.0, '250,5': 250.5, '72000.00': 72000.0, '12.650.000,50': 12650000.5}
        for text, amount in cases.items():
            self.assertEqual(indonesian_bank.number(text), amount, text)
        reader = indonesian_bank.IndonesianReader()
        self.assertEqual(reader._money('Rp 1.250.000,00 DB', 1), (1250000.0, 'dr'))
        self.assertEqual(reader._money('650,000.00 K', 1), (650000.0, 'cr'))
        self.assertEqual(reader._date('05 Agustus 2026'), date(2026, 8, 5))
        self.assertEqual(reader._date('31-Des-26'), date(2026, 12, 31))

    def test_wrong_files(self):
        """ A file whose balances do not follow is refused with the reason. """
        content = read('bni_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'balance'):
            parse('bni_statement.csv', content.replace('10,000.00', '11,000.00').encode())

    def test_other_formats(self):
        """ The files of the other formats, and a table of another country, are left to the other parsers; ours
        are not taken by theirs. The MT940 files of BCA and Mandiri are read by the MT940 format. """
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'<?xml version="1.0"?><Document/>',
                     b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', b'', b'%PDF-1.4',
                     b'Date,Description,Debit,Credit\n2026-10-01,Tea,2.50,\n'):
            self.assertIsNone(indonesian_bank.parse(data, 'file.csv', {}), data)
        table = b'Date,Description,Debit,Credit,Balance\n01/11/2026,Transfer,100.00,,900.00\n'
        self.assertIsNone(indonesian_bank.parse(b'Account Number,31234567890\nCurrency,PKR\n' + table, 'f.csv', {}))
        statement = parse('file.csv', b'Account Number,31234567890\nCurrency,IDR\n' + table)
        self.assertEqual((statement['om_id_bank'], statement['balance_start']), ('other', 1000.0))
        for name in ('bca_statement.csv', 'bni_statement.csv', 'mandiri_statement.xlsx'):
            for parser in (camt, ofx, mt940, qif):
                self.assertIsNone(parser.parse(read(name), name, {}), (name, parser.__name__))
        for name, account, closing in (('bca_mt940.txt', '1234567890', 16428000.0),
                                       ('mandiri_mt940.txt', '1230009876543', 39100000.5)):
            self.assertIsNone(indonesian_bank.parse(read(name), name, {}))
            statement = mt940.parse(read(name), name, {})[0]
            self.assertEqual((statement['account_number'], statement['balance_end_real']), (account, closing))

    def test_narrations(self):
        cases = [
            ('TRSF E-BANKING CR 0111/FTSCY/WS95051 1500000.00 PT MAJU JAYA ABADI',
             ('Transfer', 'PT MAJU JAYA ABADI', None, None)),
            ('BI-FAST CR DARI BUDI SANTOSO REF 20261105BCA0001234',
             ('BI-FAST', 'BUDI SANTOSO', '20261105BCA0001234', None)),
            ('RTGS DARI PT NUSANTARA RAYA', ('RTGS', 'PT NUSANTARA RAYA', None, None)),
            ('SETORAN KLIRING CEK NO CA123456', ('Cheque / giro', None, None, 'CA123456')),
            # never a name of one word, nor one made of the words of the bank
            ('TRANSFER KE TOKOPEDIA', ('Transfer', None, None, None)),
            ('TRANSFER KE REKENING SENDIRI', ('Transfer', None, None, None)),
            ('QRIS 9360001430012345 WARUNG KOPI', ('QRIS', None, None, None)),
        ]
        for text, (channel, partner, ref, cheque) in cases:
            values = narration.parse(text)
            self.assertEqual((values['channel'], values['partner_name'], values['ref'], values['cheque']),
                             (channel, partner, ref, cheque), text)
        self.assertEqual(narration.parse('BUNGA'), {})


@tagged('post_install', '-at_install')
class TestIndonesianBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('id')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.bca = cls.company_data['default_journal_bank']
        cls.bca.bank_account_id = Bank.create({'account_number': '1234567890', 'partner_id': partner.id})
        cls.bni = cls.env['account.journal'].create({
            'name': 'BNI', 'type': 'bank', 'code': 'BNI',
            'bank_account_id': Bank.create({'account_number': '0001122337788', 'partner_id': partner.id}).id,
        })

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Indonesian files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        self.assertTrue(any(isinstance(reader, indonesian_bank.IndonesianReader)
                            for reader in Wizard._om_bank_table_readers()))
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_id_bank_statement')])
        self.assertTrue(module.auto_install)

    def test_import_bca(self):
        """ The account number finds its journal; balances, lines and partner are set; a second import brings
        nothing. """
        statement = self._import('bca_statement.csv')
        self.assertEqual(statement.journal_id, self.bca)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (15000000.0, 18163000.0))
        self.assertTrue(statement.is_complete)
        self.assertEqual(len(statement.line_ids), 5)
        received = statement.line_ids.filtered(lambda line: line.amount == 1500000.0)
        self.assertEqual(received.partner_name, 'PT MAJU JAYA ABADI')
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('bca_statement.csv')

    def test_import_masked_account(self):
        """ A masked account goes to the only journal ending with its digits. """
        statement = self._import('bni_statement.csv')
        self.assertEqual(statement.journal_id, self.bni)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (2000000.0, 2590000.0))

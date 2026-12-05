from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_l10n_in_bank_statement.parsers import indian_bank, narration

DATA = 'om_l10n_in_bank_statement/tests/data/'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = indian_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


class TestIndianBankFiles(TransactionCase):

    def test_sbi(self):
        """ The text file with tabs of SBI named .xls: the rows about the account and the note below are left
        out, the opening balance is the one written above the table. """
        statement = parse('sbi_statement.xls')
        self.assertEqual(statement['om_in_bank'], 'sbi')
        self.assertEqual(statement['account_number'], '00000031234567890')
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (125000.0, 153013.5))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), -15000.0), (date(2026, 11, 3), 48500.0), (date(2026, 11, 3), -7250.5),
            (date(2026, 11, 10), 2000.0), (date(2026, 11, 30), -236.0),
        ])
        upi, neft, cheque = statement['transactions'][:3]
        self.assertEqual((upi['partner_name'], upi['transaction_type']), ('RAVI KUMAR', 'UPI'))
        self.assertIn('UPI reference: 631234567890', upi['narration'])
        self.assertIn('UPI ID: ravi.kumar@oksbi', upi['narration'])
        self.assertEqual(neft['partner_name'], 'KOCHI TRADERS')
        self.assertEqual(cheque['ref'], '000123')

    def test_hdfc_excel_and_text(self):
        """ The old Excel file of HDFC Bank and its delimited text of the same period give the same transactions
        and the same identifiers; the summary below the table is not a transaction. """
        excel, text = parse('hdfc_statement.xls'), parse('hdfc_statement.txt')
        self.assertEqual(excel['om_in_bank'], 'hdfc')
        self.assertEqual(text['om_in_bank'], 'hdfc')  # from the name of the file
        self.assertEqual((excel['account_number'], excel['currency_code']), ('50200012345678', 'INR'))
        self.assertEqual(len(excel['transactions']), 6)
        self.assertEqual(lines(excel), lines(text))
        self.assertEqual([line['unique_import_id'] for line in excel['transactions']],
                         [line['unique_import_id'] for line in text['transactions']])
        self.assertEqual((excel['balance_start'], excel['balance_end_real']), (84210.75, 99872.9))
        upi, neft, imps = excel['transactions'][:3]
        self.assertEqual((upi['partner_name'], neft['partner_name'], imps['partner_name']),
                         ('RAVI KUMAR', 'KOCHI TRADERS', 'ANITHA S'))
        self.assertEqual(neft['ref'], 'SBINN52026110212345')
        # two transfers of the same amount on the same day stay two transactions
        self.assertEqual(len({line['unique_import_id'] for line in excel['transactions']}), 6)
        # a reference made of zeros is no reference
        self.assertFalse(excel['transactions'][5]['ref'])

    def test_icici(self):
        """ The detailed statement of ICICI Bank, and its CSV with an amount and Cr/Dr, newest first. """
        statement = parse('icici_statement.xlsx')
        self.assertEqual((statement['om_in_bank'], statement['account_number']), ('icici', '001205012345'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [9800.0, -3500.0, 21000.0, -4410.0])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (40000.0, 62890.0))
        # the remark of an ICICI UPI narration is not taken for the other party
        self.assertFalse(statement['transactions'][0]['partner_name'])
        self.assertEqual(statement['transactions'][0]['ref'], '631234567891')

        statement = parse('icici_statement.csv')
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 750.0), (date(2026, 11, 2), -1830.0), (date(2026, 11, 7), -5000.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (12500.0, 6420.0))
        self.assertIn('S00004001', statement['transactions'][0]['unique_import_id'])

    def test_axis(self):
        """ The opening balance row of Axis Bank, the totals and the closing balance below the table. """
        statement = parse('axis_statement.csv')
        self.assertEqual((statement['om_in_bank'], statement['account_number']), ('axis', '920020012345678'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [-2500.0, 6400.0, -9100.0, 3250.75])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (15000.0, 13050.75))
        self.assertEqual([line['partner_name'] for line in statement['transactions']],
                         ['RAVI KUMAR', 'KOCHI TRADERS', 'PERIYAR AGENCIES', None])

    def test_kotak(self):
        """ Kotak: newest first, Dr/Cr after the amount and after the balance, an overdraft, a masked account. """
        statement = parse('kotak_statement.csv')
        self.assertEqual((statement['om_in_bank'], statement['account_number']), ('kotak', 'XXXXXXXX4321'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), -6200.0), (date(2026, 11, 8), 10000.0), (date(2026, 11, 15), -17.7)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (5000.0, 8782.3))
        self.assertTrue(statement['transactions'][0]['unique_import_id'].endswith(':-1200.00'))
        self.assertEqual(statement['transactions'][0]['partner_name'], 'RAVI KUMAR')

    def test_federal(self):
        """ Federal Bank: dates as Excel dates, the transaction id of the bank, the balance with DR/CR. """
        statement = parse('federal_statement.xlsx')
        self.assertEqual((statement['om_in_bank'], statement['account_number']), ('federal', '12340100012345'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 1200.0), (date(2026, 11, 6), -8000.0), (date(2026, 11, 21), 250000.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (30500.0, 273700.0))
        self.assertIn('S0812341', statement['transactions'][0]['unique_import_id'])
        self.assertEqual(statement['transactions'][0]['partner_name'], 'ANITHA S')
        # a one-word remark of a layout we do not know is not a partner
        self.assertFalse(statement['transactions'][1]['partner_name'])

    def test_another_bank(self):
        """ A bank we do not know, by the Indian names of its columns: an HTML table named .xls, dates with dots,
        a balance followed by Cr, a narration on two rows and a total below. """
        statement = parse('other_bank_statement.xls')
        self.assertEqual((statement['om_in_bank'], statement['account_number']), ('other', '112233445566'))
        self.assertEqual(lines(statement), [(date(2026, 11, 4), 1500.0), (date(2026, 11, 9), -3200.0)])
        self.assertEqual(statement['transactions'][0]['payment_ref'], 'BY CASH DEPOSIT KOCHI BRANCH COUNTER')
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (12000.0, 10300.0))

    def test_wrong_files(self):
        """ A file whose balances do not follow, or whose written balances differ, is refused with the reason. """
        content = read('axis_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'balance of row 14'):
            parse('axis_statement.csv', content.replace(',,6400.00,', ',,6500.00,').encode())
        with self.assertRaisesRegex(StatementFileError, 'opening balance 14000.00'):
            parse('axis_statement.csv', content.replace(',,OPENING BALANCE,,,15000.00', ',,OPENING BALANCE,,,14000.00')
                  .encode())
        with self.assertRaisesRegex(StatementFileError, "Row 13 .* date '31-13-2026' cannot be read"):
            parse('axis_statement.csv', content.replace('03-11-2026', '31-13-2026', 1).encode())
        content = read('sbi_statement.xls').decode()
        with self.assertRaisesRegex(StatementFileError, 'opening balance 1'):
            parse('sbi_statement.xls', content.replace('1,25,000.00', '1,20,000.00', 1).encode())

    def test_other_formats(self):
        """ The files of the other formats, and a table without balance of a bank we do not know, are left to the
        other parsers; ours are not taken by theirs. """
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'<?xml version="1.0"?><Document/>',
                     b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', b':20:STARTUMS\n:25:NL02ABNA0123456789\n',
                     b'Date,Description,Debit,Credit\n2026-10-01,Coffee,2.50,\n', b'', b'%PDF-1.4'):
            self.assertIsNone(indian_bank.parse(data, 'file.csv', {}), data)
        for name in ('sbi_statement.xls', 'hdfc_statement.txt', 'axis_statement.csv', 'kotak_statement.csv'):
            for parser in (camt, ofx, mt940, qif):
                self.assertIsNone(parser.parse(read(name), name, {}), (name, parser.__name__))

    def test_narrations(self):
        cases = [
            ('UPI/DR/631234567890/RAVI KUMAR/SBIN/ravi@oksbi/Rent--', 'sbi', ('UPI', 'RAVI KUMAR', '631234567890')),
            ('UPI-RAVI KUMAR-ravi@okhdfcbank-HDFC0000123-631234567890-RENT', 'hdfc',
             ('UPI', 'RAVI KUMAR', '631234567890')),
            ('NEFT DR-SBIN0001234-KOCHI TRADERS-NETBANK-HDFCN52026111012345', 'hdfc',
             ('NEFT', 'KOCHI TRADERS', 'HDFCN52026111012345')),
            ('UPI/P2M/631234567894/KOCHI TRADERS/YES BANK LIMITED YBS/Spices', 'axis',
             ('UPI', 'KOCHI TRADERS', '631234567894')),
            ('UPI/RAVI KUMAR/631234567895/Rent', 'kotak', ('UPI', 'RAVI KUMAR', '631234567895')),
            ('UPI/631234567891/Spices order/kochi@okicici/ICICI Bank/ICI1a2b', 'icici', ('UPI', None, '631234567891')),
            # an unknown layout: the single name of two words, never a remark nor a bank
            ('UPI IN/631234567896/anitha@okhdfcbank/ANITHA S', None, ('UPI', 'ANITHA S', '631234567896')),
            ('UPI/631234567897/Rent/HDFC BANK', None, ('UPI', None, '631234567897')),
            ('IMPS/631234567898/RAVI KUMAR/ANITHA S', None, ('IMPS', None, '631234567898')),
            # a layout that does not fit falls back to the cautious reading
            ('UPI-ravi@okhdfcbank-RAVI KUMAR', 'hdfc', ('UPI', 'RAVI KUMAR', None)),
        ]
        for text, bank, (channel, partner, ref) in cases:
            values = narration.parse(text, bank)
            self.assertEqual((values['channel'], values['partner_name'], values['ref']), (channel, partner, ref), text)
        self.assertEqual(narration.parse('CREDIT INTEREST CAPITALISED', 'hdfc'), {})


@tagged('post_install', '-at_install')
class TestIndianBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.sbi = cls.company_data['default_journal_bank']
        cls.sbi.bank_account_id = Bank.create({'account_number': '31234567890', 'partner_id': partner.id})
        cls.hdfc = cls.env['account.journal'].create({
            'name': 'HDFC Bank', 'type': 'bank', 'code': 'HDFC',
            'bank_account_id': Bank.create({'account_number': '50200012345678', 'partner_id': partner.id}).id,
        })
        cls.kotak = cls.env['account.journal'].create({
            'name': 'Kotak', 'type': 'bank', 'code': 'KTK',
            'bank_account_id': Bank.create({'account_number': '7712004321', 'partner_id': partner.id}).id,
        })
        # a company: a partner with its own GSTIN
        cls.kochi_traders = cls.env['res.partner'].create({'name': 'Kochi Traders', 'vat': '24ABCPM8965E1ZE'})

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Indian files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_in_bank_statement')])
        self.assertTrue(module.auto_install)
        self.assertEqual(set(module.dependencies_id.mapped('name')), {'om_account_bank_statement_import', 'l10n_in'})

    def test_import_sbi(self):
        """ The account written with leading zeros finds its journal; balances, lines and partner are set. """
        statement = self._import('sbi_statement.xls')
        self.assertEqual(statement.journal_id, self.sbi)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (125000.0, 153013.5))
        self.assertTrue(statement.is_complete)
        self.assertEqual(sorted(statement.line_ids.mapped('amount')), [-15000.0, -7250.5, -236.0, 2000.0, 48500.0])
        neft = statement.line_ids.filtered(lambda line: line.amount == 48500.0)
        self.assertEqual((neft.partner_name, neft.partner_id), ('KOCHI TRADERS', self.kochi_traders))
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('sbi_statement.xls')

    def test_import_hdfc_twice_in_two_formats(self):
        statement = self._import('hdfc_statement.xls')
        self.assertEqual(statement.journal_id, self.hdfc)
        self.assertEqual(len(statement.line_ids), 6)
        # the text download of the same period, which has no account number, in the journal chosen
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('hdfc_statement.txt', journal_id=self.hdfc.id)
        # the account of another journal is refused in the chosen one
        with self.assertRaisesRegex(UserError, 'belongs to the journal'):
            self._import('sbi_statement.xls', journal_id=self.hdfc.id)

    def test_import_masked_account(self):
        """ A masked account finds the only journal whose account ends with its digits, and none when two do. """
        Wizard = self.env['account.statement.import']
        masked = {'account_number': 'XXXXXXXX4321', 'om_in_bank': 'kotak'}
        self.assertEqual(Wizard._match_journal(masked), self.kotak)
        # too few digits to be sure, or a file of another format
        self.assertFalse(Wizard._match_journal(dict(masked, account_number='XXXXXXXXX321')))
        self.assertFalse(Wizard._match_journal(dict(masked, om_in_bank=None)))
        self.hdfc.bank_account_id = self.env['res.partner.bank'].create({
            'account_number': '9900004321', 'partner_id': self.env.company.partner_id.id})
        self.assertFalse(Wizard._match_journal(masked))
        with self.assertRaisesRegex(UserError, 'No journal was found for the account XXXXXXXX4321'):
            self._import('kotak_statement.csv')
        statement = self._import('kotak_statement.csv', journal_id=self.kotak.id)
        self.assertEqual(statement.journal_id, self.kotak)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (5000.0, 8782.3))

    def test_a_wrong_file_stops_the_import(self):
        content = read('axis_statement.csv').replace(b',,6400.00,', b',,6500.00,')
        with self.assertRaisesRegex(UserError, 'axis_statement.csv cannot be imported: The balance of row 14'):
            self._import('axis_statement.csv', content, journal_id=self.sbi.id)

    def test_a_file_map_still_reads_the_file(self):
        """ With a file map, the file is read by the map as before. """
        file_map = self.env['account.statement.import.map'].create({
            'name': 'HDFC text', 'date_format': '%d/%m/%y', 'column_date': 'Date', 'column_label': 'Narration',
            'column_debit': 'Debit Amount', 'column_credit': 'Credit Amount',
        })
        statement = self._import('hdfc_statement.txt', journal_id=self.hdfc.id, map_id=file_map.id)
        self.assertEqual(len(statement.line_ids), 6)
        self.assertFalse(any('-IN:' in (line.unique_import_id or '') for line in statement.line_ids))

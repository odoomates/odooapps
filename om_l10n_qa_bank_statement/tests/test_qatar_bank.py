from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, csv_file
from odoo.addons.om_l10n_qa_bank_statement.parsers import banks, qatar_bank
from odoo.addons.om_l10n_qa_bank_statement.parsers.qatar_bank import QatarReader

DATA = 'om_l10n_qa_bank_statement/tests/data/'
QNB_IBAN = 'QA78QNBA000000000123456789012'
CBQ_IBAN = 'QA61CBQA000000004561234567001'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = qatar_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


class TestQatarBankFiles(TransactionCase):

    def test_qnb(self):
        """ QNB by its IBAN: the opening balance row is not a transaction, two cheques of the same amount on the
        same day stay two, the reference column is kept. """
        statement = parse('qnb_statement.csv')
        self.assertEqual((statement['om_qa_bank'], statement['account_number'], statement['currency_code']),
                         ('qnb', QNB_IBAN, 'QAR'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (85000.0, 89047.5))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 3), 12500.0), (date(2026, 11, 5), -4200.0), (date(2026, 11, 5), -4200.0),
            (date(2026, 11, 28), -52.5)])
        self.assertEqual([line['ref'] for line in statement['transactions'][:3]],
                         ['FT26307001', '000321', '000322'])
        self.assertEqual(len({line['unique_import_id'] for line in statement['transactions']}), 4)
        self.assertTrue(statement['transactions'][0]['unique_import_id'].startswith('QA:'))

    def test_commercial_bank_excel(self):
        """ Commercial Bank by its SWIFT code: an Excel file with dates, withdrawals and deposits; the opening
        balance comes from the first running balance. """
        statement = parse('cbq_statement.xlsx')
        self.assertEqual((statement['om_qa_bank'], statement['account_number']), ('cbq', '4561234567001'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), -310.75), (date(2026, 11, 10), 7500.0), (date(2026, 11, 21), -9000.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (20000.0, 18189.25))

    def test_arabic_columns_and_another_bank(self):
        """ QIB with Arabic columns and the opening balance above the table; a Qatari bank we do not know, by its
        IBAN. """
        statement = parse('qib_statement.csv')
        self.assertEqual((statement['om_qa_bank'], statement['account_number']),
                         ('qib', 'QA14QISB000000000555666777888'))
        self.assertEqual(lines(statement), [(date(2026, 11, 2), 6000.0), (date(2026, 11, 15), -1500.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (40000.0, 44500.0))
        statement = parse('other_bank_statement.csv')
        self.assertEqual((statement['om_qa_bank'], statement['account_number']),
                         ('other', 'QA24ABQQ000000000011223344556'))
        self.assertEqual([line['amount'] for line in statement['transactions']], [750.0, -52.5])

    def test_detect_bank(self):
        self.assertEqual(banks.detect_bank('statement.csv', QNB_IBAN), ('qnb', 'iban'))
        self.assertEqual(banks.detect_bank('statement.csv', 'QA88BRWA000000000099887766554'), ('dukhan', 'iban'))
        self.assertEqual(banks.detect_bank('SWIFT: DOHBQAQAXXX'), ('doha', 'swift'))
        self.assertEqual(banks.detect_bank('Qatar Islamic Bank statement'), ('qib', 'name'))
        self.assertEqual(banks.detect_bank('statement.csv', 'QA24ABQQ000000000011223344556'), (None, None))

    def test_files_of_other_countries(self):
        """ A bank name alone is not enough (these banks also work abroad), a table of another country is left to
        the other readers, and in riyals it is read. """
        table = b'Date,Description,Debit,Credit,Balance\n01/11/2026,Transfer,100.00,,900.00\n'
        self.assertIsNone(qatar_bank.parse(b'Commercial Bank of Qatar\nAccount Number,31234567890\n' + table,
                                           'file.csv', {}))
        self.assertIsNone(qatar_bank.parse(b'Account Number,31234567890\nIFSC,SBIN0070123\nCurrency,INR\n' + table,
                                           'file.csv', {}))
        self.assertIsNone(qatar_bank.parse(b'IBAN,AE180260001012345678901\n' + table, 'file.csv', {}))
        statement = parse('file.csv', b'Commercial Bank of Qatar\nAccount Number,31234567890\nCurrency,QAR\n'
                                      + table)
        self.assertEqual((statement['om_qa_bank'], statement['balance_start']), ('cbq', 1000.0))
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'Date,Description,Debit,Credit\n2026-10-01,Tea,2.50,\n',
                     b'', b'%PDF-1.4'):
            self.assertIsNone(qatar_bank.parse(data, 'file.csv', {}), data)

    def test_wrong_files(self):
        """ A file whose balances do not follow is refused with the reason. """
        content = read('qnb_statement.csv').replace(b'"97,500.00"', b'"97,600.00"')
        with self.assertRaisesRegex(StatementFileError, 'balance of row'):
            parse('qnb_statement.csv', content)


@tagged('post_install', '-at_install')
class TestQatarBankImport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        qar = cls.env.ref('base.QAR')
        qar.active = True
        cls.qnb = cls.company_data['default_journal_bank']
        cls.qnb.write({'currency_id': qar.id,
                       'bank_account_id': Bank.create({'account_number': QNB_IBAN, 'partner_id': partner.id}).id})
        # the IBAN on the journal, the account number in the file
        cls.cbq = cls.env['account.journal'].create({
            'name': 'Commercial Bank', 'type': 'bank', 'code': 'CBQ', 'currency_id': qar.id,
            'bank_account_id': Bank.create({'account_number': CBQ_IBAN, 'partner_id': partner.id}).id,
        })

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Qatari files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_qa_bank_statement')])
        self.assertTrue(module.auto_install)
        self.assertEqual(set(module.dependencies_id.filtered('auto_install_required').mapped('name')),
                         {'om_account_bank_statement_import', 'l10n_qa'})
        self.assertIn(QatarReader, [type(reader) for reader in Wizard._om_bank_table_readers()])

    def test_import(self):
        """ The IBAN finds its journal, the account number of the file the journal of its IBAN; a second import
        brings nothing; a file is refused in the journal of another account. """
        with self.assertRaisesRegex(UserError, 'belongs to the journal'):
            self._import('qnb_statement.csv', journal_id=self.cbq.id)
        statement = self._import('qnb_statement.csv')
        self.assertEqual(statement.journal_id, self.qnb)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (85000.0, 89047.5))
        self.assertTrue(statement.is_complete)
        self.assertEqual(len(statement.line_ids), 4)
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('qnb_statement.csv')
        statement = self._import('cbq_statement.xlsx')
        self.assertEqual(statement.journal_id, self.cbq)
        self.assertEqual(len(statement.line_ids), 3)

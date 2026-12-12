from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError
from odoo.addons.om_l10n_ke_bank_statement.parsers import banks, kenya_bank

DATA = 'om_l10n_ke_bank_statement/tests/data/'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = kenya_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


@tagged('post_install', '-at_install')
class TestKenyaStatementFiles(TransactionCase):

    def test_mpesa_statement(self):
        """ M-Pesa: the header found below the rows about the organisation, newest first put oldest first, the
        failed and cancelled lines left out, the charge a line of its own with its own identifier, the A/C No. as
        reference and in the label, the other party as partner name; the Excel file gives the same transactions
        and identifiers as the CSV file. """
        statement = parse('mpesa_statement.csv')
        self.assertEqual((statement['om_ke_bank'], statement['account_number'], statement['currency_code']),
                         ('mpesa', '600999', 'KES'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (10000.0, 22567.0))
        transactions = statement['transactions']
        self.assertEqual([(line['date'], line['amount']) for line in transactions], [
            (date(2026, 11, 2), 11600.0), (date(2026, 11, 3), -2000.0), (date(2026, 11, 3), -33.0),
            (date(2026, 11, 5), 3000.0)])
        self.assertEqual([line['unique_import_id'] for line in transactions], [
            'KE:MPESA:RKA1AAA001', 'KE:MPESA:RKA1AAA003', 'KE:MPESA:RKA1AAA003:CHARGE', 'KE:MPESA:RKA1AAA004'])
        paybill = transactions[0]
        self.assertEqual((paybill['partner_name'], paybill['ref']), ('JANE WANJIKU', 'INV/2026/00001'))
        self.assertIn('INV/2026/00001', paybill['payment_ref'])
        self.assertEqual(transactions[2]['transaction_type'], 'Business Payment Charge')
        excel = parse('mpesa_statement.xlsx')
        self.assertEqual(
            [(line['date'], line['amount'], line['unique_import_id']) for line in excel['transactions']],
            [(line['date'], line['amount'], line['unique_import_id']) for line in transactions])
        self.assertEqual((excel['balance_start'], excel['balance_end_real']), (10000.0, 22567.0))

    def test_mpesa_wrong_rows(self):
        content = read('mpesa_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'both a Paid In and a Withdrawn'):
            parse('mpesa_statement.csv', content.replace(',"3,000.00",,', ',"3,000.00","-5.00",').encode())
        only_failed = '\n'.join(line for line in content.splitlines() if 'Completed' not in line)
        with self.assertRaisesRegex(StatementFileError, 'no completed transaction'):
            parse('mpesa_statement.csv', only_failed.encode())

    def test_bank_tables(self):
        """ A Kenyan bank by its SWIFT code or its name with shillings; a regional bank by its name alone, or a
        table in another currency, is left to the other readers. """
        table = b'Date,Description,Debit,Credit,Balance\n02/11/2026,Transfer,100.00,,900.00\n'
        statement = parse('file.csv', b'Account Number,1234567890\nSWIFT,KCBLKENX\n' + table)
        self.assertEqual((statement['om_ke_bank'], statement['account_number'], statement['balance_start']),
                         ('kcb', '1234567890', 1000.0))
        statement = parse('file.csv', b'Co-operative Bank of Kenya\nAccount Number,0112345678900\n' + table)
        self.assertEqual(statement['om_ke_bank'], 'coop')
        self.assertIsNone(kenya_bank.parse(b'Equity Bank\nAccount Number,1234567890\n' + table, 'file.csv', {}))
        statement = parse('file.csv', b'Equity Bank\nAccount Number,1234567890\nCurrency,KES\n' + table)
        self.assertEqual(statement['om_ke_bank'], 'equity')
        self.assertIsNone(kenya_bank.parse(b'Account Number,1234567890\nCurrency,AED\n' + table, 'file.csv', {}))
        self.assertEqual(banks.detect_bank('NCBA Bank Kenya PLC statement'), ('ncba', 'name'))


@tagged('post_install', '-at_install')
class TestKenyaStatementImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ke')
    def setUpClass(cls):
        super().setUpClass()
        cls.mpesa = cls.company_data['default_journal_bank']
        cls.mpesa.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': '600999', 'partner_id': cls.env.company.partner_id.id,
        })

    def _import(self, name, data=None):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({'attachment_ids': [Command.set(attachment.ids)]})
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_reimport_no_duplicates(self):
        """ The receipt number skips the transactions already imported: the same file again (CSV or Excel)
        brings nothing; a statement of an overlapping period brings only the new ones, with the balances around
        them so that the statement is complete. """
        statement = self._import('mpesa_statement.csv')
        self.assertEqual(statement.journal_id, self.mpesa)
        self.assertEqual(len(statement.line_ids), 4)
        self.assertTrue(statement.is_complete)
        for name in ('mpesa_statement.csv', 'mpesa_statement.xlsx'):
            with self.assertRaisesRegex(UserError, 'already imported'):
                self._import(name)
        later = self._import('mpesa_overlap.csv')
        self.assertEqual(sorted(later.line_ids.mapped('amount')), [-20000.0, 1500.0])
        self.assertEqual((later.balance_start, later.balance_end_real), (22567.0, 4067.0))
        self.assertTrue(later.is_complete)
        self.assertEqual(self.env['account.bank.statement.line'].search_count(
            [('journal_id', '=', self.mpesa.id)]), 6)

    def test_paybill_proposed_against_invoice(self):
        """ A Paybill payment whose A/C No. is the number of an open invoice is proposed against that invoice by
        the bank reconciliation. """
        line_model = self.env['account.bank.statement.line']
        if not hasattr(line_model, '_om_suggested_proposal'):
            self.skipTest('the bank reconciliation of Odoo Mates is not installed')
        customer = self.env['res.partner'].create({'name': 'Jane Wanjiku'})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': customer.id, 'invoice_date': '2026-11-01',
            'invoice_line_ids': [Command.create({'name': 'Goods', 'price_unit': 11600.0, 'tax_ids': []})],
        })
        invoice.action_post()
        data = read('mpesa_statement.csv').replace(b'INV/2026/00001', invoice.name.encode())
        statement = self._import('mpesa_statement.csv', data)
        paybill = statement.line_ids.filtered(lambda line: line.amount == 11600.0)
        self.assertIn(invoice.name, paybill.payment_ref)
        proposal = paybill._om_suggested_proposal()
        receivable = invoice.line_ids.filtered(lambda line: line.account_id.account_type == 'asset_receivable')
        self.assertEqual([match['aml_id'] for match in proposal.get('matches', [])], receivable.ids)

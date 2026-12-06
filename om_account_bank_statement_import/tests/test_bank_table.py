from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader

TABLE = """Example Bank
Account Statement
Account Number,XX1234567890
Currency,EUR
Opening Balance,1000.00

Date,Description,Withdrawal,Deposit,Balance
05/02/2026,CARD SUPERMARKET,100.50,,3399.50
03/02/2026,TRANSFER FROM CUSTOMER LTD,,2500.00,3500.00
01/02/2026,BANK CHARGES,,,
Closing Balance,,,,3399.50
"""


class ExampleReader(BankTableReader):
    country = 'XX'
    statement_key = 'om_test_bank'
    iban_length = 18
    iban_bank_length = 4
    currencies = ('EUR',)

    def detect_bank(self, text, iban):
        return ('example', 'name') if 'example bank' in text.lower() else (None, None)

    def bank_name(self, bank):
        return 'Example Bank'

    def narration(self, label, bank):
        if label.startswith('TRANSFER FROM '):
            return {'partner_name': label[len('TRANSFER FROM '):], 'channel': 'Transfer'}
        return {}


@tagged('post_install', '-at_install')
class TestBankTable(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data['default_journal_bank']
        cls.journal.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': '1234567890', 'partner_id': cls.env.company.partner_id.id})
        cls.journal.currency_id = cls.env.ref('base.EUR')
        cls.env.ref('base.EUR').active = True

    def _import(self, content, filename='statement.csv', **values):
        attachment = self.env['ir.attachment'].create({'name': filename, 'raw': content.encode()})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values})
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def _with_reader(self, *readers):
        return patch.object(self.registry['account.statement.import'], '_om_bank_table_readers',
                            lambda wizard: list(readers))

    def test_read_a_bank_table(self):
        statement = ExampleReader().parse(TABLE.encode(), 'statement.csv')[0]
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (1000.0, 3399.5))
        self.assertEqual(statement['account_number'], 'XX1234567890')
        self.assertEqual(statement['om_test_bank'], 'example')
        # newest first in the file: oldest first in the statement, the row without an amount skipped
        transactions = statement['transactions']
        self.assertEqual([transaction['amount'] for transaction in transactions], [2500.0, -100.5])
        self.assertEqual(transactions[0]['partner_name'], 'CUSTOMER LTD')
        self.assertEqual(transactions[0]['unique_import_id'], 'XX:2026-02-03:2500.00:3500.00')

    def test_wrong_balances_are_refused(self):
        reader = ExampleReader()
        with self.assertRaisesRegex(Exception, 'closing balance'):
            reader.parse(TABLE.replace('Closing Balance,,,,3399.50', 'Closing Balance,,,,3300.00').encode(), 'a.csv')
        with self.assertRaisesRegex(Exception, 'balance of row'):
            reader.parse(TABLE.replace(',100.50,,3399.50', ',100.00,,3399.50').encode(), 'a.csv')

    def test_import_through_the_wizard(self):
        # no reader installed: the file is not a statement the import knows, as before
        with self.assertRaises(UserError):
            self._import(TABLE)
        with self._with_reader(ExampleReader()):
            statement = self._import(TABLE)
        self.assertEqual(statement.journal_id, self.journal)
        self.assertEqual(statement.line_ids.sorted('date').mapped('amount'), [2500.0, -100.5])
        self.assertEqual(statement.balance_end_real, 3399.5)

    def test_the_reader_that_knows_the_bank_wins(self):
        class OtherReader(ExampleReader):
            statement_key = 'om_other_bank'

            def detect_bank(self, text, iban):
                return None, None

            def bank_name(self, bank):
                return 'Other Bank'

        with self._with_reader(OtherReader(), ExampleReader()):
            statement = self._import(TABLE)
        self.assertTrue(statement.name.startswith('Example Bank'))

    def test_masked_account_number(self):
        reader = ExampleReader()
        journals = self.env['account.journal'].search([('bank_account_id', '!=', False)])
        self.assertEqual(reader.match_journal({'account_number': 'XXXXXX7890'}, journals), self.journal)
        self.assertEqual(reader.match_journal({'account_number': '001234567890'}, journals), self.journal)
        self.assertFalse(reader.match_journal({'account_number': 'XXXXXXX890'}, journals))

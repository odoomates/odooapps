from odoo.tests import TransactionCase, tagged

from odoo.addons.om_l10n_gcc_bank_statement.parsers import gcc_iban
from odoo.addons.om_l10n_gcc_bank_statement.parsers.gcc_bank import GccBankReader


@tagged('post_install', '-at_install')
class TestGccIbans(TransactionCase):

    def test_ibans(self):
        self.assertEqual(gcc_iban.iban_parts('AE07 0331 2345 6789 0123 456'),
                         {'country': 'AE', 'bank_code': '033', 'account': '1234567890123456'})
        self.assertEqual(gcc_iban.iban_parts('SA0380000000608010167519')['bank_code'], '80')
        self.assertEqual(gcc_iban.iban_parts('BH67BMAG00001299123456')['bank_code'], 'BMAG')
        self.assertEqual(gcc_iban.iban_parts('KW81CBKU0000000000001234560101')['bank_code'], 'CBKU')
        self.assertEqual(gcc_iban.iban_parts('QA58DOHB00001234567890ABCDEFG')['bank_code'], 'DOHB')
        # wrong check digits, wrong length, not a GCC IBAN
        self.assertIsNone(gcc_iban.iban_parts('AE08 0331 2345 6789 0123 456'))
        self.assertIsNone(gcc_iban.iban_parts('SA03800000006080101675'))
        self.assertIsNone(gcc_iban.iban_parts('GB29NWBK60161331926819'))


ARABIC_TABLE = """كشف حساب
رقم الحساب,SA0380000000608010167519
العملة,SAR
رصيد افتتاحي,١٠٠٠٫٠٠

التاريخ,البيان,مدين,دائن,الرصيد
02/03/2026,تحويل وارد من شركة الأمل,,"٢٬٥٠٠٫٠٠","3,500.00"
05/03/2026,سحب نقدي,100.00 ر.س,,"3,400.00"
"""


class SaudiTestReader(GccBankReader):
    country = 'SA'
    statement_key = 'om_test_gcc_bank'


@tagged('post_install', '-at_install')
class TestGccBankReader(TransactionCase):

    def test_arabic_statement(self):
        statement = SaudiTestReader().parse(ARABIC_TABLE.encode(), 'statement.csv')[0]
        self.assertEqual(statement['account_number'], 'SA0380000000608010167519')
        self.assertEqual(statement['currency_code'], None)
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (1000.0, 3400.0))
        transactions = statement['transactions']
        self.assertEqual([transaction['amount'] for transaction in transactions], [2500.0, -100.0])
        # the narration keeps its spelling
        self.assertEqual(transactions[0]['payment_ref'], 'تحويل وارد من شركة الأمل')
        self.assertEqual(transactions[0]['unique_import_id'], 'SA:2026-03-02:2500.00:3500.00')

    def test_foreign_file_is_left_to_other_readers(self):
        table = ARABIC_TABLE.replace('SA0380000000608010167519', 'AE070331234567890123456').replace(
            'العملة,SAR', 'العملة,AED')
        self.assertIsNone(SaudiTestReader().parse(table.encode(), 'statement.csv'))

    def test_journal_of_an_iban(self):
        reader = SaudiTestReader()
        self.assertEqual((reader.iban_length, reader.iban_bank_length, reader.currencies), (24, 2, ('SAR',)))
        self.assertEqual(reader.iban_parts('SA0380000000608010167519')['account'], '000000608010167519')
        self.assertIsNone(reader.iban_parts('AE070331234567890123456'))

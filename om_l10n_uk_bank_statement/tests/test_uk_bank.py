from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_uk_bank_statement.parsers import uk_bank

DATA = 'om_l10n_uk_bank_statement/tests/data/'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name):
    statements = uk_bank.parse(read(name), name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


class TestUkBankFiles(TransactionCase):

    def test_banks_known_by_their_columns(self):
        expected = {
            'monzo_statement.csv': ('monzo', 'GBP', None),
            'starling_statement.csv': ('starling', 'GBP', None),
            'barclays_statement.csv': ('barclays', 'GBP', '20320613152170'),
            'lloyds_statement.csv': ('lloyds', 'GBP', '30945712345678'),
            'natwest_statement.csv': ('natwest', 'GBP', '60161331926819'),
            'revolut_statement.csv': ('revolut', 'GBP', None),
            'wise_statement.csv': ('wise', 'EUR', None),
        }
        for name, values in expected.items():
            statement = parse(name)
            self.assertEqual((statement['om_uk_bank'], statement['currency_code'], statement['account_number']),
                             values, name)

    def test_lloyds_newest_first(self):
        """ Debit and credit columns, the newest transaction first: the balances put them back in order. """
        statement = parse('lloyds_statement.csv')
        self.assertEqual(lines(statement), [(date(2026, 11, 12), -2000.0), (date(2026, 11, 13), 1500.0),
                                            (date(2026, 11, 14), -95.2)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (10500.0, 9904.8))

    def test_starling_opening_row_and_party(self):
        statement = parse('starling_statement.csv')
        self.assertEqual(statement['balance_start'], 5000.0)
        first = statement['transactions'][0]
        self.assertEqual((first['payment_ref'], first['partner_name'], first['ref']),
                         ('Thames Plumbing Ltd', 'Thames Plumbing Ltd', 'TVB INV 1043'))

    def test_revolut_fee_and_pending(self):
        """ The pending card payment is left out; the fee is taken off the amount, as from the balance. """
        statement = parse('revolut_statement.csv')
        self.assertEqual(lines(statement), [(date(2026, 11, 18), -800.2), (date(2026, 11, 20), 1000.0)])
        self.assertEqual(statement['balance_end_real'], 5199.8)
        self.assertEqual(statement['transactions'][1]['partner_name'], 'Oakwood Homes Ltd')

    def test_monzo_and_wise_parties(self):
        monzo = parse('monzo_statement.csv')
        self.assertEqual(monzo['transactions'][0]['partner_name'], 'Reading Timber Supplies')
        self.assertFalse(monzo['match_by_content'])
        wise = parse('wise_statement.csv')
        self.assertEqual([line['partner_name'] for line in wise['transactions']],
                         ['Bois Durand SARL', 'Atelier Lemaire'])

    def test_apostrophes_dropped(self):
        statement = parse('natwest_statement.csv')
        self.assertEqual(statement['transactions'][0]['payment_ref'], 'HENLEY JOINERY , INV 301 , FP 16/11/26')

    def test_gb_iban_without_a_known_bank(self):
        statement = parse('iban_statement.csv')
        self.assertEqual((statement['om_uk_bank'], statement['account_number']), ('other', 'GB29NWBK60161331926819'))
        self.assertEqual(lines(statement), [(date(2026, 12, 2), -25.0), (date(2026, 12, 3), 500.0)])

    def test_other_country_declined(self):
        """ A table without a UK bank, GB IBAN or pounds is left to the readers of the other countries. """
        self.assertIsNone(parse('other_country_statement.csv'))
        data = read('iban_statement.csv').replace(b'IBAN: GB29 NWBK 6016 1331 9268 19', b'Bank: HSBC India')
        self.assertIsNone(uk_bank.parse(data, 'hsbc.csv', {}))

    def test_sort_code_account(self):
        self.assertEqual(uk_bank.sort_code_account('20-32-06 13152170'), ('203206', '13152170'))
        self.assertEqual(uk_bank.sort_code_account('GB29 NWBK 6016 1331 9268 19'), ('601613', '31926819'))
        self.assertEqual(uk_bank.sort_code_account('12345678'), ('', ''))


@tagged('post_install', '-at_install')
class TestUkBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.lloyds = cls.company_data['default_journal_bank']
        cls.lloyds.bank_account_id = Bank.create({
            'account_number': '12345678', 'clearing_number': '309457', 'partner_id': partner.id})
        cls.natwest = cls.env['account.journal'].create({
            'name': 'NatWest', 'type': 'bank', 'code': 'NWB',
            'bank_account_id': Bank.create({'account_number': 'GB29NWBK60161331926819',
                                            'partner_id': partner.id}).id,
        })
        cls.barclays = cls.env['account.journal'].create({
            'name': 'Barclays', 'type': 'bank', 'code': 'BARC',
            'bank_account_id': Bank.create({'account_number': '13152170', 'partner_id': partner.id}).id,
        })

    def _import(self, name, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name)})
        wizard = self.env['account.statement.import'].create({'attachment_ids': [Command.set(attachment.ids)],
                                                              **values})
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_uk_bank_statement')])
        self.assertTrue(module.auto_install)
        self.assertIn(uk_bank.UkReader, [type(reader) for reader in
                                         self.env['account.statement.import']._om_bank_table_readers()])

    def test_journal_of_the_sort_code_and_account(self):
        """ Sort code and account of the file against the sort code of the journal, its GB IBAN, or its account
        number alone; a second import brings nothing. """
        statement = self._import('lloyds_statement.csv')
        self.assertEqual(statement.journal_id, self.lloyds)
        self.assertEqual(len(statement.line_ids), 3)
        self.assertEqual(self._import('natwest_statement.csv').journal_id, self.natwest)
        self.assertEqual(self._import('barclays_statement.csv').journal_id, self.barclays)
        with self.assertRaises(UserError):
            self._import('lloyds_statement.csv')

    def test_other_journal_refused(self):
        with self.assertRaisesRegex(UserError, 'belongs to the journal'):
            self._import('lloyds_statement.csv', journal_id=self.natwest.id)

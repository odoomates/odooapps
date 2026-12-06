from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, csv_file
from odoo.addons.om_l10n_sa_bank_statement.parsers import banks, narration, saudi_bank

DATA = 'om_l10n_sa_bank_statement/tests/data/'
RAJHI_IBAN = 'SA0380000000608010167519'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None):
    statements = saudi_bank.parse(read(name) if data is None else data, name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


class TestSaudiBankFiles(TransactionCase):

    def test_alrajhi(self):
        """ Al Rajhi: the IBAN above the table, the Gregorian date taken next to the Hijri one, the opening and
        closing rows are not transactions, two payments of the same amount on one day stay two. """
        statement = parse('alrajhi_statement.xlsx')
        self.assertEqual((statement['om_sa_bank'], statement['account_number'], statement['currency_code']),
                         ('alrajhi', RAJHI_IBAN, 'SAR'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (150000.0, 169999.75))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 2), 34500.0), (date(2026, 11, 3), -1250.75), (date(2026, 11, 3), -5000.0),
            (date(2026, 11, 3), -5000.0), (date(2026, 11, 10), -12000.0), (date(2026, 11, 30), 8750.5)])
        sarie, sadad, ips = statement['transactions'][:3]
        self.assertEqual((sarie['partner_name'], sarie['ref'], sarie['transaction_type']),
                         ('NAJD SUPPLIES CO', 'SAR2611020001', 'SARIE'))
        self.assertEqual(sadad['transaction_type'], 'SADAD')
        self.assertEqual((ips['partner_name'], ips['transaction_type']), ('KHALID SAAD ALOTAIBI', 'Instant payment'))
        self.assertEqual(statement['transactions'][4]['ref'], '000123')
        self.assertEqual(len({line['unique_import_id'] for line in statement['transactions']}), 6)

    def test_snb_arabic(self):
        """ SNB: Arabic column names, Arabic-Indic digits, the other party as the narration writes it. """
        statement = parse('snb_statement.csv')
        self.assertEqual((statement['om_sa_bank'], statement['account_number']), ('snb', '10000123456789'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 5), 20000.0), (date(2026, 11, 7), -3000.0), (date(2026, 11, 15), -115.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (25000.0, 41885.0))
        transfer, cheque, _fee = statement['transactions']
        self.assertEqual(transfer['partner_name'], 'شركة النخيل للتجارة')
        self.assertEqual(cheque['ref'], '000456')

    def test_riyad(self):
        """ Riyad Bank: newest first, the amount with Dr/Cr, a masked account. """
        statement = parse('riyad_statement.csv')
        self.assertEqual((statement['om_sa_bank'], statement['account_number']), ('riyad', 'XXXXXXXX4321'))
        self.assertEqual(lines(statement), [
            (date(2026, 11, 1), -1200.0), (date(2026, 11, 8), 10000.0), (date(2026, 11, 15), -500.0)])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (5000.0, 13300.0))

    def test_hijri_dates_only(self):
        with self.assertRaisesRegex(StatementFileError, 'Hijri dates only'):
            parse('hijri_only_statement.csv')

    def test_other_countries_are_left_to_the_other_readers(self):
        """ A statement of a bank that also works in the UAE, with a UAE IBAN and dirhams, is not read. """
        self.assertIsNone(parse('uae_enbd_statement.csv'))
        # the same table with a Saudi IBAN is
        data = read('uae_enbd_statement.csv').replace(b'AE180260001012345678901', RAJHI_IBAN.encode()).replace(
            b'AED', b'SAR')
        self.assertEqual(parse('statement.csv', data)['account_number'], RAJHI_IBAN)

    def test_banks_and_columns(self):
        self.assertEqual(banks.detect_bank('', 'SA4420000001234567891234'), ('riyad', 'iban'))
        self.assertEqual(banks.detect_bank('Statement RIBLSARI', None), ('riyad', 'swift'))
        self.assertEqual(banks.detect_bank('مصرف الراجحي', None), ('alrajhi', 'name'))
        roles = saudi_bank.SaudiReader.ROLE_OF_COLUMN
        self.assertEqual(roles[banks.key('الرصيد')], 'balance')
        self.assertEqual(roles[banks.key('رصيد')], 'balance')
        self.assertEqual(roles[banks.key('التاريخ الهجري')], 'hijri')

    def test_narrations(self):
        values = narration.parse('SADAD BILL PAYMENT BILLER 002 BILL NO 1002345678')
        self.assertEqual((values['channel'], values['bill']), ('SADAD', '1002345678'))
        values = narration.parse('VIRTUAL IBAN SA4420000001234567891234 PAYMENT')
        self.assertEqual((values['virtual'], values['iban']), ('001234567891234', None))
        self.assertEqual(narration.parse('PROFIT CREDITED'), {})


@tagged('post_install', '-at_install')
class TestSaudiBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('sa')
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env.company.partner_id
        Bank = cls.env['res.partner.bank']
        cls.rajhi = cls.company_data['default_journal_bank']
        cls.rajhi.bank_account_id = Bank.create({'account_number': RAJHI_IBAN, 'partner_id': partner.id})
        cls.riyad = cls.env['account.journal'].create({
            'name': 'Riyad', 'type': 'bank', 'code': 'RIBL',
            'bank_account_id': Bank.create({'account_number': '2020004321', 'partner_id': partner.id}).id,
        })
        cls.supplier = cls.env['res.partner'].create({'name': 'Najd Supplies Co'})

    def _import(self, name, data=None, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name) if data is None else data})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Saudi files are read before them without a map. """
        self.assertEqual(self.env['account.statement.import']._get_parsers()[-1], csv_file.parse)
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_sa_bank_statement')])
        self.assertTrue(module.auto_install)

    def test_import_alrajhi(self):
        """ The IBAN finds its journal; balances, lines and partner are set; a second import brings nothing. """
        statement = self._import('alrajhi_statement.xlsx')
        self.assertEqual(statement.journal_id, self.rajhi)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (150000.0, 169999.75))
        self.assertEqual(len(statement.line_ids), 6)
        sarie = statement.line_ids.filtered(lambda line: line.amount == 34500.0)
        self.assertEqual(sarie.partner_name, 'NAJD SUPPLIES CO')
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('alrajhi_statement.xlsx')

    def test_match_journal(self):
        Wizard = self.env['account.statement.import']
        # an IBAN in the file, the account number on the journal
        self.assertEqual(Wizard._match_journal({'account_number': 'SA4420000000000002020004321'[:24],
                                                'om_sa_bank': 'riyad'}), Wizard.env['account.journal'])
        self.assertEqual(Wizard._match_journal({'account_number': 'SA4420000000000002020004321'[:6] + '0' * 8
                                                + '2020004321', 'om_sa_bank': 'riyad'}), self.riyad)
        # a masked account: the only journal ending with its digits
        masked = {'account_number': 'XXXXXXXX4321', 'om_sa_bank': 'riyad'}
        self.assertEqual(Wizard._match_journal(masked), self.riyad)
        self.assertFalse(Wizard._match_journal(dict(masked, account_number='XXXXXXXXX321')))
        self.assertFalse(Wizard._match_journal(dict(masked, om_sa_bank=None)))
        statement = self._import('riyad_statement.csv')
        self.assertEqual(statement.journal_id, self.riyad)

    def test_a_wrong_file_stops_the_import(self):
        content = read('riyad_statement.csv').replace(b'"10,000.00"', b'"10,100.00"')
        with self.assertRaisesRegex(UserError, 'riyad_statement.csv cannot be imported'):
            self._import('riyad_statement.csv', content, journal_id=self.riyad.id)

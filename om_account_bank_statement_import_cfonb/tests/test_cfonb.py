from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_account_bank_statement_import_cfonb.parsers import cfonb

ACCOUNT_A = {'bank': '30004', 'branch': '00003', 'account': '00012345678', 'currency': 'EUR', 'decimals': 2}
ACCOUNT_B = {'bank': '30002', 'branch': '00550', 'account': '0000157841Z', 'currency': 'XPF', 'decimals': 0}
IBAN_A = 'FR76 3000 4000 0300 0123 4567 897'
RIB_B = '30002 00550 0000157841Z 25'


def _amount_zone(amount, decimals):
    """ 14 characters: the digits, the last one replaced by the letter of its digit and of the sign """
    digits = str(round(abs(amount) * 10 ** decimals)).rjust(14, '0')
    letters = '{ABCDEFGHI' if amount >= 0 else '}JKLMNOPQR'
    return digits[:-1] + letters[int(digits[-1])]


def balance(code, account, day, amount):
    """ an old (01) or a new (07) balance """
    line = (code + account['bank'] + ' ' * 4 + account['branch'] + account['currency'] + str(account['decimals'])
            + ' ' + account['account'] + ' ' * 2 + day + ' ' * 50 + _amount_zone(amount, account['decimals'])
            + ' ' * 16)
    assert len(line) == 120, line
    return line


def movement(account, day, amount, label, reference='', entry='', interbank='', internal=''):
    line = ('04' + account['bank'] + internal.ljust(4) + account['branch'] + account['currency']
            + str(account['decimals']) + ' ' + account['account'] + interbank.ljust(2) + day + ' ' * 2 + day
            + label.ljust(31)[:31] + ' ' * 2 + entry.ljust(7) + ' ' * 2 + _amount_zone(amount, account['decimals'])
            + reference.ljust(16))
    assert len(line) == 120, line
    return line


def complement(account, day, qualifier, information, interbank='', internal=''):
    line = ('05' + account['bank'] + internal.ljust(4) + account['branch'] + account['currency']
            + str(account['decimals']) + ' ' + account['account'] + interbank.ljust(2) + day + ' ' * 5
            + qualifier.ljust(3) + information.ljust(70)[:70] + ' ' * 2)
    assert len(line) == 120, line
    return line


A_DAY_1 = [
    balance('01', ACCOUNT_A, '021126', 1500.00),
    movement(ACCOUNT_A, '021126', 2400.05, 'VIR SEPA RECU', entry='0000123', interbank='05', internal='0158'),
    complement(ACCOUNT_A, '021126', 'NPY', 'ACME DISTRIBUTION SA', interbank='05', internal='0158'),
    complement(ACCOUNT_A, '021126', 'LIB', 'FACTURE FA2026-0042', interbank='05', internal='0158'),
    complement(ACCOUNT_A, '021126', 'RCN', 'E2E-ACME-77', interbank='05', internal='0158'),
    movement(ACCOUNT_A, '021126', -125.43, 'PRLV SEPA EDF', reference='PRLV2611EDF', interbank='01'),
    complement(ACCOUNT_A, '021126', 'NBE', 'EDF SA', interbank='01'),
    movement(ACCOUNT_A, '021126', -9.90, 'COMMISSION INTERVENTION', interbank='15'),
    balance('07', ACCOUNT_A, '021126', 3764.72),
]
A_DAY_2 = [
    balance('01', ACCOUNT_A, '031126', 3764.72),
    movement(ACCOUNT_A, '031126', -3800.07, 'CHEQUE 1234567', reference='1234567', interbank='01'),
    balance('07', ACCOUNT_A, '031126', -35.35),
]
B_DAY_1 = [
    balance('01', ACCOUNT_B, '021126', 250000),
    movement(ACCOUNT_B, '021126', 120000, 'VIR RECU NOUMEA PECHE', interbank='05'),
    movement(ACCOUNT_B, '021126', -45500, 'CARTE 0211 SUPERMARCHE', interbank='11'),
    balance('07', ACCOUNT_B, '021126', 324500),
]
B_DAY_2 = [
    balance('01', ACCOUNT_B, '031126', 324500),
    movement(ACCOUNT_B, '031126', -324601, 'LOYER NOVEMBRE', interbank='06'),
    balance('07', ACCOUNT_B, '031126', -101),
]
# two accounts, two days each, written as the banks do: account by account, or day by day
CFONB_FILE = '\r\n'.join(A_DAY_1 + A_DAY_2 + B_DAY_1 + B_DAY_2) + '\r\n'


@tagged('post_install', '-at_install')
class TestCfonbParser(TransactionCase):

    def _parse(self, content):
        return cfonb.parse(content.encode('cp1252') if isinstance(content, str) else content, 'releve.cfo', {})

    def test_two_accounts_two_days(self):
        """ One statement per account, its days put together, with the balances of its first and last day. """
        first, second = self._parse(CFONB_FILE)
        self.assertEqual(first['rib'], '300040000300012345678')
        self.assertEqual(first['display_account'], '30004 00003 00012345678')
        self.assertEqual(first['currency_code'], 'EUR')
        self.assertEqual(first['balance_start'], 1500.0)
        self.assertEqual(first['balance_end_real'], -35.35)
        self.assertEqual(first['date'], date(2026, 11, 3))
        self.assertEqual(first['name'], 'CFONB 30004 00003 00012345678 2026-11-02 - 2026-11-03')
        self.assertEqual(first['accounts_in_file'], 2)
        self.assertEqual([line['date'] for line in first['transactions']],
                         [date(2026, 11, 2)] * 3 + [date(2026, 11, 3)])
        self.assertEqual(second['rib'], '30002005500000157841Z')
        self.assertEqual(second['currency_code'], 'XPF')
        self.assertEqual((second['balance_start'], second['balance_end_real']), (250000, -101))
        self.assertEqual(len(second['transactions']), 3)

    def test_sample_file(self):
        """ The sample file given with the module is the file of these tests. """
        with file_open('om_account_bank_statement_import_cfonb/static/demo/releve_cfonb120.txt', 'rb') as sample:
            self.assertEqual(self._parse(sample.read()), self._parse(CFONB_FILE))

    def test_amounts_signs_and_decimals(self):
        """ The last character of an amount is its last digit and its sign, the decimals are given per record. """
        first, second = self._parse(CFONB_FILE)
        self.assertEqual([line['amount'] for line in first['transactions']], [2400.05, -125.43, -9.90, -3800.07])
        self.assertEqual([line['amount'] for line in second['transactions']], [120000, -45500, -324601])
        # the amount zones as a bank writes them
        self.assertEqual(A_DAY_1[1][90:104], '0000000024000E')
        self.assertEqual(A_DAY_1[5][90:104], '0000000001254L')
        self.assertEqual(A_DAY_2[2][90:104], '0000000000353N')
        self.assertEqual(B_DAY_2[1][90:104], '0000000032460J')
        zone_of = {'0000000012345{': 1234.50, '0000000012345}': -1234.50, '0000000000000{': 0.0,
                   '0000000000099R': -9.99, '00000000000012': 0.12}
        for zone, expected in zone_of.items():
            line = balance('01', ACCOUNT_A, '021126', 0)[:90] + zone + ' ' * 16
            self.assertEqual(cfonb._amount(line, 1), expected, zone)
        three_decimals = balance('01', dict(ACCOUNT_A, currency='TND', decimals=3), '021126', -1.234)
        self.assertEqual(cfonb._amount(three_decimals, 1), -1.234)

    def test_complements_and_labels(self):
        """ The 05 complements continue the label, give the other party and the reference, and go to the notes. """
        credit, debit, fee, cheque = self._parse(CFONB_FILE)[0]['transactions']
        self.assertEqual(credit['payment_ref'], 'VIR SEPA RECU FACTURE FA2026-0042')
        self.assertEqual(credit['partner_name'], 'ACME DISTRIBUTION SA')
        self.assertEqual(credit['ref'], 'E2E-ACME-77')
        self.assertEqual(credit['narration'], 'NPY ACME DISTRIBUTION SA\nLIB FACTURE FA2026-0042\nRCN E2E-ACME-77')
        self.assertEqual(credit['transaction_type'], '05')
        self.assertEqual(debit['payment_ref'], 'PRLV SEPA EDF')
        self.assertEqual(debit['partner_name'], 'EDF SA')
        self.assertEqual(debit['ref'], 'PRLV2611EDF')
        self.assertEqual(fee['payment_ref'], 'COMMISSION INTERVENTION')
        self.assertFalse(fee['narration'])
        self.assertEqual(cheque['ref'], '1234567')

    def test_unique_import_ids(self):
        """ Every movement has its own identifier, the same when its day comes again in another file. """
        statements = self._parse(CFONB_FILE)
        ids = [line['unique_import_id'] for statement in statements for line in statement['transactions']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(ids))
        again = self._parse('\n'.join(A_DAY_2))[0]['transactions']
        self.assertEqual(again[0]['unique_import_id'], statements[0]['transactions'][-1]['unique_import_id'])
        # two identical movements of one day stay two
        twice = [A_DAY_2[0], A_DAY_2[1], A_DAY_2[1], balance('07', ACCOUNT_A, '031126', -3835.42)]
        first, second = self._parse('\n'.join(twice))[0]['transactions']
        self.assertNotEqual(first['unique_import_id'], second['unique_import_id'])

    def test_file_layouts_and_encodings(self):
        """ Without line breaks, with LF or CRLF, with or without trailing spaces, in Latin-1 or in UTF-8. """
        expected = self._parse(CFONB_FILE)
        self.assertEqual(self._parse(CFONB_FILE.replace('\r\n', '')), expected)
        self.assertEqual(self._parse(CFONB_FILE.replace('\r\n', '\n')), expected)
        trimmed = '\r\n'.join(line.rstrip() + '   ' for line in CFONB_FILE.split('\r\n'))
        self.assertEqual(self._parse(trimmed), expected)
        accented = CFONB_FILE.replace('LOYER NOVEMBRE', 'LOYER ÉCHÉANCE')
        for encoding in ('latin-1', 'cp1252', 'utf-8'):
            statement = self._parse(accented.encode(encoding))[1]
            self.assertEqual(statement['transactions'][-1]['payment_ref'], 'LOYER ÉCHÉANCE', encoding)

    def test_a_day_that_does_not_balance_stays_alone(self):
        """ A day whose movements do not give its new balance is not merged, so that the import names it. """
        wrong = A_DAY_1[:-1] + [balance('07', ACCOUNT_A, '021126', 3764.73)] + A_DAY_2
        first, second = self._parse('\n'.join(wrong))
        self.assertEqual(first['name'], 'CFONB 30004 00003 00012345678 2026-11-02')
        self.assertEqual(first['balance_end_real'], 3764.73)
        self.assertEqual(second['name'], 'CFONB 30004 00003 00012345678 2026-11-03')

    def test_wrong_files(self):
        """ A CFONB file that cannot be read stops with the line at fault. """
        long_line = A_DAY_1[:2] + [A_DAY_1[2] + 'XYZ'] + A_DAY_1[3:]
        cases = {
            'has 123 characters': long_line,
            'starts with': A_DAY_1[:2] + ['03' + A_DAY_1[2][2:]] + A_DAY_1[3:],
            'comes before the old balance': A_DAY_1 + A_DAY_2[1:],
            'without a movement': A_DAY_1[:1] + A_DAY_1[2:],
            'another account': A_DAY_1[:-1] + B_DAY_1[1:2] + A_DAY_1[-1:],
            'has no new balance': A_DAY_1[:-1],
            'before the new balance': A_DAY_1[:-1] + A_DAY_2,
            'the date': A_DAY_1[:1] + [A_DAY_1[1][:34] + '311126' + A_DAY_1[1][40:]] + A_DAY_1[2:],
            'cannot be read': A_DAY_1[:1] + [A_DAY_1[1][:103] + '*' + A_DAY_1[1][104:]] + A_DAY_1[2:],
        }
        for message, lines in cases.items():
            with self.assertRaisesRegex(StatementFileError, message):
                self._parse('\n'.join(lines))

    def test_other_formats(self):
        """ The other formats are left to their parsers, and theirs do not take a CFONB file. """
        self.assertIsNone(cfonb.parse(b'OFXHEADER:100\nDATA:OFXSGML\n', 'file.ofx', {}))
        self.assertIsNone(cfonb.parse(b'<?xml version="1.0"?><Document/>', 'file.xml', {}))
        self.assertIsNone(cfonb.parse(b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', 'file.qif', {}))
        self.assertIsNone(cfonb.parse(b':20:STARTUMS\n:25:NL02ABNA0123456789\n:61:2301150115C250,50NTRF\n',
                                      'file.sta', {}))
        self.assertIsNone(cfonb.parse(b'Date;Label;Amount\n01/02/2026;Coffee;-2.50\n', 'file.csv', {}))
        self.assertIsNone(cfonb.parse(b'', 'empty.txt', {}))
        data = CFONB_FILE.encode()
        for parser in (camt, ofx, mt940, qif):
            self.assertIsNone(parser.parse(data, 'releve.txt', {}), parser.__name__)


@tagged('post_install', '-at_install')
class TestCfonbImport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        eur = cls.setup_other_currency('EUR')
        xpf = cls.setup_other_currency('XPF')
        partner = cls.env.company.partner_id
        cls.journal_a = cls.company_data['default_journal_bank']
        cls.journal_a.write({
            'currency_id': eur.id,
            'bank_account_id': cls.env['res.partner.bank'].create({
                'account_number': IBAN_A, 'partner_id': partner.id}).id,
        })
        cls.journal_b = cls.env['account.journal'].create({
            'name': 'Banque Nouméa', 'type': 'bank', 'code': 'BNC', 'currency_id': xpf.id,
            'bank_account_id': cls.env['res.partner.bank'].create({
                'account_number': RIB_B, 'partner_id': partner.id}).id,
        })

    def _import(self, content, filename='releve.cfo', **values):
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'raw': content.encode('cp1252') if isinstance(content, str) else content,
        })
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_format_is_added_before_the_csv_files(self):
        """ The import wizard keeps its formats and tries CFONB before the CSV files. """
        parsers = self.env['account.statement.import']._get_parsers()
        self.assertEqual(parsers, [camt.parse, ofx.parse, mt940.parse, qif.parse, cfonb.parse, csv_file.parse])
        module = self.env['ir.module.module'].search([('name', '=', 'om_account_bank_statement_import_cfonb')])
        self.assertTrue(module.auto_install)
        self.assertEqual(set(module.dependencies_id.mapped('name')), {'om_account_bank_statement_import', 'l10n_fr'})

    def test_import_two_accounts(self):
        """ Each account goes to the journal of its IBAN or of its RIB, with its balances and its lines. """
        statements = self._import(CFONB_FILE)
        self.assertEqual(len(statements), 2)
        statement_a = statements.filtered(lambda statement: statement.journal_id == self.journal_a)
        statement_b = statements.filtered(lambda statement: statement.journal_id == self.journal_b)
        self.assertEqual((statement_a.balance_start, statement_a.balance_end_real), (1500.0, -35.35))
        self.assertEqual(str(statement_a.date), '2026-11-03')
        lines = statement_a.line_ids.sorted(lambda line: (line.date, line.amount))
        self.assertEqual(lines.mapped('amount'), [-125.43, -9.90, 2400.05, -3800.07])
        self.assertEqual(lines[2].payment_ref, 'VIR SEPA RECU FACTURE FA2026-0042')
        self.assertEqual(lines[2].partner_name, 'ACME DISTRIBUTION SA')
        self.assertTrue(statement_a.is_complete)
        self.assertEqual((statement_b.balance_start, statement_b.balance_end_real), (250000, -101))
        self.assertEqual(sorted(statement_b.line_ids.mapped('amount')), [-324601, -45500, 120000])
        self.assertTrue(statement_b.is_complete)

        # the same file again, or a later file sending a day again, brings nothing twice
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import(CFONB_FILE)
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('\n'.join(A_DAY_2), 'releve2.cfo')
        self.assertEqual(len(statement_a.line_ids), 4)

    def test_a_file_without_line_breaks(self):
        statements = self._import(CFONB_FILE.replace('\r\n', ''))
        self.assertEqual(sorted(len(statement.line_ids) for statement in statements), [3, 4])

    def test_an_unbalanced_file_is_refused(self):
        wrong = A_DAY_1 + A_DAY_2[:-1] + [balance('07', ACCOUNT_A, '031126', -35.36)]
        with self.assertRaisesRegex(UserError, r'2026-11-03 of the file releve.cfo does not balance'):
            self._import('\n'.join(wrong))
        self.assertFalse(self.env['account.bank.statement.line'].search([('journal_id', '=', self.journal_a.id),
                                                                          ('payment_ref', '=', 'CHEQUE 1234567')]))

    def test_an_unknown_account_is_refused(self):
        self.journal_b.bank_account_id = False
        with self.assertRaisesRegex(UserError, '30002 00550 0000157841Z'):
            self._import(CFONB_FILE)
        # a journal chosen in the wizard does not take a file of several accounts
        with self.assertRaisesRegex(UserError, 'several accounts'):
            self._import(CFONB_FILE, journal_id=self.journal_a.id)
        # it takes the file of one account, as for the other formats
        statement = self._import('\n'.join(B_DAY_1 + B_DAY_2), journal_id=self.journal_b.id)
        self.assertEqual(statement.journal_id, self.journal_b)
        # the account of another journal is refused in the chosen one
        with self.assertRaisesRegex(UserError, 'belongs to the journal'):
            self._import('\n'.join(A_DAY_1), journal_id=self.journal_b.id)

    def test_a_rib_is_not_matched_by_a_part_of_it(self):
        """ The RIB of the file must be the whole national account of the IBAN or of the RIB of the journal. """
        self.journal_b.bank_account_id = self.env['res.partner.bank'].create({
            'account_number': '9' + RIB_B.replace(' ', ''), 'partner_id': self.env.company.partner_id.id})
        with self.assertRaisesRegex(UserError, 'No journal was found'):
            self._import('\n'.join(B_DAY_1))

    def test_a_wrong_line_stops_the_import(self):
        lines = A_DAY_1[:2] + [A_DAY_1[2] + 'XYZ'] + A_DAY_1[3:]
        with self.assertRaisesRegex(UserError, 'cannot be imported: Line 3 of the CFONB file has 123 characters'):
            self._import('\n'.join(lines))

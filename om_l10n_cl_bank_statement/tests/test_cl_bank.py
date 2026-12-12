from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from odoo.addons.om_l10n_cl_bank_statement.parsers import banks, chile_bank, narration

DATA = 'om_l10n_cl_bank_statement/tests/data/'


def read(name):
    with file_open(DATA + name, 'rb') as file:
        return file.read()


def parse(name, data=None, filename=None):
    statements = chile_bank.parse(read(name) if data is None else data, filename or name, {})
    return statements and statements[0]


def lines(statement):
    return [(line['date'], line['amount']) for line in statement['transactions']]


@tagged('post_install', '-at_install')
class TestChileBankFiles(TransactionCase):

    def test_bice(self):
        """ Banco BICE: dates written 20261209 as numbers, newest first; the summary of the period gives the opening
        and closing balances and its totals are not transactions; DOCUMENTO is the reference; the other party of
        transfers and supplier payments read from the description. """
        statement = parse('bice_statement.xls')
        self.assertEqual((statement['om_cl_bank'], statement['account_number']), ('bice', '99-99999-9'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (5000000.0, 5559282.0))
        self.assertEqual(lines(statement), [
            (date(2026, 12, 1), 1250000.0), (date(2026, 12, 2), -345000.0), (date(2026, 12, 3), -12500.0),
            (date(2026, 12, 4), 430000.0), (date(2026, 12, 5), -850000.0), (date(2026, 12, 7), -10900.0),
            (date(2026, 12, 8), -119318.0), (date(2026, 12, 9), 217000.0)])
        self.assertTrue(statement['match_by_content'])
        received, sent, fee, supplier, social, card = statement['transactions'][:6]
        self.assertEqual((received['ref'], received['partner_name'], received['transaction_type']),
                         ('900000008', 'EMPRESA EJEMPLO UNO SPA', 'Transfer'))
        self.assertEqual((sent['partner_name'], sent['account_number']), ('PERSONA EJEMPLO DOS', '1000000001'))
        self.assertEqual((fee['transaction_type'], fee['partner_name']), ('Bank fee', None))
        self.assertEqual(supplier['partner_name'], 'EMPRESA EJEMPLO DOS')
        self.assertEqual((social['transaction_type'], social['ref']), ('Social security', '900000004'))
        self.assertEqual((card['transaction_type'], card['ref']), ('Card', '900000003'))

    def test_bice_without_its_name(self):
        """ The cartola does not name the bank: the name of the file, else the layout of its table, tells it. """
        data = read('bice_statement.xls')
        for filename in ('CartolaBICE.xls', 'cartola.xls'):
            statement = parse('bice_statement.xls', data, filename)
            self.assertEqual((statement['om_cl_bank'], statement['balance_end_real']), ('bice', 5559282.0), filename)
        self.assertEqual(banks.detect_bank('cartola.xls\nBANCO BICE'), ('bice', 'name'))
        self.assertEqual(banks.detect_bank('cartola.xls\nSWIFT BICECLRM'), ('bice', 'swift'))
        self.assertEqual(banks.detect_bank('cartola.xls\nESTADO DE CUENTA'), (None, None))

    def test_other_bank(self):
        """ Another Chilean bank: a CSV with a balance column, the account below its title, amounts written
        1.150.000 and $ 23.500. """
        statement = parse('other_bank_statement.csv')
        self.assertEqual((statement['om_cl_bank'], statement['account_number'], statement['currency_code']),
                         ('other', '00-123-45678-09', 'CLP'))
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (1000000.0, 1120510.0))
        self.assertEqual(lines(statement), [
            (date(2026, 12, 5), 150000.0), (date(2026, 12, 6), -5990.0), (date(2026, 12, 9), -23500.0)])
        self.assertEqual(statement['transactions'][0]['partner_name'], 'COMERCIAL ANDES LIMITADA')
        self.assertIsNone(statement['transactions'][1]['ref'])
        self.assertEqual(chile_bank.number('1.250.000'), 1250000.0)
        self.assertEqual(chile_bank.number('1.250.000,50'), 1250000.5)
        self.assertEqual(chile_bank.number('1,250,000.50'), 1250000.5)

    def test_wrong_files(self):
        """ A summary whose totals or balances do not agree with the lines refuses the file with the reason. """
        content = read('other_bank_statement.csv').decode()
        with self.assertRaisesRegex(StatementFileError, 'balance'):
            parse('other_bank_statement.csv', content.replace(';5.990;', ';6.990;').encode())
        reader = chile_bank.ChileReader()
        rows = reader._read_tables(read('bice_statement.xls'), 'bice_statement.xls')[0]
        layout = reader._find_layout(rows, 'bice_statement.xls')
        changed = [list(row) for row in rows]
        changed[23][4] = 1337719.0
        with self.assertRaisesRegex(StatementFileError, 'TOTAL CARGOS'):
            reader._statement(changed, layout)
        changed = [list(row) for row in rows]
        changed[25][5] = 5559283.0
        with self.assertRaisesRegex(StatementFileError, 'closing balance'):
            reader._statement(changed, layout)

    def test_other_formats(self):
        """ The files of the other formats, a table of another country and a table without a Chilean sign are left
        to the other parsers; ours are not taken by theirs. """
        for data in (b'OFXHEADER:100\nDATA:OFXSGML\n', b'<?xml version="1.0"?><Document/>',
                     b'!Type:Bank\nD01/15/2023\nT250.50\n^\n', b'', b'%PDF-1.4',
                     b'Date,Description,Debit,Credit,Balance\n01/11/2026,Transfer,100.00,,900.00\n',
                     'Fecha;Descripción;Cargos;Abonos;Saldo\n01/11/2026;Transferencia;100;;900\n'.encode()):
            self.assertIsNone(chile_bank.parse(data, 'file.csv', {}), data)
        table = 'Fecha;Descripción;Cargos;Abonos;Saldo\n01/11/2026;Transferencia;100;;900\n'.encode()
        statement = parse('file.csv', b'Empresa Ejemplo SpA;RUT 76.123.456-7\n' + table)
        self.assertEqual((statement['om_cl_bank'], statement['balance_start']), ('other', 1000.0))
        for name in ('bice_statement.xls', 'other_bank_statement.csv'):
            for parser in (camt, ofx, mt940, qif):
                self.assertIsNone(parser.parse(read(name), name, {}), (name, parser.__name__))

    def test_narrations(self):
        cases = [
            ('Abono por transferencia de EMPRESA EJEMPLO UNO SPA desde Banco Ejemplo el 09/12/2026',
             ('Transfer', 'EMPRESA EJEMPLO UNO SPA', None, None)),
            ('Transferencia a terceros vía Internet a cuenta 1000000000 Banco Ejemplo, PERSONA EJEMPLO, el '
             '08/12/2026', ('Transfer', 'PERSONA EJEMPLO', None, '1000000000')),
            ('Abono por Pago Proveedores vía CCA, originador EMPRESA EJEMPLO DOS',
             ('Supplier payment', 'EMPRESA EJEMPLO DOS', None, None)),
            ('Cargo por Pago Tarjeta VISA Nro. XXXX XXXX XXXX 0001.', ('Card', None, None, None)),
            ('Pago Previsional Nro 900000004, vía INTERNET el 05/12/2026',
             ('Social security', None, '900000004', None)),
            ('Comisión por Transferencia vía Internet el 03/12/2026', ('Bank fee', None, None, None)),
            ('Traspaso a: COMERCIAL ANDES LIMITADA', ('Transfer', 'COMERCIAL ANDES LIMITADA', None, None)),
            # never a name of one word, nor one made of the words of the bank
            ('Transferencia de JUAN', ('Transfer', None, None, None)),
            ('Transferencia a cuenta propia', ('Transfer', None, None, None)),
        ]
        for text, (channel, partner, ref, account) in cases:
            values = narration.parse(text)
            self.assertEqual((values['channel'], values['partner_name'], values['ref'], values['iban']),
                             (channel, partner, ref, account), text)
        self.assertEqual(narration.parse('Saldo disponible'), {})


@tagged('post_install', '-at_install')
class TestChileBankImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.bice = cls.company_data['default_journal_bank']
        cls.bice.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': '99-99999-9', 'partner_id': cls.env.company.partner_id.id,
        })

    def _import(self, name, **values):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': read(name)})
        wizard = self.env['account.statement.import'].create({
            'attachment_ids': [Command.set(attachment.ids)], **values,
        })
        return self.env['account.bank.statement'].search(wizard.action_import()['domain'])

    def test_the_module(self):
        """ The formats of the wizard are not changed: the Chilean files are read before them without a map. """
        Wizard = self.env['account.statement.import']
        self.assertEqual(Wizard._get_parsers()[-1], csv_file.parse)
        self.assertTrue(any(isinstance(reader, chile_bank.ChileReader) for reader in Wizard._om_bank_table_readers()))
        module = self.env['ir.module.module'].search([('name', '=', 'om_l10n_cl_bank_statement')])
        self.assertTrue(module.auto_install)

    def test_import_bice(self):
        """ The account finds its journal; balances and lines are set; a second import brings nothing. """
        statement = self._import('bice_statement.xls')
        self.assertEqual(statement.journal_id, self.bice)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (5000000.0, 5559282.0))
        self.assertTrue(statement.is_complete)
        self.assertEqual(len(statement.line_ids), 8)
        self.assertEqual(sum(statement.line_ids.mapped('amount')), 559282.0)
        received = statement.line_ids.filtered(lambda line: line.amount == 1250000.0)
        self.assertEqual(received.partner_name, 'EMPRESA EJEMPLO UNO SPA')
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._import('bice_statement.xls')

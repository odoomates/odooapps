from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError
from odoo.addons.om_l10n_hu_bank_statement.parsers import hungarian_bank

ACCOUNT = '117730161111101800000000'
MODIFIED = f'''1;{ACCOUNT};20261102;20261102;J;1270000,00;HUF;3270000,00;107000241234567851100005;Vevő Kft.;'''\
    f'''INV/2026/0001;;;Átutalás;R1
2;{ACCOUNT};20261102;20261103;T;54500,50;HUF;3215499,50;;;Bérleti díj;november;;Átutalás;R2
'''


def cib(*items, opening='10000000', closing='10950050', count=None):
    lines = [';'.join(['10700024', '12345678-51100005', '26', '20261109', 'HUF', opening, '000', '000', closing,
                       'Teszt Kft.',
                       *[''] * 7, str(len(items) if count is None else count), ''])]
    for amount, memo, partner in items:
        row = [''] * 34
        row[0:4] = ['10700024', '12345678-51100005', '26', '20261109']
        row[10], row[13] = amount, '20261109'
        row[16:22] = [memo[index:index + 27] for index in range(0, 162, 27)]
        row[29], row[32] = partner, 'HU42117730161111101800000000'
        lines.append(';'.join(row))
    return '\r\n'.join(lines).encode('cp1250')


def fixed(credit, debit, count, *items):
    lines = ['01' + ACCOUNT + '20261102' + '211' + 'HUF' + '0' * 248]
    for side, amount, balance, memo in items:
        lines.append(('02' + ACCOUNT + side + '%015.2f' % amount + 'HUF' + '20261102' * 2 + '%015.2f' % balance
                      + ' ' * 24 + 'Partner'.ljust(32) + memo.ljust(96) + 'Átutalás'.ljust(36)).ljust(288))
    lines.append('03%015.2f%015.2f%07d' % (credit, debit, count) + '0' * 249)
    return '\r\n'.join(lines).encode('cp1250')


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuBank(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data['default_journal_bank']
        cls.journal.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': 'HU42 1177 3016 1111 1018 0000 0000', 'partner_id': cls.env.company.partner_id.id})

    def load(self, data, name='statement.csv'):
        attachment = self.env['ir.attachment'].create({'name': name, 'raw': data})
        wizard = self.env['account.statement.import'].create({'attachment_ids': [Command.set(attachment.ids)]})
        wizard.action_import()
        return self.env['account.bank.statement'].search([('journal_id', '=', self.journal.id)])

    def test_import_by_account_number(self):
        statement = self.load(MODIFIED.encode('cp1250'))
        self.assertEqual((statement.balance_start, statement.balance_end_real), (2000000.0, 3215499.5))
        lines = statement.line_ids.sorted('amount')
        self.assertEqual(lines.mapped('amount'), [-54500.5, 1270000.0])
        self.assertEqual(lines.mapped('payment_ref'), ['Bérleti díj november', 'INV/2026/0001'])
        self.assertEqual(lines[1].partner_name, 'Vevő Kft.')
        # the same file again brings nothing
        with self.assertRaises(UserError):
            self.load(MODIFIED.encode('cp1250'))
        self.assertEqual(len(self.env['account.bank.statement.line'].search([('journal_id', '=', self.journal.id)])), 2)

    def test_otp_layouts(self):
        traditional = '%s;T;1500,00;HUF;20261102;20261102;0,00;;;Díj;;;Jutalék;' % ACCOUNT
        statement = hungarian_bank.parse(traditional.encode(), 'a.txt')[0]
        self.assertEqual((statement['transactions'][0]['amount'], statement['balance_start']), (-1500.0, None))
        dos = '\n'.join(('20261102;20261102;T;-1500;HUF;8500;{0};;;Díj;;;Jutalék;',
                         '20261102;20261102;J;700;HUF;9200;{0};;;Kamat;;;Kamat;')).format(ACCOUNT)
        statement = hungarian_bank.parse(dos.encode(), 'a.txt')[0]
        self.assertEqual([line['amount'] for line in statement['transactions']], [-1500.0, 700.0])
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (10000.0, 9200.0))
        with self.assertRaises(StatementFileError):
            hungarian_bank.parse(dos.replace('HUF', 'EUR').encode(), 'a.txt')

    def test_otp_last_transaction_first(self):
        data = '\n'.join(reversed(MODIFIED.strip().split('\n'))).encode('cp1250')
        statement = hungarian_bank.parse(data, 'a.txt')[0]
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (2000000.0, 3215499.5))
        self.assertEqual(statement['transactions'][0]['amount'], 1270000.0)

    def test_otp_missing_transaction(self):
        with self.assertRaises(StatementFileError):
            hungarian_bank.parse(MODIFIED.replace('3215499,50', '3000000,00').encode('cp1250'), 'a.txt')

    def test_otp_fixed_length(self):
        items = (('J', 1000.0, 5000.0, 'Befizetés'), ('T', 300.5, 4699.5, 'Díj'))
        statement = hungarian_bank.parse(fixed(1000.0, 300.5, 2, *items), 'a.txt')[0]
        self.assertEqual((statement['name'], statement['balance_start'], statement['balance_end_real']),
                         ('211/2026', 4000.0, 4699.5))
        self.assertEqual(statement['transactions'][1]['payment_ref'], 'Díj')
        with self.assertRaises(StatementFileError):
            hungarian_bank.parse(fixed(1000.0, 300.5, 3, *items), 'a.txt')

    def test_cib(self):
        long_memo = 'Számla 2026/15 kiegyenlítése a november havi szállításért'
        items = (('1000050', long_memo, 'Vevő Kft.'), ('50000-', 'Díj', ''))
        statement = hungarian_bank.parse(cib(*items), '10700024_SAPKIV.KIV')[0]
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (100000.0, 109500.5))
        self.assertEqual([line['amount'] for line in statement['transactions']], [10000.5, -500.0])
        self.assertEqual(statement['transactions'][0]['payment_ref'], long_memo)
        self.assertEqual((statement['date'], statement['hu_account']), (date(2026, 11, 9), '107000241234567851100005'))
        with self.assertRaises(StatementFileError):
            hungarian_bank.parse(cib(*items, closing='10950051'), 'a.txt')

    def test_other_files_are_left(self):
        for data in (b'', b'Date;Label;Amount\n2026-11-02;Test;12.5', b':20:STARTUMS\n:25:123'):
            self.assertIsNone(hungarian_bank.parse(data, 'a.txt'))

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

HEADER = ("JournalCode|JournalLib|EcritureNum|EcritureDate|CompteNum|CompteLib|CompAuxNum|CompAuxLib|PieceRef|"
          "PieceDate|EcritureLib|Debit|Credit|EcritureLet|DateLet|ValidDate|Montantdevise|Idevise")


def fec_line(journal, number, account, aux, debit, credit, letter='', amount_currency='', currency=''):
    return '|'.join([journal, 'Journal ' + journal, number, '20250110', account, 'Account ' + account, aux,
                     aux and 'Customer ' + aux, 'P-' + number, '20250110', 'Line ' + number, debit, credit, letter,
                     '', '20250110', amount_currency, currency])


@tagged('post_install', '-at_install')
class TestFecImport(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('fr')
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.setup_other_currency('USD', rates=[('2025-01-01', 1.25)])

    def _import(self, content, file_name='test.txt', **options):
        wizard = self.env['fec.import.wizard'].create({
            'company_id': self.env.company.id,
            'file_data': BinaryBytes(content if isinstance(content, bytes) else content.encode()),
            'file_name': file_name,
            'dry_run': False,
            'post_moves': True,
            'auto_create_accounts': True,
            'auto_create_journals': True,
            'auto_create_partners': True,
            **options,
        })
        wizard.action_import()
        return wizard

    def _moves(self, numbers):
        return self.env['account.move'].search([
            ('company_id', '=', self.env.company.id), ('fec_source_entry_num', 'in', numbers)])

    def test_sample_file(self):
        """ The sample FEC imports once, with its lettering, and a conflicting file changes nothing. """
        with file_open('om_l10n_fr_fec/tests/samples/fec_test_utf8.txt', 'rb') as sample:
            content = sample.read()
        self._import(content)
        moves = self._moves(['VT0001', 'BQ0001', 'AC0001', 'BQ0002'])
        self.assertEqual(len(moves), 4)
        self.assertEqual(set(moves.mapped('state')), {'posted'})
        self.assertEqual(len(moves.line_ids), 10)
        self.assertEqual(sum(moves.line_ids.mapped('debit')), 3600)
        self.assertEqual(sum(moves.line_ids.mapped('credit')), 3600)
        lettered = moves.line_ids.filtered('full_reconcile_id')
        self.assertEqual(len(lettered), 4)
        self.assertEqual(len(lettered.full_reconcile_id), 2)
        self.assertFalse(any(lettered.mapped('amount_residual')))

        wizard = self._import(content)
        self.assertIn('Entries skipped (already imported): 4', wizard.result)
        self.assertEqual(len(self._moves(['VT0001', 'BQ0001', 'AC0001', 'BQ0002'])), 4)

        with file_open('om_l10n_fr_fec/tests/samples/fec_test_conflit_sha256.txt', 'rb') as sample:
            conflict = sample.read()
        with self.assertRaises(UserError):
            self._import(conflict)
        self.assertFalse(self._moves(['VT9999']))

    def test_foreign_currency_amounts(self):
        """ Montantdevise keeps the company amounts of the file and takes the sign of the line. """
        content = '\n'.join([
            HEADER,
            # unsigned foreign amount on the credit line
            fec_line('OD', 'C1', '512100', '', '80,00', '0,00', amount_currency='100,00', currency='USD'),
            fec_line('OD', 'C1', '467000', '', '0,00', '80,00', amount_currency='100,00', currency='USD'),
            # signed foreign amounts at another rate than the one of the day
            fec_line('OD', 'C2', '512100', '', '0,00', '45,00', amount_currency='-50,00', currency='USD'),
            fec_line('OD', 'C2', '467000', '', '45,00', '0,00', amount_currency='50,00', currency='USD'),
            # the company currency written in Idevise, unsigned
            fec_line('OD', 'C3', '512000', '', '0,00', '30,00', amount_currency='30,00', currency='EUR'),
            fec_line('OD', 'C3', '467000', '', '30,00', '0,00', amount_currency='30,00', currency='EUR'),
            # an exchange difference line, as Odoo writes it: the currency without a foreign amount
            fec_line('OD', 'C4', '512100', '', '0,00', '10,00', currency='USD'),
            fec_line('OD', 'C4', '666000', '', '10,00', '0,00'),
        ]) + '\n'
        self._import(content)
        lines = self._moves(['C1', 'C2', 'C3', 'C4']).line_ids
        values = sorted(
            (line.move_id.fec_source_entry_num, line.balance, line.amount_currency, line.currency_id.name)
            for line in lines
        )
        self.assertEqual(values, [
            ('C1', -80.0, -100.0, 'USD'), ('C1', 80.0, 100.0, 'USD'),
            ('C2', -45.0, -50.0, 'USD'), ('C2', 45.0, 50.0, 'USD'),
            ('C3', -30.0, -30.0, 'EUR'), ('C3', 30.0, 30.0, 'EUR'),
            ('C4', -10.0, 0.0, 'USD'), ('C4', 10.0, 10.0, 'EUR'),
        ])

    def test_letters_per_auxiliary_account(self):
        """ The same letter used for two customers of the same account reconciles each customer apart. """
        content = '\n'.join([
            HEADER,
            fec_line('VT', 'V1', '411000', 'C001', '10,00', '0,00', letter='A'),
            fec_line('VT', 'V1', '411000', 'C002', '20,00', '0,00', letter='A'),
            fec_line('VT', 'V1', '706000', '', '0,00', '30,00'),
            fec_line('BQ', 'B1', '512000', '', '25,00', '0,00'),
            fec_line('BQ', 'B1', '411000', 'C001', '0,00', '10,00', letter='A'),
            fec_line('BQ', 'B1', '411000', 'C002', '0,00', '15,00', letter='A'),
        ]) + '\n'
        self._import(content)
        receivable = self._moves(['V1', 'B1']).line_ids.filtered(lambda line: line.account_id.code == '411000')
        first = receivable.filtered(lambda line: line.partner_id.ref == 'C001')
        second = receivable.filtered(lambda line: line.partner_id.ref == 'C002')
        self.assertTrue(first.full_reconcile_id)
        self.assertEqual(len(first.full_reconcile_id.reconciled_line_ids), 2)
        self.assertFalse(second.full_reconcile_id)
        self.assertEqual(sorted(second.mapped('amount_residual')), [0.0, 5.0])
        self.assertEqual(second.matched_debit_ids.debit_move_id.partner_id.ref, 'C002')

    def test_letter_across_batches(self):
        """ The lines of a letter are reconciled together even when their entries are created in different
        batches. """
        lines = [HEADER]
        lines += [fec_line('VT', 'V0', '411000', 'C001', '300,00', '0,00', letter='Z'),
                  fec_line('VT', 'V0', '706000', '', '0,00', '300,00')]
        for number, amount in (('B1', '100,00'), ('B2', '200,00')):
            lines += [fec_line('BQ', number, '512000', '', amount, '0,00'),
                      fec_line('BQ', number, '411000', 'C001', '0,00', amount, letter='Z')]
            if number == 'B1':
                # fill the first batch, so that B2 is created in the next one
                for index in range(100):
                    lines += [fec_line('OD', 'O%03d' % index, '606000', '', '1,00', '0,00'),
                              fec_line('OD', 'O%03d' % index, '512000', '', '0,00', '1,00')]
        self._import('\n'.join(lines) + '\n')
        receivable = self._moves(['V0', 'B1', 'B2']).line_ids.filtered(lambda line: line.account_id.code == '411000')
        self.assertEqual(len(receivable), 3)
        self.assertEqual(len(receivable.full_reconcile_id), 1)
        self.assertFalse(any(receivable.mapped('amount_residual')))

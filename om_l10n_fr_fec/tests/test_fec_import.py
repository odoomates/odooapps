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

    def test_homonymous_partners_distinct_references(self):
        """ Homonymous partners with distinct references are imported separately. """
        name = 'FEC Homonymous Customer'
        refs = ['FEC-H001', 'FEC-H002']
        Partner = self.env['res.partner']
        domain = [('ref', 'in', refs)]

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'H1', '411000', refs[0], '10,00', '0,00').replace(
                'Customer ' + refs[0], name),
            fec_line('VT', 'H1', '706000', '', '0,00', '10,00'),
            fec_line('VT', 'H2', '411000', refs[1], '20,00', '0,00').replace(
                'Customer ' + refs[1], name),
            fec_line('VT', 'H2', '706000', '', '0,00', '20,00'),
            fec_line('VT', 'H3', '411000', refs[0], '30,00', '0,00').replace(
                'Customer ' + refs[0], name),
            fec_line('VT', 'H3', '706000', '', '0,00', '30,00'),
        ]) + '\n'

        # Simulation must not create partners or accounting entries.
        self.assertFalse(Partner.search(domain))
        wizard = self._import(content, dry_run=True)
        self.assertIn('Blocking errors: 0', wizard.result)
        self.assertFalse(Partner.search(domain))
        self.assertFalse(self._moves(['H1', 'H2', 'H3']))

        # Import must create two distinct partners.
        self._import(content)
        partners = Partner.search(domain)
        self.assertEqual(len(partners), 2)
        self.assertEqual(set(partners.mapped('ref')), set(refs))
        self.assertEqual(set(partners.mapped('name')), {name})

        first = partners.filtered(lambda partner: partner.ref == refs[0])
        second = partners.filtered(lambda partner: partner.ref == refs[1])
        self.assertNotEqual(first, second)

        # Each accounting entry must use the correct partner.
        for number, partner in [('H1', first), ('H2', second), ('H3', first)]:
            move = self._moves([number])
            self.assertEqual(len(move), 1)
            receivable = move.line_ids.filtered(
                lambda line: line.account_id.code == '411000')
            self.assertEqual(len(receivable), 1)
            self.assertEqual(receivable.partner_id, partner)

        # Reimporting must not create duplicate partners or entries.
        self._import(content)
        self.assertEqual(Partner.search_count(domain), 2)
        self.assertEqual(len(self._moves(['H1', 'H2', 'H3'])), 3)

    def test_existing_homonymous_partner_distinct_reference(self):
        """ An existing homonym with another reference must not prevent import. """
        name = 'FEC Existing Homonym'
        Partner = self.env['res.partner']

        existing = Partner.create({
            'name': name,
            'ref': 'FEC-EX001',
            'company_id': self.env.company.id,
        })

        new_ref = 'FEC-EX002'
        domain = [('ref', '=', new_ref)]

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'EH1', '411000', new_ref, '50,00', '0,00').replace(
                'Customer ' + new_ref, name),
            fec_line('VT', 'EH1', '706000', '', '0,00', '50,00'),
        ]) + '\n'

        # Simulation must accept the new reference without creating a partner.
        wizard = self._import(content, dry_run=True)
        self.assertIn('Blocking errors: 0', wizard.result)
        self.assertFalse(Partner.search(domain))
        self.assertFalse(self._moves(['EH1']))

        # Import must create a separate partner.
        self._import(content)
        new_partner = Partner.search(domain)
        self.assertEqual(len(new_partner), 1)
        self.assertNotEqual(new_partner, existing)
        self.assertEqual(new_partner.name, name)

        # The existing partner must remain unchanged.
        self.assertEqual(existing.ref, 'FEC-EX001')
        self.assertEqual(existing.name, name)

        # The accounting entry must use the new partner.
        receivable = self._moves(['EH1']).line_ids.filtered(
            lambda line: line.account_id.code == '411000')
        self.assertEqual(len(receivable), 1)
        self.assertEqual(receivable.partner_id, new_partner)

    def test_conflicting_names_for_same_partner_reference(self):
        """ Different names for the same partner reference must block import. """
        ref = 'FEC-CF001'
        Partner = self.env['res.partner']
        domain = [('ref', '=', ref)]

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'CF1', '411000', ref, '10,00', '0,00').replace(
                'Customer ' + ref, 'FEC Customer One'),
            fec_line('VT', 'CF1', '706000', '', '0,00', '10,00'),
            fec_line('VT', 'CF2', '411000', ref, '20,00', '0,00').replace(
                'Customer ' + ref, 'FEC Customer Two'),
            fec_line('VT', 'CF2', '706000', '', '0,00', '20,00'),
        ]) + '\n'

        # Conflicting names must block the import.
        with self.assertRaisesRegex(UserError, "Conflicting names for the same FEC partner reference"):
            self._import(content)

        # No partner or accounting entry must be created.
        self.assertFalse(Partner.search(domain))
        self.assertFalse(self._moves(['CF1', 'CF2']))

    def test_duplicate_existing_partner_reference(self):
        """ Multiple existing partners with the same reference must block import. """
        ref = 'FEC-DUP001'
        Partner = self.env['res.partner']
        domain = [('ref', '=', ref)]

        first = Partner.create({
            'name': 'FEC Duplicate Customer',
            'ref': ref,
            'company_id': self.env.company.id,
        })
        second = Partner.create({
            'name': 'FEC Duplicate Customer',
            'ref': ref,
            'company_id': self.env.company.id,
        })

        self.assertNotEqual(first, second)
        self.assertEqual(Partner.search_count(domain), 2)

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'DP1', '411000', ref, '50,00', '0,00').replace(
                'Customer ' + ref, 'FEC Duplicate Customer'),
            fec_line('VT', 'DP1', '706000', '', '0,00', '50,00'),
        ]) + '\n'

        # An ambiguous existing reference must block import.
        with self.assertRaisesRegex(UserError, "Multiple partners have the same reference"):
            self._import(content)

        # Existing partners must remain unchanged.
        self.assertEqual(Partner.search(domain), first | second)
        self.assertEqual(first.ref, ref)
        self.assertEqual(second.ref, ref)
        self.assertFalse(self._moves(['DP1']))

    def test_existing_homonymous_partner_without_reference(self):
        """ An existing homonym without a reference must block automatic import. """
        name = 'FEC Unreferenced Customer'
        ref = 'FEC-NR001'
        Partner = self.env['res.partner']

        existing = Partner.create({
            'name': name,
            'ref': False,
            'company_id': self.env.company.id,
        })

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'NR1', '411000', ref, '50,00', '0,00').replace(
                'Customer ' + ref, name),
            fec_line('VT', 'NR1', '706000', '', '0,00', '50,00'),
        ]) + '\n'

        # An existing homonym without a reference must block import.
        with self.assertRaisesRegex(UserError, "Partner name already exists without a matching reference"):
            self._import(content)

        # The existing partner must remain unchanged.
        self.assertFalse(existing.ref)
        self.assertEqual(existing.name, name)

        # No new partner or accounting entry must be created.
        self.assertFalse(Partner.search([('ref', '=', ref)]))
        self.assertFalse(self._moves(['NR1']))

    def test_archived_partner_reference(self):
        """ An archived partner matching the reference must block import. """
        name = 'FEC Archived Customer'
        ref = 'FEC-AR001'
        Partner = self.env['res.partner'].with_context(active_test=False)
        domain = [('ref', '=', ref)]

        archived = Partner.create({
            'name': name,
            'ref': ref,
            'company_id': self.env.company.id,
            'active': False,
        })

        content = '\n'.join([
            HEADER,
            fec_line('VT', 'AR1', '411000', ref, '50,00', '0,00').replace(
                'Customer ' + ref, name),
            fec_line('VT', 'AR1', '706000', '', '0,00', '50,00'),
        ]) + '\n'

        # An archived partner must block automatic import.
        with self.assertRaisesRegex(UserError, "Matching partner is archived"):
            self._import(content)

        # The archived partner must remain unchanged.
        self.assertFalse(archived.active)
        self.assertEqual(archived.ref, ref)
        self.assertEqual(archived.name, name)

        # No duplicate partner or accounting entry must be created.
        self.assertEqual(Partner.search(domain), archived)
        self.assertFalse(self._moves(['AR1']))

    def _ambiguity_content(self, refs=('FEC-B001',), name='FEC Ambiguous Customer'):
        lines = [HEADER]
        for index, ref in enumerate(refs):
            number = 'AMB%d' % index
            lines.extend([
                fec_line('VT', number, '411000', ref, '10,00', '0,00').replace('Customer ' + ref, name),
                fec_line('VT', number, '706000', '', '0,00', '10,00'),
            ])
        return '\n'.join(lines) + '\n'

    def _ambiguity_partner(self):
        return self.env['res.partner'].create({
            'name': 'FEC Ambiguous Customer', 'company_id': self.env.company.id,
        })

    def _finish_ambiguity(self, wizard):
        wizard.dry_run = False
        wizard.action_import()

    def test_ambiguity_simulation(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(('FEC-B001', 'FEC-B001')), dry_run=True)
        line = wizard.ambiguity_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.aux_num, 'FEC-B001')
        self.assertEqual(line.line_count, 2)
        self.assertEqual(line.candidate_ids, partner)
        self.assertEqual(line.decision, 'pending')
        self.assertFalse(partner.ref)
        self.assertFalse(self._moves(['AMB0', 'AMB1']))

    def test_ambiguity_reuse(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        self.assertFalse(partner.ref)
        self._finish_ambiguity(wizard)
        self.assertEqual(partner.ref, 'FEC-B001')
        self.assertEqual(self._moves(['AMB0']).line_ids.filtered(
            lambda line: line.account_id.code == '411000').partner_id, partner)

    def test_ambiguity_create(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.decision = 'create'
        self._finish_ambiguity(wizard)
        created = self.env['res.partner'].search([('ref', '=', 'FEC-B001')])
        self.assertEqual(len(created), 1)
        self.assertNotEqual(created, partner)
        self.assertFalse(partner.ref)
        self.assertEqual(self._moves(['AMB0']).line_ids.filtered(
            lambda line: line.account_id.code == '411000').partner_id, created)

    def test_ambiguity_multiple_candidates(self):
        partners = self._ambiguity_partner() | self._ambiguity_partner() | self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        self.assertEqual(wizard.ambiguity_ids.candidate_ids, partners)
        chosen = partners[-1]
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': chosen.id})
        self._finish_ambiguity(wizard)
        self.assertEqual(chosen.ref, 'FEC-B001')
        self.assertFalse(any((partners - chosen).mapped('ref')))

    def test_ambiguity_pending(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        with self.assertRaisesRegex(UserError, 'Partner name already exists without a matching reference'):
            self._finish_ambiguity(wizard)
        self.assertFalse(partner.ref)
        self.assertFalse(self._moves(['AMB0']))

    def test_ambiguity_duplicate_assignment(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(('FEC-B001', 'FEC-B002')), dry_run=True)
        self.assertEqual(len(wizard.ambiguity_ids), 2)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        with self.assertRaisesRegex(UserError, 'A partner cannot be assigned to multiple FEC references'):
            self._finish_ambiguity(wizard)
        self.assertFalse(partner.ref)
        self.assertFalse(self._moves(['AMB0', 'AMB1']))

    def test_ambiguity_preserve_decision(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        wizard.action_import()
        self.assertEqual(wizard.ambiguity_ids.decision, 'reuse')
        self.assertEqual(wizard.ambiguity_ids.partner_id, partner)
        self.assertIn('Blocking errors: 0', wizard.result)
        self.assertFalse(partner.ref)

    def test_ambiguity_changed_candidates(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        other = self._ambiguity_partner()
        with self.assertRaises(UserError):
            self._finish_ambiguity(wizard)
        wizard.dry_run = True
        wizard.action_import()
        self.assertEqual(wizard.ambiguity_ids.decision, 'pending')
        self.assertEqual(wizard.ambiguity_ids.candidate_ids, partner | other)
        self.assertFalse(partner.ref)
        self.assertFalse(self._moves(['AMB0']))

    def test_ambiguity_changed_file(self):
        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        wizard.file_data = BinaryBytes(self._ambiguity_content(('FEC-B002',)).encode())
        self.assertFalse(wizard.ambiguity_ids)
        wizard.action_import()
        self.assertEqual(wizard.ambiguity_ids.aux_num, 'FEC-B002')
        self.assertEqual(wizard.ambiguity_ids.decision, 'pending')
        self.assertFalse(partner.ref)

    def test_ambiguity_transaction_rollback(self):
        from unittest.mock import patch

        partner = self._ambiguity_partner()
        wizard = self._import(self._ambiguity_content(), dry_run=True)
        wizard.ambiguity_ids.write({'decision': 'reuse', 'partner_id': partner.id})
        wizard.dry_run = False
        def fail_create(*args, **kwargs):
            self.assertEqual(partner.ref, 'FEC-B001')
            raise UserError(self.env._('FEC forced failure'))
        with self.assertRaisesRegex(UserError, 'FEC forced failure'), self.env.cr.savepoint():
            with patch.object(type(self.env['account.move']), 'create', fail_create):
                wizard.action_import()
        self.assertFalse(partner.ref)
        self.assertFalse(self._moves(['AMB0']))

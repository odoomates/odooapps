from datetime import date
from unittest.mock import patch
from uuid import uuid4

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


@tagged('post_install', '-at_install')
class TestFecSecurity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other = cls.env['res.company'].create({'name': 'FEC security other'})
        groups = [cls.env.ref('base.group_user').id,
                  cls.env.ref('account.group_account_user').id]
        cls.users = cls.env['res.users'].with_context(no_reset_password=True).create([
            {'name': 'FEC security ' + suffix, 'login': 'fec-security-' + uuid4().hex,
             'company_id': cls.company.id,
             'company_ids': [Command.set([cls.company.id, cls.other.id])],
             'group_ids': [Command.set(groups)]} for suffix in ('A', 'B')])

    def _model(self, name):
        model = self.env[name].with_user(self.users[0]).with_context(
            allowed_company_ids=[self.company.id, self.other.id])
        self.assertFalse(model.env.su)
        self.assertFalse(model.env.user.has_group('base.group_system'))
        return model

    def _export(self, **extra):
        vals = dict(company_id=self.company.id, date_from=date(2024, 1, 1),
                    date_to=date(2024, 12, 31), test_file=True,
                    export_type='official', fec_encoding='utf-8')
        vals.update(extra)
        return self._model('l10n_fr.fec.export.wizard').create(vals)

    def _ownership(self, wizard, field, action):
        other = wizard.with_user(self.users[1])
        self.assertFalse(other.env.su)
        self.assertEqual(wizard.create_uid, self.users[0])
        self.assertTrue(wizard.has_access('read'))
        self.assertTrue(wizard.has_access('write'))
        self.assertFalse(wizard.has_access('unlink'))
        self.assertFalse(other.has_access('read'))
        self.assertFalse(other.has_access('write'))
        self.assertFalse(other.search([('id', '=', wizard.id)]))
        with self.assertRaises(AccessError):
            other.read([field])
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            other.write({field: False})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            getattr(other, action)()

    def test_export_owner(self):
        wizard = self._export()
        self._ownership(wizard, 'fec_file', 'generate_fec')
        with self.assertRaises(AccessError):
            wizard.with_user(self.users[1]).create_fec_report_action()

    def test_import_owner(self):
        wizard = self._model('fec.import.wizard').create({
            'company_id': self.company.id, 'file_name': 'security.txt',
            'file_data': BinaryBytes(b'FEC security fixture'), 'dry_run': True})
        self._ownership(wizard, 'file_data', 'action_import')

    def test_validator_owner(self):
        wizard = self._model('fec.validator.wizard').create({
            'file_name': 'security.txt', 'file_data': BinaryBytes(b'FEC security fixture')})
        self._ownership(wizard, 'file_data', 'action_validate')

    def test_foreign_journal_hidden(self):
        journal = self.env['account.journal'].with_company(self.other).create({
            'name': 'FEC security journal', 'code': 'FSEC', 'type': 'general',
            'company_id': self.other.id})
        wizard = self._export(excluded_journal_ids=[Command.set(journal.ids)])
        initial = self.company.fiscalyear_lock_date
        with patch.object(type(wizard), '_get_fec_stream', side_effect=AssertionError('Unexpected export')):
            for companies in ([self.company.id, self.other.id], [self.company.id]):
                with self.assertRaises(UserError):
                    wizard.with_context(allowed_company_ids=companies).generate_fec()
        self.assertFalse(wizard.fec_file)
        self.assertEqual(self.company.fiscalyear_lock_date, initial)

    def _revocation(self, wizard, field):
        user = self.users[0]
        company = self.company.id
        other = self.other.id
        inactive = wizard.with_context(allowed_company_ids=[other])
        self.assertTrue(inactive.read([field]))
        with self.assertRaises(UserError):
            wizard.write({'company_id': other})
        user.write({'company_id': other, 'company_ids': [Command.set([other])]})
        self.env.invalidate_all()
        revoked = wizard.with_context(allowed_company_ids=[other])
        self.assertFalse(revoked.search([('id', '=', wizard.id)]))
        with self.assertRaises(AccessError):
            revoked.read([field])
        with self.assertRaises(AccessError):
            revoked.write({'company_id': other})
        user.write({'company_id': company, 'company_ids': [Command.set([company, other])]})
        self.env.invalidate_all()
        self.assertTrue(wizard.read([field]))

    def test_export_revocation(self):
        wizard = self._export()
        wizard.write({'fec_file': BinaryBytes(b'FEC confidential fixture')})
        self._revocation(wizard, 'fec_file')

    def test_import_revocation(self):
        wizard = self._model('fec.import.wizard').create({
            'company_id': self.company.id, 'file_name': 'security.txt',
            'file_data': BinaryBytes(b'FEC confidential fixture'), 'dry_run': True})
        self._revocation(wizard, 'file_data')

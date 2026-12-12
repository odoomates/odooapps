from datetime import date
from unittest.mock import patch
from uuid import uuid4

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger
from odoo.tools.binary import BinaryBytes


@tagged('post_install', '-at_install')
class TestFecTransaction(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'FEC HTTP transaction'})
        cls.other = cls.env['res.company'].create({'name': 'FEC HTTP other'})
        cls.login = 'fec-http-' + uuid4().hex
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': cls.login, 'login': cls.login, 'password': cls.login,
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id, cls.other.id])],
            'group_ids': [Command.set([cls.env.ref('base.group_user').id,
                                      cls.env.ref('account.group_account_user').id])],
        })

    def setUp(self):
        super().setUp()
        self.authenticate(self.login, self.login)

    def _model(self, name):
        return self.env[name].with_user(self.user).with_context(
            allowed_company_ids=[self.company.id, self.other.id], lang='en_US')

    def _rpc(self, wizard, method, active):
        response = self.url_open('/web/dataset/call_kw/%s/%s' % (wizard._name, method), json={
            'jsonrpc': '2.0', 'method': 'call', 'id': 1,
            'params': {'model': wizard._name, 'method': method, 'args': [[wizard.id]],
                       'kwargs': {'context': {'allowed_company_ids': active, 'lang': 'en_US'}}},
        }, timeout=120)
        response.raise_for_status()
        self.env.invalidate_all(flush=False)
        return response.json()

    def _error(self, response, marker):
        self.assertIn('error', response, response)
        self.assertIn(marker, response['error']['data']['message'])
        self.assertEqual(response['error']['data']['name'], 'odoo.exceptions.UserError')

    def _import(self, count=1, dry=True):
        prefix = 'FEC-' + uuid4().hex[:12]
        journal = 'T' + uuid4().hex[:4].upper()
        day = fields.Date.today().strftime('%Y%m%d')
        rows = [self.env['fec.validator'].HEADERS]
        for i in range(count):
            for code, debit, credit in [('606000', '100,00', '0,00'), ('706100', '0,00', '100,00')]:
                rows.append([journal, 'FEC HTTP', prefix + str(i), day, code, 'Test', '', '',
                             prefix, day, 'FEC HTTP', debit, credit, '', '', day, '', ''])
        data = BinaryBytes(('\n'.join('|'.join(r) for r in rows) + '\n').encode())
        return self._model('fec.import.wizard').create({
            'company_id': self.company.id, 'file_data': data, 'file_name': prefix + '.txt',
            'dry_run': dry, 'post_moves': False, 'auto_create_accounts': True,
            'auto_create_journals': True, 'auto_create_partners': False})

    def _counts(self):
        return {name: self.env[name].sudo().with_context(active_test=False).search_count([])
                for name in ('account.move', 'account.move.line', 'account.account', 'account.journal', 'res.partner')}

    @mute_logger('odoo.http')
    def test_import_active_scope_http(self):
        wizard = self._import()
        before = self._counts()
        for active in ([self.company.id], [self.company.id, self.other.id]):
            response = self._rpc(wizard, 'action_import', active)
            self.assertIn('result', response, response)
        for dry in (True, False):
            wizard.write({'dry_run': dry})
            self._error(self._rpc(wizard, 'action_import', [self.other.id]),
                        'You are not allowed to import into this company.')
        self.assertEqual(self._counts(), before)

    @mute_logger('odoo.http')
    def test_import_third_batch_http(self):
        self.user.write({
            'group_ids': [Command.link(
                self.env.ref('account.group_account_manager').id
            )],
        })

        self.authenticate(self.login, self.login)

        wizard = self._import(205, dry=False)
        before = self._counts()
        initial_result = wizard.result
        model = type(self.env['account.move'])
        original = model.create
        batches = []
        created = []

        def fail_third(record, vals):
            if isinstance(vals, list) and vals and all(v.get('fec_source_file') == wizard.file_name for v in vals):
                batches.append(len(vals))
                if len(batches) == 3:
                    raise UserError(self.env._('FEC_HTTP_THIRD_BATCH'))
                moves = original(record, vals)
                created.extend(moves.ids)
                return moves
            return original(record, vals)

        with patch.object(model, 'create', fail_third):
            response = self._rpc(wizard, 'action_import', [self.company.id])
        self._error(response, 'FEC_HTTP_THIRD_BATCH')
        self.assertEqual(batches, [100, 100, 5])
        self.assertEqual(len(created), 200)
        self.assertFalse(self.env['account.move'].sudo().browse(created).exists())
        self.assertEqual(self._counts(), before)
        self.assertEqual(wizard.result, initial_result)

    @mute_logger('odoo.http')
    def test_export_lock_failure_http(self):
        wizard = self._model('l10n_fr.fec.export.wizard').create({
            'company_id': self.company.id, 'date_from': date(2099, 1, 1),
            'date_to': date(2099, 12, 31), 'test_file': False,
            'export_type': 'official', 'fec_encoding': 'utf-8', 'fec_confirm_lock': True})
        initial = self.company.fiscalyear_lock_date
        events = []
        model = type(self.company)
        original = model.write
        wid = wizard.id
        cid = self.company.id

        def stream(record):
            yield b'JournalCode|EcritureLib\nOD|FEC HTTP fixture\n'

        def fail_lock(record, vals):
            if record.ids == [cid] and 'fiscalyear_lock_date' in vals:
                current = record.env[wizard._name].browse(wid)
                if current.fec_file and not current.fec_confirm_lock:
                    events.append('file_written')
                # Simulate the failure at the lock boundary without changing a real lock.
                raise UserError(self.env._('FEC_HTTP_LOCK_FAILURE'))
            return original(record, vals)

        with patch.object(type(wizard), '_get_fec_stream', stream), patch.object(model, 'write', fail_lock):
            response = self._rpc(wizard, 'create_fec_report_action', [cid])
        self._error(response, 'FEC_HTTP_LOCK_FAILURE')
        self.assertEqual(events, ['file_written'])
        self.assertFalse(wizard.fec_file)
        self.assertFalse(wizard.filename)
        self.assertFalse(wizard.test_file)
        self.assertTrue(wizard.fec_confirm_lock)
        self.assertEqual(self.company.fiscalyear_lock_date, initial)

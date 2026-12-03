import importlib.util
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from odoo.tools.misc import file_path

from odoo.addons.om_connector_base.models import om_connector_job


def load_migration(module, version, name='post-migrate'):
    """ The ``migrate`` function of a migration script of ``module``. """
    path = file_path(f'{module}/migrations/{version}/{name}.py')
    spec = importlib.util.spec_from_file_location(f'{module}_{version}_{name}'.replace('.', '_').replace('-', '_'),
                                                  path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script.migrate


@tagged('post_install', '-at_install')
class TestJobDataReceived(TransactionCase):
    """ The data a job receives from the shop, its attempts log; a partner is the connection. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Job = cls.env['om.connector.job']
        cls.backend = cls.env['res.partner'].create({'name': 'Test connection'})
        cls.Partner = type(cls.env['res.partner'])

    def setUp(self):
        super().setUp()
        self.shop = {'order': {'id': 7, 'name': '#1001', 'status': 'paid', 'lines': [{'sku': 'MUG', 'qty': 2}]}}
        self.reads = []
        self.processed = []

    def _fetch(self):
        self.reads.append(dict(self.shop['order']))
        return dict(self.shop['order'])

    def _handler(self, fail=None):
        test = self

        def handler(model, job):
            data = model.env['om.connector.job']._connector_receive('order', 7, test._fetch,
                                                                    reference=lambda d: d['name'])
            test.processed.append(data)
            if fail:
                raise fail
            return f"status {data['status']}"
        return patch.object(self.Partner, '_connector_job_test', create=True, new=handler)

    def _job(self):
        return self.Job._enqueue(self.backend, '_connector_job_test', {'id': 7})

    def test_received_kept_readable_searchable(self):
        job = self._job()
        with self._handler():
            job._run()
        self.assertEqual(job.state, 'done')
        self.assertTrue(job.received_kept)
        self.assertEqual(job.received_reference, '#1001')
        self.assertEqual(job._received_load(), {'order:7': self.shop['order']})
        self.assertIn('o_om_connector_json', job.received_html)
        self.assertIn('MUG', job.received_html)
        self.env.invalidate_all()
        self.assertIn('MUG', job.with_context(bin_size=True).received_html, "as the web client reads it")
        self.assertEqual(self.Job.search([('received_reference', 'ilike', '1001')]), job)
        self.assertNotIn(b'MUG', bytes(job.received_data), "kept compressed")

    def test_received_kept_when_the_job_fails(self):
        job = self._job()
        with self._handler(fail=UserError("No such product")):
            job._run()
        self.assertEqual(job.state, 'failed')
        self.assertEqual(job._received_load(), {'order:7': self.shop['order']},
                         "what the shop sent is kept, though the import was undone")

    def test_process_stored_data_and_default_run(self):
        job = self._job()
        with self._handler(fail=UserError("No such product")):
            job._run()
        self.shop['order']['status'] = 'refunded'
        job.action_process_stored_data()
        self.assertTrue(job.use_stored_data)
        self.assertEqual(job.state, 'pending')
        with self._handler():
            job._run()
        self.assertEqual(job.state, 'done')
        self.assertEqual(job.result, 'status paid', "the stored data, not the latest")
        self.assertEqual(len(self.reads), 1, "the shop is not read")
        self.assertFalse(job.use_stored_data)
        self.assertTrue(job.attempt_ids.sorted('id')[-1].stored_data)
        # a default run reads the latest data, and keeps it
        job.write({'state': 'failed'})
        job.action_retry()
        with self._handler():
            job._run()
        self.assertEqual(job.result, 'status refunded')
        self.assertEqual(len(self.reads), 2)
        self.assertEqual(job._received_load()['order:7']['status'], 'refunded')

    def test_process_stored_data_is_for_managers(self):
        from odoo.exceptions import AccessError
        from odoo.tests import new_test_user
        user = new_test_user(self.env, 'stored_data_user',
                             groups='base.group_user,om_connector_base.group_om_connector_user')
        manager = new_test_user(self.env, 'stored_data_manager',
                                groups='base.group_user,om_connector_base.group_om_connector_manager')
        job = self._job()
        with self._handler(fail=UserError("No such product")):
            job._run()
        with self.assertRaises(AccessError):
            job.with_user(user).action_process_stored_data()
        self.assertFalse(job.use_stored_data)
        job.with_user(manager).action_process_stored_data()
        self.assertTrue(job.use_stored_data)
        self.assertEqual(job.state, 'pending')

    def test_process_stored_data_needs_data(self):
        job = self._job()
        with self.assertRaises(UserError):
            job.action_process_stored_data()

    def test_data_given_by_the_shop_is_not_kept_twice(self):
        def handler(model, job):
            return str(model.env['om.connector.job']._connector_receive(
                'order', 7, self._fetch, reference='#1001', data=job.payload)['id'])
        job = self._job()
        with patch.object(self.Partner, '_connector_job_test', create=True, new=handler):
            job._run()
        self.assertEqual(job.result, '7')
        self.assertFalse(self.reads)
        self.assertFalse(job.received_kept)
        self.assertEqual(job.received_reference, '#1001')

    def test_no_job_no_data_kept(self):
        data = self.Job._connector_receive('order', 7, self._fetch)
        self.assertEqual(data['id'], 7)

    def test_large_data_not_kept(self):
        job = self._job()
        with patch.object(om_connector_job, 'RECEIVED_MAX_BYTES', 10), self._handler():
            job._run()
        self.assertEqual(job.state, 'done')
        self.assertFalse(job.received_kept)
        self.assertFalse(job.received_data)
        self.assertIn('Too large', job.received_note)
        self.assertTrue(job.received_size > 10)

    def test_retention(self):
        old, recent = self._job(), self.Job._enqueue(self.backend, '_connector_job_test', {'id': 8})
        with self._handler():
            old._run()
            recent._run()
        old.received_date = fields.Datetime.now() - timedelta(days=31)
        recent.received_date = fields.Datetime.now() - timedelta(days=29)
        self.Job._gc_received_data()
        self.assertFalse(old.received_kept)
        self.assertFalse(old.received_data)
        self.assertEqual(old.received_reference, '#1001', "the reference stays searchable")
        self.assertTrue(old.exists(), "the job itself follows the job retention")
        self.assertTrue(recent.received_kept)
        self.env['ir.config_parameter'].set_param('om_connector_base.received_keep_days', 7)
        self.Job._gc_received_data()
        self.assertFalse(recent.received_kept)

    def test_attempts_log(self):
        job = self._job()

        def broken(model, job):
            raise KeyError('price')
        with patch.object(self.Partner, '_connector_job_test', create=True, new=broken), \
                mute_logger('odoo.addons.om_connector_base.models.om_connector_job'):
            job._run()
        self.assertEqual(job.state, 'pending')
        line = job.attempt_ids
        self.assertEqual(line.result, 'retry')
        self.assertIn('KeyError', line.error)
        self.assertIn('Traceback', line.traceback)
        self.assertTrue(line.duration >= 0)
        self.assertIn('Traceback', job.error, "the error of the job is the last one, as before")
        with self._handler(fail=UserError("No such product")):
            job.eta = False
            job._run()
        self.assertEqual(job.state, 'failed')
        self.assertEqual(job.attempt_ids.sorted('id').mapped('result'), ['retry', 'failed'])
        job.action_retry()
        with self._handler():
            job._run()
        self.assertEqual(job.attempt_ids.sorted('id').mapped('result'), ['retry', 'failed', 'done'],
                         "Try Again adds a line")
        self.assertFalse(job.error)

    def test_attempt_lines_capped(self):
        job = self._job()
        with patch.object(om_connector_job, 'MAX_ATTEMPT_LINES', 3):
            for _i in range(5):
                job._log_attempt(fields.Datetime.now(), 0.1, 'retry', 'busy')
        self.assertEqual(len(job.attempt_ids), 3)

    def test_migration_old_jobs(self):
        """ Jobs of before the log: one line of their last run, once; their new fields empty. """
        done = self._job()
        failed = self.Job._enqueue(self.backend, '_connector_job_test', {'id': 8})
        waiting = self.Job._enqueue(self.backend, '_connector_job_test', {'id': 9})
        never = self.Job._enqueue(self.backend, '_connector_job_test', {'id': 10})
        done.write({'state': 'done', 'attempts': 1, 'date_done': '2026-11-01 10:00:00'})
        failed.write({'state': 'failed', 'attempts': 5, 'error': 'Traceback (most recent call last):\nKeyError'})
        waiting.write({'attempts': 2, 'error': 'Network error'})
        (done | failed | waiting | never).attempt_ids.unlink()
        self.env.flush_all()
        migrate = load_migration('om_connector_base', '1.1.1')
        migrate(self.env.cr, '1.1')
        migrate(self.env.cr, '1.1')
        self.env.invalidate_all()
        self.assertEqual(done.attempt_ids.result, 'done')
        self.assertEqual(str(done.attempt_ids.date_start), '2026-11-01 10:00:00')
        self.assertEqual(failed.attempt_ids.result, 'failed')
        self.assertIn('KeyError', failed.attempt_ids.traceback)
        self.assertEqual(waiting.attempt_ids.result, 'retry')
        self.assertEqual(waiting.attempt_ids.error, 'Network error')
        self.assertFalse(never.attempt_ids)
        self.assertFalse(failed.received_kept or failed.use_stored_data)
        failed.action_retry()
        self.assertEqual(failed.state, 'pending', "an old failed job is tried again")

    def test_migration_fiscal_rules_keep_overriding(self):
        """ Rules of before the option keep applying to customers with a position of their own; new ones don't. """
        position = self.env['account.fiscal.position'].create({'name': 'Export'})
        Rule = self.env['om.connector.fiscal.rule']
        old = Rule.create({'origin_country_id': self.env.ref('base.be').id, 'fiscal_position_id': position.id})
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE om_connector_fiscal_rule DROP COLUMN override_partner")
        migrate = load_migration('om_connector_base', '1.1.1', 'pre-migrate')
        migrate(self.env.cr, '1.1')
        self.env.invalidate_all()
        self.assertTrue(old.override_partner)
        new = Rule.create({'origin_country_id': self.env.ref('base.be').id, 'fiscal_position_id': position.id})
        self.assertFalse(new.override_partner)
        self.env.flush_all()
        migrate(self.env.cr, '1.1')
        self.env.invalidate_all()
        self.assertFalse(new.override_partner, "run again, it changes nothing")


@tagged('post_install', '-at_install')
class TestSyncSchedule(TransactionCase):
    """ The runner of the scheduled syncs, with a partner as the connection. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Sync = cls.env['om.connector.sync']
        cls.backend = cls.env['res.partner'].create({'name': 'Test connection'})
        cls.Partner = type(cls.env['res.partner'])

    def setUp(self):
        super().setUp()
        self.runs = []
        self.cron = None
        test = self

        def syncs(model):
            return [{'key': 'orders', 'label': 'Import the orders', 'method': '_test_sync_orders',
                     'field': 'active', 'interval_number': 15, 'interval_type': 'minutes', 'cron': test.cron}]

        def run(records):
            test.runs.append(records.id)
        for name, func in (('_connector_syncs', syncs), ('_test_sync_orders', run)):
            patcher = patch.object(self.Partner, name, create=True, new=func)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _sync(self, **vals):
        return self.Sync.create({'backend_model': 'res.partner', 'backend_id': self.backend.id, 'key': 'orders',
                                 'interval_number': 15, 'interval_type': 'minutes', **vals})

    def test_runs_due_syncs_and_plans_the_next(self):
        now = fields.Datetime.now().replace(microsecond=0)
        due = now - timedelta(minutes=1)
        sync = self._sync(next_run=due)
        self.assertEqual(sync.name, 'Import the orders')
        self.assertTrue(sync.enabled)
        with patch.object(fields.Datetime, 'now', return_value=now):
            self.Sync._cron_run_syncs()
        self.assertEqual(self.runs, [self.backend.id])
        self.assertEqual(sync.last_run, now)
        self.assertEqual(sync.next_run, due + timedelta(minutes=15), "on the same rhythm, as a scheduled action")
        with patch.object(fields.Datetime, 'now', return_value=now + timedelta(minutes=5)):
            self.Sync._cron_run_syncs()
        self.assertEqual(len(self.runs), 1, "not due")
        runner = self.env.ref('om_connector_base.ir_cron_om_connector_run_syncs')
        self.assertTrue(self.env['ir.cron.trigger'].search([('cron_id', '=', runner.id),
                                                            ('call_at', '=', sync.next_run)]),
                        "the runner wakes up at the next run")

    def test_missed_runs_run_once(self):
        now = fields.Datetime.now().replace(microsecond=0)
        sync = self._sync(next_run=now - timedelta(hours=2, minutes=1))
        with patch.object(fields.Datetime, 'now', return_value=now):
            self.Sync._cron_run_syncs()
        self.assertEqual(len(self.runs), 1)
        self.assertEqual(sync.next_run, now + timedelta(minutes=14))

    def test_switch_is_the_setting(self):
        sync = self._sync(next_run=fields.Datetime.now())
        sync.enabled = False
        self.assertFalse(self.backend.active)
        self.backend.active = True
        sync.invalidate_recordset(['enabled'])
        self.assertTrue(sync.enabled)

    def test_sync_off_is_not_run(self):
        now = fields.Datetime.now().replace(microsecond=0)
        sync = self._sync(next_run=now - timedelta(minutes=1))
        self.backend.active = False
        with patch.object(fields.Datetime, 'now', return_value=now):
            self.Sync._cron_run_syncs()
        self.assertFalse(self.runs)
        self.assertFalse(sync.last_run, "a sync that is off has no last run")
        self.assertEqual(sync.next_run, now + timedelta(minutes=14), "its timing goes on")

    def test_old_scheduled_action_still_on(self):
        """ The connector is not updated yet: its own scheduled action runs the sync, not the engine. """
        self.cron = 'om_connector_base.ir_cron_om_connector_run_jobs'
        sync = self._sync(next_run=fields.Datetime.now() - timedelta(minutes=1))
        self.Sync._cron_run_syncs()
        self.assertFalse(self.runs)
        self.assertFalse(sync.last_run)
        self.env.ref(self.cron).active = False
        self.Sync._cron_run_syncs()
        self.assertEqual(len(self.runs), 1)

    def test_one_line_per_sync(self):
        self._sync(next_run=fields.Datetime.now())
        lines = self.Sync._connector_ensure(self.backend)
        self.assertFalse(lines, "the line exists")

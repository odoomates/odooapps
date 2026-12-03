from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.om_connector_base.tools import RetryableJobError


@tagged('post_install', '-at_install')
class TestConnectorJob(TransactionCase):
    """ The queue, with a partner as the connection and handlers patched on res.partner. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Job = cls.env['om.connector.job']
        cls.backend = cls.env['res.partner'].create({'name': 'Test connection'})
        cls.Partner = type(cls.env['res.partner'])

    def _handler(self, func):
        return patch.object(self.Partner, '_connector_job_test', create=True, new=func)

    def _enqueue(self, **kwargs):
        return self.Job._enqueue(self.backend, '_connector_job_test', {'n': 1}, **kwargs)

    def test_dedupe_key(self):
        job = self._enqueue(dedupe_key='order:1')
        same = self.Job._enqueue(self.backend, '_connector_job_test', {'n': 2}, dedupe_key='order:1')
        self.assertEqual(job, same)
        self.assertEqual(job.payload, {'n': 2}, "a pending job gets the newest data")
        job.state = 'done'
        again = self.Job._enqueue(self.backend, '_connector_job_test', {'n': 2}, dedupe_key='order:1')
        self.assertEqual(again.state, 'done', "the same data does not run a done job again")
        again = self.Job._enqueue(self.backend, '_connector_job_test', {'n': 3}, dedupe_key='order:1')
        self.assertEqual(again.state, 'pending', "new data runs it again")

    def test_success_links_record(self):
        def handler(model, job):
            self.assertEqual(job.payload, {'n': 1})
            self.assertEqual(job.backend, self.backend)
            return model.env['res.partner'].create({'name': 'Made by job'})
        job = self._enqueue()
        with self._handler(handler):
            job._run()
        self.assertEqual(job.state, 'done')
        self.assertEqual(job.attempts, 1)
        self.assertEqual(job.record_name, 'Made by job')

    def test_user_error_fails_at_once(self):
        def handler(model, job):
            raise UserError("No such product")
        job = self._enqueue()
        with self._handler(handler):
            job._run()
        self.assertEqual(job.state, 'failed')
        self.assertIn('No such product', job.error)

    def test_error_retries_then_fails(self):
        def handler(model, job):
            model.env['res.partner'].create({'name': 'Rolled back'})
            raise ValueError("boom")
        job = self._enqueue(max_attempts=2)
        with self._handler(handler), self.assertLogs('odoo.addons.om_connector_base.models.om_connector_job', 'ERROR'):
            job._run()
            self.assertEqual(job.state, 'pending')
            self.assertEqual(job.attempts, 1)
            self.assertGreater(job.eta, fields.Datetime.now())
            self.assertFalse(self.env['res.partner'].search([('name', '=', 'Rolled back')]),
                             "the changes of a failed job are rolled back")
            with self.assertLogs('odoo.addons.om_connector_base.models.om_connector_job', 'ERROR'):
                job._run()
        self.assertEqual(job.state, 'failed')
        self.assertIn('boom', job.error)

    def test_retryable_error_delay(self):
        def handler(model, job):
            raise RetryableJobError("throttled", delay=30)
        job = self._enqueue()
        before = fields.Datetime.now()
        with self._handler(handler):
            job._run()
        self.assertEqual(job.state, 'pending')
        self.assertLessEqual(job.eta, before + timedelta(seconds=31))

    def test_lock_next_skips_future_jobs(self):
        later = self._enqueue(eta=fields.Datetime.now() + timedelta(hours=1))
        now = self._enqueue()
        urgent = self._enqueue(priority=1)
        jobs = self.Job._lock_next(10, [('backend_id', '=', self.backend.id)])
        self.assertEqual(jobs.ids, [urgent.id, now.id])
        self.assertNotIn(later, jobs)

    def test_retry_and_cancel(self):
        job = self._enqueue()
        job.action_cancel()
        self.assertEqual(job.state, 'cancelled')
        job.action_retry()
        self.assertEqual(job.state, 'pending')

    def test_method_prefix_is_required(self):
        with self.assertRaises(Exception):
            self.Job._enqueue(self.backend, 'unlink')

    def test_problem_of_a_failed_job(self):
        """ A job failed for good keeps the reason its connection reads from the error (``other`` when
        it cannot tell), cleared when it is tried again. """
        def handler(model, job):
            raise UserError("No tax of 7% in the company\nsecond line")
        job = self._enqueue()
        with self._handler(handler):
            job._run()
        self.assertEqual((job.state, job.problem), ('failed', 'other'), "a connection that cannot tell")
        self.assertEqual(job.error_summary, "No tax of 7% in the company")
        job.action_retry()
        self.assertFalse(job.problem)
        with self._handler(handler), patch.object(self.Partner, '_connector_job_problem', create=True,
                                                  new=lambda backend, job, error, exception=None: 'tax'):
            job._run()
        self.assertEqual(job.problem, 'tax')

        def broken(backend, job, error, exception=None):
            raise ValueError("cannot read")
        job.action_retry()
        with self._handler(handler), patch.object(self.Partner, '_connector_job_problem', create=True, new=broken), \
                self.assertLogs('odoo.addons.om_connector_base.models.om_connector_job', 'ERROR'):
            job._run()
        self.assertEqual((job.state, job.problem), ('failed', 'other'), "the failure is kept all the same")

    def test_kind_of_a_job(self):
        self.assertEqual(self._enqueue().kind, 'other')
        with patch.object(self.Partner, '_connector_job_kind', create=True, new=lambda model, method: 'stock'):
            self.assertEqual(self._enqueue(dedupe_key='k').kind, 'stock')
        self.assertEqual(self._enqueue().connector, self.env['res.partner']._description)


@tagged('post_install', '-at_install')
class TestConnectorJobAccess(TransactionCase):
    """ A job runs its method as superuser: a user changes its state only, never what it runs or its data. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from odoo.tests import new_test_user
        cls.backend = cls.env['res.partner'].create({'name': 'Test connection'})
        cls.user = new_test_user(cls.env, 'connector_user', groups='base.group_user,om_connector_base.group_om_connector_user')
        cls.manager = new_test_user(cls.env, 'connector_manager',
                                    groups='base.group_user,om_connector_base.group_om_connector_manager')
        cls.Partner = type(cls.env['res.partner'])

    def _enqueue(self):
        return self.env['om.connector.job']._enqueue(self.backend, '_connector_job_test', {'n': 1})

    def test_user_retries_and_cancels(self):
        job = self._enqueue()
        job.write({'state': 'failed', 'error': 'boom'})
        job.with_user(self.user).action_retry()
        self.assertEqual(job.state, 'pending')
        job.with_user(self.user).action_cancel()
        self.assertEqual(job.state, 'cancelled')

    def test_user_cannot_change_what_a_job_runs(self):
        job = self._enqueue()
        for vals in ({'method_name': '_connector_job_other'}, {'model_name': 'res.users'},
                     {'payload': {'n': 2}}, {'dedupe_key': 'x'}, {'backend_id': 1}):
            with self.subTest(vals=vals), self.assertRaises(AccessError):
                job.with_user(self.user).write(vals)
        with self.assertRaises(AccessError):
            job.with_user(self.manager).write({'method_name': '_connector_job_other'})
        self.assertEqual(job.method_name, '_connector_job_test')

    def test_only_the_connectors_create_jobs(self):
        for user in (self.user, self.manager):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.env['om.connector.job'].with_user(user).create({
                    'name': 'x', 'backend_model': 'res.partner', 'backend_id': self.backend.id,
                    'model_name': 'res.partner', 'method_name': '_connector_job_test'})

    def test_run_now_is_for_managers(self):
        job = self._enqueue()
        with self.assertRaises(AccessError):
            job.with_user(self.user).action_run_now()
        self.assertEqual(job.state, 'pending')
        with patch.object(self.Partner, '_connector_job_test', create=True, new=lambda rec, j: 'ran'):
            job.with_user(self.manager).action_run_now()
        self.assertEqual(job.state, 'done')

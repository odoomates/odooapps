import json
import logging
import time
import traceback
import zlib
from datetime import timedelta

import requests
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import SQL, create_index

from ..tools.cron import commit_progress, cron_deadline
from ..tools.exceptions import RetryableJobError

_logger = logging.getLogger(__name__)

JOB_METHOD_PREFIX = '_connector_job_'
# what a user may change on a job (Try Again, Cancel): its state, never what it runs or with which data
JOB_USER_FIELDS = {'state', 'eta', 'attempts', 'error', 'problem'}
DEFAULT_KEEP_DAYS = 30
# the data received from the shops is kept compressed (zlib) for this many days (setting), and not kept at all
# above this size (json, before compression): such a job notes the size instead
DEFAULT_RECEIVED_KEEP_DAYS = 30
RECEIVED_MAX_BYTES = 5 * 1024 * 1024
RECEIVED_BUFFER = 'om_connector_received'
# the data received is shown as a tree of at most this many values; the rest as text
RECEIVED_TREE_NODES = 3000
MAX_ATTEMPT_LINES = 50
JOB_KINDS = [
    ('order', 'Orders'),
    ('product', 'Products'),
    ('stock', 'Stock'),
    ('customer', 'Customers'),
    ('refund', 'Refunds'),
    ('other', 'Other'),
]
JOB_PROBLEMS = [
    ('product', 'Unknown or Unmapped Product'),
    ('tax', 'Missing Tax'),
    ('address', 'Address Problem'),
    ('other', 'Other'),
]


class OmConnectorJob(models.Model):
    """ A piece of work for a connector: import an order, send a stock level, process a webhook…

    A job calls ``model_name.method_name(job)``. The method reads ``job.payload`` and
    ``job.backend``, and may return a record (linked to the job) or a short text (kept as the
    result). A job that fails is tried again later, a few minutes after each failure, up to
    ``max_attempts`` times. An error of the user (``UserError``, ``ValidationError``) fails the job
    at once: trying again would give the same error.
    """
    _name = 'om.connector.job'
    _description = 'Connector Job'
    _order = 'id desc'

    # ------------------------------------------------------------------
    # Access: a job runs its method as superuser, so only the code of the connectors creates jobs and sets
    # what they run; a user changes only their state
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_("Connector jobs are created by the connectors only."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and set(vals) - JOB_USER_FIELDS:
            raise AccessError(_("Only the state of a connector job can be changed, not what it runs."))
        return super().write(vals)

    def _check_job_manager(self):
        if not self.env.su and not self.env.user.has_group('om_connector_base.group_om_connector_manager'):
            raise AccessError(_("Only the connector managers can run a job now."))

    name = fields.Char(required=True)
    backend_model = fields.Char(string='Backend Model', required=True, index=True, readonly=True)
    backend_id = fields.Many2oneReference(string='Backend ID', model_field='backend_model', required=True,
                                          index=True, readonly=True)
    backend_name = fields.Char(string='Connection', compute='_compute_backend_name')
    company_id = fields.Many2one('res.company', required=True, index=True, readonly=True,
                                 default=lambda self: self.env.company)
    model_name = fields.Char(string='Model', required=True, readonly=True)
    method_name = fields.Char(string='Method', required=True, readonly=True)
    payload = fields.Json(readonly=True)
    payload_text = fields.Text(string='Data', compute='_compute_payload_text')
    dedupe_key = fields.Char(string='Key', readonly=True, index=True,
                             help="Two jobs of a connection never have the same key: a webhook sent twice, "
                                  "or the same order queued twice, makes one job.")
    state = fields.Selection([
        ('pending', 'To Do'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ], default='pending', required=True, index=True, readonly=True)
    priority = fields.Integer(default=10, help="Lower runs first.")
    eta = fields.Datetime(string='Run After', index=True, readonly=True)
    attempts = fields.Integer(readonly=True)
    max_attempts = fields.Integer(default=5)
    date_done = fields.Datetime(string='Done On', readonly=True)
    error = fields.Text(readonly=True)
    result = fields.Char(readonly=True)
    record_model = fields.Char(readonly=True)
    record_id = fields.Many2oneReference(string='Record ID', model_field='record_model', readonly=True)
    record_name = fields.Char(string='Record', compute='_compute_record_name')
    connector = fields.Char(compute='_compute_connector', store=True, readonly=True,
                            help="The kind of connection: Shopify, WooCommerce, Magento…")
    kind = fields.Selection(JOB_KINDS, compute='_compute_kind', store=True, readonly=True, index=True,
                            help="What the job is about, as its connector declares it.")
    problem = fields.Selection(JOB_PROBLEMS, readonly=True, index=True, copy=False,
                               help="Why the job failed for good, as its connector reads its error.")
    error_summary = fields.Char(string='Reason', compute='_compute_error_summary')
    # what the shop answered when the job read its record(s), kept to read it or to process it again
    received_data = fields.Binary(string='Data Received (compressed)', attachment=False, readonly=True, copy=False)
    received_kept = fields.Boolean(string='Data Received Kept', readonly=True, copy=False, index=True)
    received_date = fields.Datetime(string='Received On', readonly=True, copy=False, index=True)
    received_reference = fields.Char(string='Reference', readonly=True, copy=False, index='trigram',
                                     help="The reference of the record in the shop, e.g. the order number #1001.")
    received_size = fields.Integer(string='Size (bytes)', readonly=True, copy=False)
    received_note = fields.Char(readonly=True, copy=False)
    received_html = fields.Html(string='Data Received', compute='_compute_received_html', sanitize=False)
    use_stored_data = fields.Boolean(
        string='Process Stored Data', readonly=True, copy=False,
        help="The next run processes the data received before instead of reading the latest from the shop.")
    attempt_ids = fields.One2many('om.connector.job.attempt', 'job_id', string='Attempts Log', readonly=True)

    _sql_constraints = [
        ('dedupe_key_unique', 'unique (backend_model, backend_id, dedupe_key)', "A connection has one job per key."),
    ]

    def init(self):
        super().init()
        create_index(self.env.cr, 'om_connector_job__todo_index', self._table, ['priority', 'id'],
                     where="state = 'pending'")

    @api.depends('backend_model', 'backend_id')
    def _compute_backend_name(self):
        for job in self:
            backend = job.backend
            job.backend_name = backend.sudo().display_name if backend else False

    @api.depends('record_model', 'record_id')
    def _compute_record_name(self):
        for job in self:
            record = job._get_record()
            job.record_name = record.sudo().display_name if record else False

    @api.depends('backend_model')
    def _compute_connector(self):
        for job in self:
            model = self.env.get(job.backend_model) if job.backend_model else None
            job.connector = model._description if model is not None else job.backend_model

    @api.depends('backend_model', 'method_name')
    def _compute_kind(self):
        for job in self:
            model = self.env.get(job.backend_model) if job.backend_model else None
            kind = model._connector_job_kind(job.method_name) if model is not None \
                and hasattr(model, '_connector_job_kind') and job.method_name else 'other'
            job.kind = kind if kind in dict(JOB_KINDS) else 'other'

    @api.depends('error')
    def _compute_error_summary(self):
        for job in self:
            lines = [line.strip() for line in (job.error or '').splitlines() if line.strip()]
            # a traceback ends with the error, a message starts with it
            line = (lines[-1] if lines and lines[0].startswith('Traceback') else lines[0]) if lines else ''
            job.error_summary = line[:200] or False

    @api.depends('payload')
    def _compute_payload_text(self):
        for job in self:
            job.payload_text = json.dumps(job.payload, indent=2, ensure_ascii=False, default=str) \
                if job.payload is not None else False

    @api.depends('received_data', 'received_kept')
    def _compute_received_html(self):
        for job in self:
            if not job.received_kept:
                job.received_html = False
                continue
            items = job._received_load()
            budget = [RECEIVED_TREE_NODES]
            job.received_html = Markup('<div class="o_om_connector_json">%s</div>') % Markup().join(
                self._received_tree(key, value, budget, 0) for key, value in items.items())

    @api.model
    def _received_tree(self, key, value, budget, depth):
        """ A json value as html: objects and lists fold (``<details>``), the first two levels open. """
        budget[0] -= 1
        if budget[0] < 0:
            text = json.dumps(value, indent=2, ensure_ascii=False, default=str)
            return Markup('<div><span class="o_om_connector_json_key">%s</span><pre>%s</pre></div>') % (key, text)
        if isinstance(value, (dict, list)):
            children = value.items() if isinstance(value, dict) else enumerate(value)
            count = len(value)
            summary = Markup('<summary><span class="o_om_connector_json_key">%s</span> '
                             '<span class="text-muted">%s</span></summary>') % (
                key, ('{%s}' if isinstance(value, dict) else '[%s]') % count)
            body = Markup().join(self._received_tree(k, v, budget, depth + 1) for k, v in children)
            if depth < 2:
                return Markup('<details open="open">%s%s</details>') % (summary, body)
            return Markup('<details>%s%s</details>') % (summary, body)
        return Markup('<div><span class="o_om_connector_json_key">%s</span>: '
                      '<span class="o_om_connector_json_value">%s</span></div>') % (
            key, json.dumps(value, ensure_ascii=False, default=str))

    @property
    def backend(self):
        self.ensure_one()
        if not self.backend_model or self.backend_model not in self.env:
            return None
        return self.env[self.backend_model].browse(self.backend_id).exists()

    def _get_record(self):
        self.ensure_one()
        if not self.record_model or self.record_model not in self.env or not self.record_id:
            return None
        return self.env[self.record_model].browse(self.record_id).exists()

    @api.constrains('method_name')
    def _check_method_name(self):
        for job in self:
            if not job.method_name.startswith(JOB_METHOD_PREFIX):
                raise ValidationError(_("The method of a job starts with %(prefix)s.", prefix=JOB_METHOD_PREFIX))

    # ------------------------------------------------------------------
    # Queue
    # ------------------------------------------------------------------

    @api.model
    def _enqueue(self, backend, method_name, payload=None, *, model_name=None, name=None, dedupe_key=None,
                 priority=10, eta=None, max_attempts=5, company=None):
        """ Queue a job for ``backend``, or give the job of the same ``dedupe_key``.

        A pending job of the same key gets the new payload: the newest data of a record wins.
        A done, failed or cancelled job of the same key is put back to do with the new payload,
        unless ``payload`` is the same.
        """
        backend.ensure_one()
        Job = self.sudo()
        if dedupe_key:
            job = Job.search([('backend_model', '=', backend._name), ('backend_id', '=', backend.id),
                              ('dedupe_key', '=', dedupe_key)], limit=1)
            if job:
                if job.state == 'pending':
                    job.write({'payload': payload, 'priority': min(job.priority, priority)})
                elif job.payload != payload:
                    job.write({'payload': payload, 'state': 'pending', 'attempts': 0, 'error': False,
                               'eta': eta, 'date_done': False, 'problem': False})
                    self._trigger_runner(eta)
                return job
        if company is None:
            company = backend.company_id if 'company_id' in backend._fields and backend.company_id \
                else self.env.company
        job = Job.create({
            'name': name or method_name.removeprefix(JOB_METHOD_PREFIX).replace('_', ' ').capitalize(),
            'backend_model': backend._name,
            'backend_id': backend.id,
            'company_id': company.id,
            'model_name': model_name or backend._name,
            'method_name': method_name,
            'payload': payload,
            'dedupe_key': dedupe_key,
            'priority': priority,
            'eta': eta,
            'max_attempts': max_attempts,
        })
        self._trigger_runner(eta)
        return job

    @api.model
    def _trigger_runner(self, eta=None):
        cron = self.env.ref('om_connector_base.ir_cron_om_connector_run_jobs', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(eta)

    @api.model
    def _lock_next(self, limit, domain=None):
        """ The next jobs to run, locked for this transaction; jobs locked by another worker are
        skipped, so that two workers never run the same job. """
        domain = expression.AND([
            [('state', '=', 'pending')],
            expression.OR([[('eta', '=', False)], [('eta', '<=', fields.Datetime.now())]]),
            domain or [],
        ])
        query = self._search(domain, order='priority, id', limit=limit)
        self.env.cr.execute(SQL("%s FOR UPDATE SKIP LOCKED", query.select(SQL.identifier(self._table, 'id'))))
        return self.browse([row[0] for row in self.env.cr.fetchall()])

    @api.model
    def _cron_run_jobs(self, batch=20):
        """ Run the jobs to do, committing after each of them, until the time of the cron is over. """
        env = self.with_context(**cron_deadline()).env
        while True:
            jobs = self.sudo()._lock_next(batch)
            if not jobs:
                break
            for job in jobs:
                job._run()
                remaining = self.sudo().search_count([('state', '=', 'pending')])
                if not commit_progress(env, 1, remaining):
                    return

    def _run(self):
        """ Run the job, in a savepoint: a failed job leaves no change but its own error. Each run is
        written in the attempts log, and the data the job received from the shop is kept. """
        self.ensure_one()
        if self.state != 'pending':
            return
        backend = self.backend
        if backend is None:
            self.write({'state': 'cancelled', 'error': _("The connection of this job has been deleted.")})
            return
        if self.model_name not in self.env or not self.method_name.startswith(JOB_METHOD_PREFIX):
            self.write({'state': 'failed', 'error': _("Unknown method %(model)s.%(method)s",
                                                      model=self.model_name, method=self.method_name)})
            return
        target = self.env[self.model_name].sudo().with_company(self.company_id)
        if hasattr(backend, '_connector_job_context') and (context := backend._connector_job_context()):
            target = target.with_context(**context)
        target = target.with_context(connector_job_id=self.id)
        method = getattr(target, self.method_name, None)
        if method is None:
            self.write({'state': 'failed', 'error': _("Unknown method %(model)s.%(method)s",
                                                      model=self.model_name, method=self.method_name)})
            return
        attempts = self.attempts + 1
        stored = self.use_stored_data
        started, clock = fields.Datetime.now(), time.monotonic()
        buffers = self.env.cr.cache.setdefault(RECEIVED_BUFFER, {})
        buffers.pop(self.id, None)
        error = trace = None
        try:
            with self.env.cr.savepoint():
                result = method(self.with_company(self.company_id).with_context(connector_job_id=self.id))
        except RetryableJobError as e:
            self._received_flush(buffers.pop(self.id, None))
            error = str(e)
            outcome = self._failed(attempts, error, retry=True, delay=e.delay, exception=e)
        except (UserError, ValidationError) as e:
            self._received_flush(buffers.pop(self.id, None))
            error = str(e)
            outcome = self._failed(attempts, error, retry=False, exception=e)
        except (requests.ConnectionError, requests.Timeout) as e:
            self._received_flush(buffers.pop(self.id, None))
            error = _("Network error: %(error)s", error=e)
            trace = traceback.format_exc(limit=8)
            outcome = self._failed(attempts, error, retry=True, exception=e)
        except Exception as e:
            _logger.exception("Connector job %s (%s) failed", self.id, self.name)
            self._received_flush(buffers.pop(self.id, None))
            trace = traceback.format_exc(limit=8)
            error = f"{type(e).__name__}: {e}"
            outcome = self._failed(attempts, trace, retry=True, exception=e)
        else:
            self._received_flush(buffers.pop(self.id, None))
            outcome = 'done'
            vals = {'state': 'done', 'attempts': attempts, 'date_done': fields.Datetime.now(), 'error': False,
                    'problem': False}
            if isinstance(result, models.BaseModel) and len(result) == 1:
                vals.update(record_model=result._name, record_id=result.id)
            elif isinstance(result, str):
                vals['result'] = result[:250]
            self.write(vals)
        if stored and outcome != 'retry':
            self.use_stored_data = False
        self._log_attempt(started, time.monotonic() - clock, outcome, error, trace, stored)

    def _failed(self, attempts, error, retry, delay=None, exception=None):
        """ Note the failure: try again later (gives ``retry``) or fail for good (gives ``failed``). """
        vals = {'attempts': attempts, 'error': error}
        if retry and attempts < self.max_attempts:
            # 2, 4, 8, 16… minutes, at most 2 hours
            delay = delay if delay is not None else min(60 * 2 ** attempts, 7200)
            vals['eta'] = fields.Datetime.now() + timedelta(seconds=delay)
            self.write(vals)
            self._trigger_runner(vals['eta'])
            return 'retry'
        vals['state'] = 'failed'
        vals['problem'] = self._problem_of(error, exception)
        self.write(vals)
        backend = self.backend
        if backend is not None and hasattr(backend, '_connector_job_failed'):
            try:
                with self.env.cr.savepoint():
                    backend._connector_job_failed(self)
            except Exception:
                _logger.exception("Connector job %s: the failure could not be notified", self.id)
        return 'failed'

    def _log_attempt(self, started, duration, outcome, error=None, trace=None, stored=False):
        """ A line of the attempts log; the oldest lines go above ``MAX_ATTEMPT_LINES``. """
        self.ensure_one()
        Attempt = self.env['om.connector.job.attempt'].sudo()
        Attempt.create({
            'job_id': self.id,
            'date_start': started,
            'duration': round(duration, 3),
            'result': outcome,
            'error': (error or '')[:2000] or False,
            'traceback': (trace or '')[-4000:] or False,
            'stored_data': stored,
        })
        old = Attempt.search([('job_id', '=', self.id)], order='date_start desc, id desc', offset=MAX_ATTEMPT_LINES)
        old.unlink()

    # ------------------------------------------------------------------
    # Data received
    # ------------------------------------------------------------------

    @api.model
    def _connector_current_job(self):
        """ The job running, when called from it (``connector_job_id`` in the context). """
        job_id = self.env.context.get('connector_job_id')
        return self.sudo().browse(job_id).exists() if job_id else self.sudo().browse()

    @api.model
    def _connector_receive(self, kind, ident, fetch, reference=None, data=None):
        """ The data of the record ``ident`` of ``kind`` (``order``, ``product``…) of the shop: what
        ``fetch()`` reads from the shop, kept on the job running (if any) so that it can be read and
        processed again. When the job processes its stored data, the record received before is given
        instead, without reading the shop; a record not received before is read as usual.

        ``reference``: the reference of the record (e.g. the order number), or a function of the data
        giving it; the first one of a job is kept, searchable. ``data``: given by the shop already
        (the body of a webhook, kept in the job): not read again, nor kept twice. """
        job = self._connector_current_job()
        if not job:
            return data if data is not None else fetch()
        key = f'{kind}:{ident}'
        if data is None and job.use_stored_data:
            stored = job._received_load()
            if key in stored:
                return stored[key]
        if data is None:
            data = fetch()
            keep = data is not None
        else:
            keep = False
        buffer = self.env.cr.cache.setdefault(RECEIVED_BUFFER, {}).setdefault(job.id, {'items': {}, 'reference': None})
        if keep and not job.use_stored_data:
            buffer['items'].setdefault(key, data)
        if reference and data is not None and not buffer['reference']:
            try:
                buffer['reference'] = reference(data) if callable(reference) else reference
            except Exception:  # noqa: BLE001 - the reference is a help to search, never a reason to fail
                _logger.warning("Connector job %s: no reference read from the data received", job.id)
        return data

    def _received_flush(self, buffer):
        """ Keep the data received by the run of the job, replacing what it received before (a run on
        the stored data keeps it). """
        self.ensure_one()
        if not buffer:
            return
        vals = {}
        if buffer.get('reference'):
            vals['received_reference'] = str(buffer['reference'])[:250]
        if buffer['items']:
            raw = json.dumps(buffer['items'], ensure_ascii=False, default=str, separators=(',', ':')).encode()
            vals.update(received_date=fields.Datetime.now(), received_size=len(raw))
            if len(raw) > RECEIVED_MAX_BYTES:
                vals.update(received_data=False, received_kept=False,
                            received_note=_("Too large to keep (%(size)s KB).", size=len(raw) // 1024))
            else:
                vals.update(received_data=zlib.compress(raw, 6), received_kept=True,
                            received_note=False)
        if vals:
            self.sudo().write(vals)

    def _received_load(self):
        """ ``{"<kind>:<id>": data}`` of the data received kept on the job, or ``{}``. """
        self.ensure_one()
        # the content, not its size: the web client reads the binary fields with bin_size
        sudo = self.sudo().with_context(bin_size=False, bin_size_received_data=False)
        if not sudo.received_kept or not sudo.received_data:
            return {}
        try:
            return json.loads(zlib.decompress(bytes(sudo.received_data)))
        except (ValueError, zlib.error):
            _logger.warning("Connector job %s: the data received cannot be read", self.id)
            return {}

    def _received_mentions(self, needles):
        """ The jobs whose data received or reference contain one of ``needles`` (texts). """
        needles = [str(n) for n in needles or [] if n]
        if not needles:
            return self.browse()
        return self.filtered(lambda j: any(
            n in (j.received_reference or '') or n in json.dumps(j._received_load(), ensure_ascii=False)
            for n in needles))

    def _received_clear(self, note=None, reference=True):
        """ Forget the data received (and its reference): the retention, a privacy request. """
        vals = {'received_data': False, 'received_kept': False, 'use_stored_data': False,
                'received_note': note or False}
        if reference:
            vals['received_reference'] = False
        self.sudo().write(vals)

    def _problem_of(self, error, exception=None):
        """ The reason of the failure, as the connection reads it; ``other`` when it cannot tell. """
        self.ensure_one()
        backend = self.backend
        problem = None
        if backend is not None and hasattr(backend, '_connector_job_problem'):
            try:
                problem = backend._connector_job_problem(self, error or '', exception)
            except Exception:  # noqa: BLE001 - the reason is a hint, it never stops the failure from being kept
                _logger.exception("Connector job %s: the reason of the failure could not be read", self.id)
        return problem if problem in dict(JOB_PROBLEMS) else 'other'

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_process_stored_data(self):
        """ Run the job again on the data it received before, instead of the latest data of the shop. """
        self._check_job_manager()
        jobs = self.filtered(lambda j: j.received_kept)
        if not jobs:
            raise UserError(_("This job has no data received to process."))
        # checked above: which data the job runs on is not a field a user may change
        jobs.sudo().write({'state': 'pending', 'attempts': 0, 'eta': False, 'error': False, 'problem': False,
                           'use_stored_data': True})
        self._trigger_runner()

    def action_retry(self):
        jobs = self.filtered(lambda j: j.state in ('failed', 'cancelled'))
        jobs.write({'state': 'pending', 'attempts': 0, 'eta': False, 'error': False, 'problem': False})
        if jobs:
            self._trigger_runner()

    def action_cancel(self):
        self.filtered(lambda j: j.state in ('pending', 'failed')).write({'state': 'cancelled'})

    def action_run_now(self):
        self._check_job_manager()
        for job in self.filtered(lambda j: j.state in ('pending', 'failed')):
            if job.state == 'failed':
                job.write({'state': 'pending', 'attempts': 0, 'error': False, 'problem': False})
            job.eta = False
            # checked above: the run records its result as the job runner does
            job.sudo()._run()

    def action_open_record(self):
        self.ensure_one()
        record = self._get_record()
        if not record:
            raise UserError(_("The record of this job does not exist anymore."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'view_mode': 'form',
        }

    def action_fix(self):
        """ Open what fixes the failure of the job: as the connection tells (the product mappings for
        an unmapped product…), else the record of the job, else the connection. """
        self.ensure_one()
        backend = self.backend
        if backend is None:
            raise UserError(_("The connection of this job has been deleted."))
        action = backend._connector_problem_action(self) if hasattr(backend, '_connector_problem_action') else None
        if action:
            return action
        if self._get_record():
            return self.action_open_record()
        return {
            'type': 'ir.actions.act_window',
            'res_model': backend._name,
            'res_id': backend.id,
            'view_mode': 'form',
        }

    @api.autovacuum
    def _gc_old_jobs(self):
        days = int(self.env['ir.config_parameter'].sudo().get_param('om_connector_base.job_keep_days') or 0) or DEFAULT_KEEP_DAYS
        limit_date = fields.Datetime.now() - timedelta(days=days)
        self.sudo().search([('state', 'in', ('done', 'cancelled')), ('write_date', '<', limit_date)],
                           limit=10000).unlink()

    @api.autovacuum
    def _gc_received_data(self):
        """ Forget the data received older than the retention setting; the jobs stay. """
        days = int(self.env['ir.config_parameter'].sudo().get_param('om_connector_base.received_keep_days') or 0) \
            or DEFAULT_RECEIVED_KEEP_DAYS
        limit_date = fields.Datetime.now() - timedelta(days=days)
        jobs = self.sudo().search([('received_kept', '=', True), ('received_date', '<', limit_date)], limit=10000)
        jobs._received_clear(note=_("Removed after %(days)s days.", days=days), reference=False)

import logging
from datetime import timezone

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

from ..tools.cron import commit_progress, cron_deadline

_logger = logging.getLogger(__name__)

INTERVAL_TYPES = [
    ('minutes', 'Minutes'),
    ('hours', 'Hours'),
    ('days', 'Days'),
    ('weeks', 'Weeks'),
    ('months', 'Months'),
]
RUNNER_XMLID = 'om_connector_base.ir_cron_om_connector_run_syncs'


def _interval(number, kind):
    return relativedelta(**{'days' if kind == 'weeks' else kind: number * 7 if kind == 'weeks' else number})


class OmConnectorSync(models.Model):
    """ A scheduled sync of a connection: import the new orders of a store every 15 minutes, send its
    stock… One line per connection and sync, as the connector declares them
    (``_connector_syncs``); its switch is the setting of the store that turns the sync on. One
    scheduled action of the engine runs the syncs that are due (no scheduled action per store). """
    _name = 'om.connector.sync'
    _description = 'Connector Scheduled Sync'
    _order = 'backend_model, backend_id, sequence, id'

    backend_model = fields.Char(string='Backend Model', required=True, index=True, readonly=True)
    backend_id = fields.Many2oneReference(string='Backend ID', model_field='backend_model', required=True,
                                          index=True, readonly=True)
    backend_name = fields.Char(string='Connection', compute='_compute_backend_name')
    company_id = fields.Many2one('res.company', required=True, index=True, readonly=True,
                                 default=lambda self: self.env.company)
    key = fields.Char(required=True, readonly=True)
    sequence = fields.Integer(default=10, readonly=True)
    name = fields.Char(string='Sync', compute='_compute_definition')
    enabled = fields.Boolean(string='On', compute='_compute_enabled', inverse='_inverse_enabled',
                             help="The setting of the connection that turns this sync on.")
    interval_number = fields.Integer(string='Every', default=1, required=True)
    interval_type = fields.Selection(INTERVAL_TYPES, string='Unit', default='days', required=True)
    last_run = fields.Datetime(string='Last Run', readonly=True, copy=False)
    next_run = fields.Datetime(string='Next Run', required=True, copy=False, default=fields.Datetime.now)

    _sql_constraints = [
        ('key_unique', 'unique (backend_model, backend_id, key)',
         "A connection has one line per sync."),
        ('positive_interval', 'CHECK (interval_number > 0)',
         "The interval must be positive."),
    ]

    @api.depends('backend_model', 'backend_id')
    def _compute_backend_name(self):
        for sync in self:
            backend = sync._backend()
            sync.backend_name = backend.sudo().display_name if backend else False

    @api.depends('backend_model', 'key')
    def _compute_definition(self):
        for sync in self:
            sync.name = sync._definition().get('label') or sync.key

    @api.depends('backend_model', 'backend_id', 'key')
    def _compute_enabled(self):
        for sync in self:
            backend, field = sync._backend(), sync._definition().get('field')
            sync.enabled = bool(backend[field]) if backend and field else bool(backend)

    def _inverse_enabled(self):
        for sync in self:
            backend, field = sync._backend(), sync._definition().get('field')
            if backend and field and bool(backend[field]) != sync.enabled:
                backend[field] = sync.enabled

    def _backend(self):
        self.ensure_one()
        if not self.backend_model or self.backend_model not in self.env or not self.backend_id:
            return None
        return self.env[self.backend_model].browse(self.backend_id).exists() or None

    def _definition(self):
        """ The dict of ``_connector_syncs`` of this line, or ``{}``. """
        self.ensure_one()
        model = self.env.get(self.backend_model) if self.backend_model else None
        if model is None or not hasattr(model, '_connector_syncs'):
            return {}
        return next((d for d in model._connector_syncs() if d['key'] == self.key), {})

    @api.model_create_multi
    def create(self, vals_list):
        syncs = super().create(vals_list)
        self._trigger_runner(min(syncs.mapped('next_run'), default=None))
        return syncs

    def write(self, vals):
        result = super().write(vals)
        if 'next_run' in vals or 'interval_number' in vals or 'interval_type' in vals:
            self._trigger_runner(min(self.mapped('next_run'), default=None))
        return result

    # ------------------------------------------------------------------
    # Lines of the connections
    # ------------------------------------------------------------------

    @api.model
    def _connector_ensure(self, backends):
        """ Create the missing lines of ``backends`` (records of one connection model), with the
        timings of the connector; the next run of a new line is the one of the same sync of another
        connection of the connector (they ran together), else now. """
        if not backends or not hasattr(backends, '_connector_syncs'):
            return self.browse()
        Sync = self.sudo()
        existing = {(s.backend_id, s.key) for s in Sync.search([('backend_model', '=', backends._name),
                                                                 ('backend_id', 'in', backends.ids)])}
        vals_list = []
        for sequence, definition in enumerate(backends._connector_syncs()):
            sibling = Sync.search([('backend_model', '=', backends._name), ('key', '=', definition['key'])],
                                  order='next_run', limit=1)
            for backend in backends:
                if (backend.id, definition['key']) in existing:
                    continue
                vals_list.append({
                    'backend_model': backend._name,
                    'backend_id': backend.id,
                    'company_id': (backend.company_id if 'company_id' in backend._fields and backend.company_id
                                   else self.env.company).id,
                    'key': definition['key'],
                    'sequence': sequence,
                    'interval_number': sibling.interval_number or definition.get('interval_number') or 1,
                    'interval_type': sibling.interval_type or definition.get('interval_type') or 'days',
                    'next_run': sibling.next_run or fields.Datetime.now(),
                })
        return Sync.create(vals_list)

    @api.model
    def _connector_take_over(self, backend_model):
        """ Give the scheduled syncs of the connections of ``backend_model`` to the engine, once: each
        connection gets the timings of the scheduled action of the connector that ran the sync until
        now (interval, next and last run, also when changed by hand); a scheduled action that was off
        (or deleted) turns the sync off (its setting) for every connection. The scheduled actions are
        then turned off, in the same transaction: the syncs never run twice, nor are missed. """
        param = f'om_connector_base.syncs_taken_over.{backend_model}'
        ICP = self.env['ir.config_parameter'].sudo()
        if ICP.get_param(param) or backend_model not in self.env:
            return self.browse()
        Backend = self.env[backend_model].sudo().with_context(active_test=False)
        backends = Backend.search([])
        crons = self.env['ir.cron'].sudo().with_context(active_test=False)
        self._connector_ensure(backends)
        syncs = self.sudo().search([('backend_model', '=', backend_model)])
        retired = crons.browse()
        for definition in Backend._connector_syncs():
            cron = self.env.ref(definition['cron'], raise_if_not_found=False) if definition.get('cron') else None
            lines = syncs.filtered(lambda s: s.key == definition['key'])
            if cron is None:
                if definition.get('cron'):
                    # deleted: nothing ran this sync
                    lines._connector_turn_off()
                continue
            cron = cron.sudo().with_context(active_test=False)
            lines.write({
                'interval_number': cron.interval_number,
                'interval_type': cron.interval_type,
                'next_run': cron.nextcall,
                'last_run': cron.lastcall,
            })
            if not cron.active:
                lines._connector_turn_off()
            retired |= cron
        retired.filtered('active').write({'active': False})
        ICP.set_param(param, '1')
        return syncs

    def _connector_turn_off(self):
        for sync in self:
            backend, field = sync._backend(), sync._definition().get('field')
            if backend and field and backend[field]:
                backend[field] = False
                if hasattr(backend, 'message_post'):
                    backend.message_post(body=_(
                        "The sync %(sync)s is off: its scheduled action was off before the update.", sync=sync.name))

    # ------------------------------------------------------------------
    # Runner
    # ------------------------------------------------------------------

    @api.model
    def _connector_backend_models(self):
        """ The connection models (they inherit ``om.connector.backend.mixin``). """
        return self.env['om.connector.operation.wizard']._connector_backend_models()

    def _next_after(self, now):
        """ The next run after ``now``: the next run plus the interval, as many times as needed, in
        the timezone of the user running the syncs (a daily sync keeps its hour), as the scheduled
        actions of Odoo do. """
        self.ensure_one()
        interval = _interval(self.interval_number, self.interval_type)
        nextcall = self.next_run or now
        while nextcall <= now:
            nextcall = fields.Datetime.context_timestamp(self, nextcall)
            nextcall += interval
            nextcall = nextcall.astimezone(timezone.utc).replace(tzinfo=None)
        return nextcall

    def _connector_old_cron_active(self):
        """ The scheduled action of the connector still runs this sync (the connector is not updated
        yet): the engine leaves it to it. """
        self.ensure_one()
        xmlid = self._definition().get('cron')
        cron = self.env.ref(xmlid, raise_if_not_found=False) if xmlid else None
        return bool(cron and cron.sudo().active)

    def _connector_run(self, now):
        """ Run the sync for its connection (when the connection is active and the sync on), and plan
        the next run. """
        self.ensure_one()
        backend = self._backend()
        definition = self._definition()
        method = definition.get('method')
        vals = {'next_run': self._next_after(now)}
        field = definition.get('field')
        if backend and method and (not field or backend[field]) \
                and ('active' not in backend._fields or backend.active):
            try:
                with self.env.cr.savepoint():
                    getattr(backend.sudo(), method)()
            except Exception:
                _logger.exception("Connector sync %s of %s failed", self.key, backend.display_name)
            vals['last_run'] = now
        self.write(vals)

    @api.model
    def _cron_run_syncs(self):
        """ Run the scheduled syncs that are due, then wake up again at the next one. """
        Sync = self.sudo()
        for model in self._connector_backend_models():
            backends = self.env[model].sudo().search([])
            Sync._connector_ensure(backends)
        now = fields.Datetime.now()
        due = Sync.search([('next_run', '<=', now)], order='next_run, id')
        in_cron = bool(self.env.context.get('ir_cron_progress_id'))
        env = self.with_context(**cron_deadline()).env
        for index, sync in enumerate(due):
            if sync._connector_old_cron_active():
                continue
            sync._connector_run(now)
            if in_cron and not commit_progress(env, 1, len(due) - index - 1):
                break
        upcoming = Sync.search([('next_run', '>', now)], order='next_run', limit=1)
        self._trigger_runner(upcoming.next_run)

    @api.model
    def _trigger_runner(self, at=None):
        """ Wake the runner at ``at`` (a sync is due then), once per moment. """
        if not at:
            return
        cron = self.env.ref(RUNNER_XMLID, raise_if_not_found=False)
        if not cron:
            return
        cron = cron.sudo()
        if not self.env['ir.cron.trigger'].sudo().search_count([('cron_id', '=', cron.id), ('call_at', '=', at)],
                                                                 limit=1):
            cron._trigger(at)

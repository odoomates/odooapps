from datetime import datetime, time

import pytz
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

BACKEND_MIXIN = 'om.connector.backend.mixin'


class OmConnectorOperationWizard(models.TransientModel):
    """ Run one operation of a connection (a store, a site…) when needed:
    test the connection, import the orders of a date range, send the stock…

    The operations come from the connection (``_connector_operations``) and
    run through it (``_connector_run_operation``): each connector queues its
    own jobs. """
    _name = 'om.connector.operation.wizard'
    _description = 'Run an Operation'

    step = fields.Selection([
        ('store', 'Store'),
        ('operation', 'Operation'),
        ('result', 'Result'),
    ], default='store', required=True)
    backend_model_id = fields.Many2one(
        'ir.model', string='Connector', ondelete='cascade',
        domain=lambda self: [('model', 'in', self._connector_backend_models())])
    backend_model = fields.Char(related='backend_model_id.model')
    connector_fixed = fields.Boolean(help="Opened from the menu of a connector: its stores only.")
    backend_ref = fields.Reference(selection='_selection_backend_ref', string='Store')
    backend_name = fields.Char(string='Store Name', compute='_compute_backend_name')
    line_ids = fields.One2many('om.connector.operation.wizard.line', 'wizard_id')
    operation_id = fields.Many2one('om.connector.operation.wizard.line', string='Operation',
                                   domain="[('wizard_id', '=', id)]")
    operation_name = fields.Char(related='operation_id.name', string='Operation Name')
    operation_help = fields.Char(related='operation_id.help')
    supports_range = fields.Boolean(related='operation_id.supports_range')
    date_from = fields.Date(string='From', help="First day of the range, included.")
    date_to = fields.Date(string='To', help="Last day of the range, included.")
    date_field = fields.Selection([
        ('updated', 'Last update'),
        ('created', 'Creation'),
    ], string='Dates Of', default='updated', required=True,
        help="Last update: the records created or changed in the range. Creation: the records created in the range.")
    result_state = fields.Selection([('success', 'Success'), ('failure', 'Failure'), ('queued', 'Queued')])
    result_message = fields.Html(readonly=True, sanitize=False)
    job_ids = fields.Many2many('om.connector.job', string='Jobs')
    job_count = fields.Integer(compute='_compute_job_count')

    # ------------------------------------------------------------
    # CONNECTORS
    # ------------------------------------------------------------

    @api.model
    def _connector_backend_models(self):
        """ The models of the connections of the installed connectors: the
        models that inherit the backend mixin. """
        children = self.env.registry[BACKEND_MIXIN]._inherit_children
        return sorted(name for name in children
                      if name in self.env and not self.env[name]._abstract and not self.env[name]._transient)

    @api.model
    def _selection_backend_ref(self):
        return [(name, self.env['ir.model']._get(name).name) for name in self._connector_backend_models()]

    @api.depends('backend_ref')
    def _compute_backend_name(self):
        for wizard in self:
            wizard.backend_name = wizard.backend_ref.display_name if wizard.backend_ref else False

    @api.depends('job_ids')
    def _compute_job_count(self):
        for wizard in self:
            wizard.job_count = len(wizard.job_ids)

    @api.onchange('backend_model_id')
    def _onchange_backend_model_id(self):
        if self.backend_ref and self.backend_ref._name != self.backend_model:
            self.backend_ref = False

    def _backend(self):
        """ The chosen connection, checked: of a connector, readable by the user. """
        self.ensure_one()
        backend = self.backend_ref
        if not backend or backend._name not in self._connector_backend_models() or not backend.exists():
            raise UserError(_("Choose a store."))
        backend.check_access('read')
        return backend

    @api.model
    def _user_may_run(self, operation):
        groups = operation.get('groups')
        return not groups or self.env.user.has_groups(groups)

    # ------------------------------------------------------------
    # OPEN
    # ------------------------------------------------------------

    @api.model
    def _action_open(self, backend_model=None):
        """ Open the wizard: for the connections of ``backend_model`` (the menu
        of a connector), or of every connector. The connection given in the
        context (``active_model``, ``active_id``), or the only one there is, is
        chosen at once. """
        models_ = self._connector_backend_models()
        if backend_model and backend_model not in models_:
            raise UserError(_("No connector %(model)s.", model=backend_model))
        context = self.env.context
        backend = self.env[BACKEND_MIXIN]
        if context.get('active_model') in models_ and context.get('active_id') \
                and (not backend_model or context['active_model'] == backend_model):
            backend = self.env[context['active_model']].browse(context['active_id']).exists()
        if not backend:
            candidates = [backend_model] if backend_model else models_
            readable = [self.env[name].search([], limit=2) for name in candidates
                        if self.env[name].has_access('read')]
            readable = [records for records in readable if records]
            if len(readable) == 1 and len(readable[0]) == 1:
                backend = readable[0]
        model_name = backend._name if backend else backend_model
        wizard = self.create({
            'backend_model_id': self.env['ir.model']._get(model_name).id if model_name else False,
            'connector_fixed': bool(backend_model),
            'backend_ref': f'{backend._name},{backend.id}' if backend else False,
        })
        if backend:
            wizard._load_operations()
        return wizard._reopen()

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Run an Operation"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'dialog_size': 'large'},
        }

    def _load_operations(self):
        """ The operations of the chosen connection this user may run. """
        self.ensure_one()
        backend = self._backend()
        self.line_ids.unlink()
        lines = self.env['om.connector.operation.wizard.line'].create([{
            'wizard_id': self.id,
            'sequence': sequence,
            'key': operation['key'],
            'name': operation['label'],
            'help': operation.get('help'),
            'supports_range': operation.get('supports_range', False),
            'run_now': operation.get('run_now', False),
        } for sequence, operation in enumerate(backend._connector_operations())
            if self._user_may_run(operation)])
        if not lines:
            raise UserError(_("You may run no operation of %(store)s.", store=backend.display_name))
        self.write({'step': 'operation', 'operation_id': lines[0].id, 'result_state': False,
                    'result_message': False, 'job_ids': [fields.Command.clear()]})

    # ------------------------------------------------------------
    # STEPS
    # ------------------------------------------------------------

    def action_store_chosen(self):
        self.ensure_one()
        self._load_operations()
        return self._reopen()

    def action_change_store(self):
        self.ensure_one()
        self.write({'step': 'store', 'operation_id': False})
        return self._reopen()

    def action_run_another(self):
        self.ensure_one()
        self.write({'step': 'operation', 'result_state': False, 'result_message': False,
                    'job_ids': [fields.Command.clear()]})
        return self._reopen()

    def _range_bounds(self):
        """ ``(date_from, date_to)`` in UTC: from the start of the first day to
        the end of the last day, in the timezone of the user. """
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_("The range ends before it starts: To is before From."))
        tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')

        def utc(day, moment):
            return tz.localize(datetime.combine(day, moment)).astimezone(pytz.utc).replace(tzinfo=None)

        return (utc(self.date_from, time.min) if self.date_from else None,
                utc(self.date_to, time.max.replace(microsecond=0)) if self.date_to else None)

    def action_run(self):
        self.ensure_one()
        backend = self._backend()
        line = self.operation_id
        if not line:
            raise UserError(_("Choose an operation."))
        operation = next((op for op in backend._connector_operations() if op['key'] == line.key), None)
        if not operation:
            raise UserError(_("%(store)s has no operation %(operation)s.", store=backend.display_name,
                              operation=line.name))
        if not self._user_may_run(operation):
            raise AccessError(_("You are not allowed to run %(operation)s on %(store)s.",
                                operation=line.name, store=backend.display_name))
        if operation.get('opens'):
            # a window of its own (another wizard of the connection), in place of this one
            return backend._connector_run_operation(line.key)
        date_from = date_to = None
        if operation.get('supports_range'):
            date_from, date_to = self._range_bounds()
        if operation.get('run_now'):
            try:
                result = backend._connector_run_operation(line.key)
            except UserError as e:
                result = {'success': False, 'message': str(e)}
            success = bool(result.get('success'))
            message = result.get('message') or ''
            if not isinstance(message, Markup):
                # a plain text gets the mark of the result; a connector's html has its own
                message = Markup('<div class="text-%s"><b>%s</b> %s</div>') % (
                    'success' if success else 'danger', '✓' if success else '✗', message)
            self.write({
                'step': 'result',
                'result_state': 'success' if success else 'failure',
                'result_message': message,
                'job_ids': [fields.Command.clear()],
            })
            return self._reopen()
        jobs = backend._connector_run_operation(line.key, date_from=date_from, date_to=date_to,
                                                by=self.date_field)
        jobs = jobs or self.env['om.connector.job']
        queued = jobs.filtered(lambda j: j.state == 'pending')
        lines = [_("%(count)s job(s) queued.", count=len(queued))]
        if len(jobs) > len(queued):
            lines.append(_("%(count)s already imported and unchanged: skipped.", count=len(jobs) - len(queued)))
        if not jobs:
            lines = [_("Nothing to do: no record matches.")]
        self.write({
            'step': 'result',
            'result_state': 'queued',
            'result_message': Markup('<br/>').join(lines),
            'job_ids': [fields.Command.set(jobs.ids)],
        })
        return self._reopen()

    def action_open_jobs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_connector_base.om_connector_job_action')
        action['domain'] = [('id', 'in', self.job_ids.ids)]
        action['context'] = {}
        action['display_name'] = _("Jobs of %(operation)s", operation=self.operation_id.name)
        return action


class OmConnectorOperationWizardLine(models.TransientModel):
    """ An operation the chosen connection offers. """
    _name = 'om.connector.operation.wizard.line'
    _description = 'Operation of a Connection'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('om.connector.operation.wizard', required=True, ondelete='cascade')
    sequence = fields.Integer()
    key = fields.Char(required=True)
    name = fields.Char(required=True)
    help = fields.Char()
    supports_range = fields.Boolean()
    run_now = fields.Boolean()

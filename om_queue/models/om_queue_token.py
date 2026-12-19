from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

STATES = [
    ('waiting', "Waiting"),
    ('called', "Called"),
    ('serving', "Serving"),
    ('done', "Done"),
    ('no_show', "No-Show"),
    ('cancelled', "Cancelled"),
]

# the states a token may come from, for each state it goes to
TRANSITIONS = {
    'waiting': ('called', 'serving', 'no_show'),
    'called': ('waiting', 'called'),
    'serving': ('called',),
    'done': ('called', 'serving'),
    'no_show': ('called',),
    'cancelled': ('waiting', 'called'),
}


class OmQueueToken(models.Model):
    _name = 'om.queue.token'
    _description = "Queue Token"
    _order = 'id desc'
    _rec_names_search = ['name', 'partner_id', 'origin']

    # also the order of Call Next: priority tokens, high priority services, first come first served
    _waiting_order = 'priority desc, service_priority desc, queued_at, id'

    name = fields.Char(string="Number", required=True, readonly=True, copy=False, default="/", index='trigram')
    number = fields.Integer(
        string="Number of the Day", readonly=True, copy=False, help="The number without the prefix.")
    service_id = fields.Many2one(
        'om.queue.service', required=True, index=True, ondelete='restrict')
    service_priority = fields.Selection(related='service_id.priority', string="Priority of the Service", store=True)
    queue_id = fields.Many2one(related='service_id.queue_id', store=True, index=True)
    company_id = fields.Many2one(related='service_id.company_id', store=True, index=True)
    state = fields.Selection(STATES, string="Status", required=True, default='waiting', index=True, readonly=True)
    partner_id = fields.Many2one('res.partner', string="Customer", index='btree_not_null')
    phone = fields.Char()
    priority = fields.Boolean(help="Called before the other tokens: elderly, pregnant, urgent...")
    note = fields.Char()
    origin = fields.Char(string="Source", help="What the token is for, such as the reference of a document.")
    date = fields.Date(
        string="Day", readonly=True, index=True, help="The day of the number, in the time zone of the queue.")
    issued_at = fields.Datetime(readonly=True, default=fields.Datetime.now)
    queued_at = fields.Datetime(
        readonly=True, default=fields.Datetime.now,
        help="Since when the token waits for its service: the order of the queue.")
    called_at = fields.Datetime(readonly=True, copy=False)
    served_at = fields.Datetime(string="Started At", readonly=True, copy=False)
    done_at = fields.Datetime(string="Closed At", readonly=True, copy=False)
    counter_id = fields.Many2one(
        'om.queue.counter', readonly=True, index='btree_not_null', copy=False,
        help="The counter that called the token; for a waiting token, the only counter that may call it.")
    called_by = fields.Many2one('res.users', readonly=True, copy=False)
    call_count = fields.Integer(string="Calls", readonly=True, copy=False)
    wait_minutes = fields.Float(
        string="Waiting Minutes", readonly=True, aggregator='avg', copy=False,
        help="Minutes between the issue and the first call.")
    service_minutes = fields.Float(
        readonly=True, aggregator='avg', copy=False,
        help="Minutes between the call and the end of the service.")

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        restarted = self.env['om.queue.service']
        services = self.env['om.queue.service'].browse(
            [vals['service_id'] for vals in vals_list if vals.get('service_id')])
        for vals in vals_list:
            service = services.browse(vals.get('service_id')).exists()
            if not service:
                continue
            today = service.queue_id._today()
            number, is_restart = service._next_number(today)
            if is_restart:
                restarted |= service
            vals.update({
                'number': number,
                'name': f"{service.prefix}-{number:03d}" if service.prefix else f"{number:03d}",
                'date': today,
                'state': 'waiting',
            })
        if restarted:
            # a new day: the numbers start again, the tokens of the days before are closed as the queue says
            leftovers = self.sudo().search([
                ('service_id', 'in', restarted.ids), ('state', 'in', ('waiting', 'called', 'serving')),
            ])
            finish = leftovers.filtered(
                lambda token: token.state == 'serving' and token.queue_id.leftover_policy == 'finish_serving')
            finish._set_state('done', check=False)
            (leftovers - finish)._set_state('cancelled', check=False)
        tokens = super().create(vals_list)
        tokens.queue_id._notify_display()
        return tokens

    def write(self, vals):
        if 'state' in vals and not self.env.context.get('om_queue_state'):
            raise UserError(self.env._("The status of a token changes with the buttons of the counter screen."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_open(self):
        if any(token.state in ('called', 'serving') for token in self):
            raise UserError(self.env._("A token that is at a counter cannot be deleted. Close it first."))

    # ------------------------------------------------------------------
    # States
    # ------------------------------------------------------------------

    def _set_state(self, state, check=True, **values):
        """ The only way a token changes its status: from the states allowed in TRANSITIONS. """
        if check:
            for token in self:
                if token.state not in TRANSITIONS[state]:
                    raise UserError(self.env._(
                        "Token %(number)s is %(current)s: it cannot become %(new)s.",
                        number=token.name,
                        current=dict(token._fields['state']._description_selection(self.env))[token.state],
                        new=dict(token._fields['state']._description_selection(self.env))[state],
                    ))
        now = fields.Datetime.now()
        for token in self:
            token_values = {'state': state, **values}
            if state == 'serving' and not token.served_at:
                token_values['served_at'] = now
            if state in ('done', 'no_show', 'cancelled'):
                token_values['done_at'] = now
                if state == 'done' and token.called_at:
                    token_values['service_minutes'] = (now - (token.served_at or token.called_at)).total_seconds() / 60
            token.with_context(om_queue_state=True).write(token_values)
        self.queue_id._notify_display()
        return True

    def _call(self, counter):
        """ The counter calls the token: the display flashes it and says it. """
        self.ensure_one()
        if self.state != 'waiting':
            raise UserError(self.env._("Token %s is not waiting: use Recall to call it again.", self.name))
        now = fields.Datetime.now()
        values = {
            'counter_id': counter.id, 'called_by': self.env.uid, 'called_at': now,
            'call_count': self.call_count + 1,
        }
        if not self.wait_minutes:
            values['wait_minutes'] = (now - self.issued_at).total_seconds() / 60
        self._set_state('called', **values)
        self.queue_id._notify_display(self._call_values())
        self._on_call()

    def _recall(self, counter):
        """ Call the token again: it did not come yet. """
        self.ensure_one()
        if self.state != 'called':
            raise UserError(self.env._("Only a called token can be called again."))
        self._set_state('called', counter_id=counter.id, call_count=self.call_count + 1)
        self.queue_id._notify_display(self._call_values())
        self._on_call()

    def _transfer(self, service, counter=None):
        """ Send the token to another service or counter: it waits there before the tokens issued after it. """
        self.ensure_one()
        if service.queue_id != self.queue_id or (counter and counter.queue_id != self.queue_id):
            raise UserError(self.env._("A token is transferred inside its queue only."))
        if self.state not in ('waiting', 'called', 'serving'):
            raise UserError(self.env._("Token %s is closed: it cannot be transferred.", self.name))
        self._set_state('waiting', check=False, service_id=service.id, counter_id=counter.id if counter else False)

    def _on_call(self):
        """ Hook for the modules that tell the customer about the call, by text message for example. """

    def _call_values(self):
        """ The call as the display announces it: a number and a counter, never a name. """
        self.ensure_one()
        return {'id': self.id, 'number': self.name, 'counter': self.counter_id.name or '', 'calls': self.call_count}

    # ------------------------------------------------------------------
    # Buttons of the form
    # ------------------------------------------------------------------

    def action_cancel(self):
        self._set_state('cancelled')

    def action_requeue(self):
        """ A customer who missed the call comes back: the token waits again, in its place. """
        for token in self:
            if token.state != 'no_show':
                raise UserError(self.env._("Only a no-show token goes back to the queue."))
            token._set_state('waiting', check=False, counter_id=False)

    def action_print(self):
        return self.env.ref('om_queue.action_report_om_queue_token').report_action(self)

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------

    def _screen_values(self):
        """ For the counter and reception screens, internal users only. """
        self.ensure_one()
        return {
            'id': self.id,
            'number': self.name,
            'state': self.state,
            'service': self.service_id.name,
            'service_id': self.service_id.id,
            'color': self.service_id.color,
            'counter': self.counter_id.name or '',
            'partner': self.partner_id.name or '',
            'phone': self.phone or '',
            'priority': self.priority,
            'note': self.note or '',
            'origin': self.origin or '',
            'issued_at': fields.Datetime.to_string(self.issued_at),
            'called_at': fields.Datetime.to_string(self.called_at) if self.called_at else False,
            'calls': self.call_count,
        }

    def _display_values(self, lang_env):
        """ For the public display: a number, a service and a counter. """
        self.ensure_one()
        return {
            'id': self.id,
            'number': self.name,
            'spoken': self._spoken(lang_env),
            'service': self.service_id.with_env(lang_env).name,
            'color': self.service_id.color,
            'counter': self.counter_id.with_env(lang_env).name or '',
            'state': self.state,
            'calls': self.call_count,
            'called_at': fields.Datetime.to_string(self.called_at) if self.called_at else False,
        }

    def _spoken(self, lang_env):
        """ What the voice says: "Token A 12, Counter 3". The number without its zeros reads better. """
        number = ' '.join(filter(None, [self.service_id.prefix, str(self.number)]))
        return lang_env._("Token %(number)s, %(counter)s", number=number,
                          counter=self.counter_id.with_env(lang_env).name or '')

    def _waiting_ahead(self):
        """ The tokens before this one for its service, for the ticket. """
        self.ensure_one()
        if self.state != 'waiting':
            return 0
        return self.search_count(
            self.queue_id._token_domain()
            & Domain('state', '=', 'waiting')
            & Domain('service_id', '=', self.service_id.id)
            & Domain('queued_at', '<', self.queued_at))

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import SQL


class OmQueueCounter(models.Model):
    _name = 'om.queue.counter'
    _description = "Queue Counter"
    _order = 'queue_id, sequence, id'

    name = fields.Char(required=True, translate=True, help="Shown on the display: Counter 3, Room 2, Desk B...")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    queue_id = fields.Many2one('om.queue', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='queue_id.company_id', store=True, index=True)
    service_ids = fields.Many2many(
        'om.queue.service', 'om_queue_counter_service_rel', 'counter_id', 'service_id', string="Services",
        domain="[('queue_id', '=', queue_id)]", help="The services this counter calls. Empty: all of the queue.")
    user_id = fields.Many2one(
        'res.users', string="Current User", copy=False,
        help="Who works at the counter now. Set from the counter screen.")
    token_id = fields.Many2one('om.queue.token', string="Current Token", compute='_compute_token_id')

    @api.constrains('service_ids', 'queue_id')
    def _check_service_ids(self):
        for counter in self:
            if counter.service_ids.queue_id - counter.queue_id:
                raise ValidationError(
                    self.env._("The services of the counter %s belong to another queue.", counter.name))

    def _compute_token_id(self):
        for counter in self:
            counter.token_id = counter._current_token()

    def _current_token(self):
        """ The token at the counter now, read from the database: it changes with every button. """
        self.ensure_one()
        return self.env['om.queue.token'].search(
            [('counter_id', '=', self.id), ('state', 'in', ('called', 'serving'))],
            order='called_at desc, id desc', limit=1)

    def _services(self):
        self.ensure_one()
        return self.service_ids or self.queue_id.service_ids

    def _waiting_domain(self):
        """ The tokens this counter may call: its services, and those transferred to it or to no counter. """
        self.ensure_one()
        return (
            self.queue_id._token_domain()
            & Domain('state', '=', 'waiting')
            & Domain('service_id', 'in', self._services().ids)
            & (Domain('counter_id', '=', False) | Domain('counter_id', '=', self.id))
        )

    def _next_token(self):
        """ The token Call Next takes, locked: two counters pressing at once never call the same one. """
        self.ensure_one()
        Token = self.env['om.queue.token']
        query = Token._search(self._waiting_domain(), order=Token._waiting_order, limit=1)
        self.env.flush_all()
        self.env.cr.execute(SQL("%s FOR UPDATE SKIP LOCKED", query.select()))
        row = self.env.cr.fetchone()
        return Token.browse(row[0] if row else ())

    def _check_counter(self):
        """ The counter users read the counters and do everything else through the methods below. """
        self.ensure_one()
        self.check_access('read')
        self.env['om.queue.token'].check_access('write')
        return self

    def take(self):
        """ The user works at this counter now. """
        counter = self._check_counter()
        counter.sudo().user_id = self.env.user
        return counter.get_counter_data()

    def call_next(self):
        """ Call the next token, after closing the one still at the counter. """
        counter = self._check_counter()
        current = counter._current_token()
        if current:
            current._set_state('done')
        token = counter._next_token()
        if token:
            token._call(counter)
        return counter.get_counter_data()

    def get_counter_data(self):
        counter = self._check_counter()
        Token = self.env['om.queue.token']
        current = counter._current_token()
        waiting = Token.search(counter._waiting_domain(), order=Token._waiting_order)
        return {
            'counter': {
                'id': counter.id, 'name': counter.name, 'user': counter.user_id.name or '',
                'is_mine': counter.user_id == self.env.user,
                'services': [service.display_name for service in counter._services()],
            },
            'queue': {'id': counter.queue_id.id, 'name': counter.queue_id.name,
                      'channel': counter.queue_id.sudo().access_token},
            'token': current._screen_values() if current else False,
            'waiting': [token._screen_values() for token in waiting],
            'services': [{'id': service.id, 'name': service.display_name}
                         for service in counter.queue_id.service_ids],
            'counters': [{'id': other.id, 'name': other.name}
                         for other in counter.queue_id.counter_ids if other != counter],
            'done_today': Token.search_count(
                counter.queue_id._token_domain()
                & Domain('counter_id', '=', counter.id)
                & Domain('state', '=', 'done')),
        }

    def token_action(self, token_id, action, service_id=False, counter_id=False):
        """ Recall, start, done, no-show or transfer the token at the counter. """
        counter = self._check_counter()
        token = self.env['om.queue.token'].browse(int(token_id)).exists()
        if not token or token.queue_id != counter.queue_id:
            raise UserError(self.env._("This token is not in the queue of the counter."))
        if action == 'recall':
            token._recall(counter)
        elif action == 'start':
            token._set_state('serving')
        elif action == 'done':
            token._set_state('done')
        elif action == 'no_show':
            token._set_state('no_show')
        elif action == 'call':
            self.env.cr.execute(SQL("SELECT id FROM om_queue_token WHERE id = %s FOR UPDATE", token.id))
            token.invalidate_recordset(['state'])
            if not token.filtered_domain(counter._waiting_domain()):
                raise UserError(self.env._("Token %s is no longer waiting for this counter.", token.name))
            current = counter._current_token()
            if current and current != token:
                current._set_state('done')
            token._call(counter)
        elif action == 'transfer':
            service = self.env['om.queue.service'].browse(int(service_id)) if service_id else token.service_id
            to_counter = self.env['om.queue.counter'].browse(int(counter_id)) if counter_id else None
            token._transfer(service, to_counter)
        else:
            raise UserError(self.env._("Unknown action %s.", action))
        return counter.get_counter_data()

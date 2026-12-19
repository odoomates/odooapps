import math

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL


class OmQueueService(models.Model):
    _name = 'om.queue.service'
    _description = "Queue Service"
    _order = 'queue_id, sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    queue_id = fields.Many2one('om.queue', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='queue_id.company_id', store=True, index=True)
    prefix = fields.Char(
        size=4, help="Put before the number of the tokens of this service: A gives A-001, A-002...")
    priority = fields.Selection(
        [('0', "Normal"), ('1', "High")], default='0', required=True,
        help="Call Next takes the priority tokens first, then the services with a high priority, then the "
             "tokens in the order they were issued.")
    service_minutes = fields.Float(
        string="Minutes per Token", default=5,
        help="Minutes a counter needs for one token: gives the estimated wait at the reception and on the ticket.")
    color = fields.Integer()
    last_number = fields.Integer(readonly=True, copy=False, help="The last number issued.")
    last_date = fields.Date(readonly=True, copy=False, help="The day of the last number issued.")
    counter_ids = fields.Many2many(
        'om.queue.counter', 'om_queue_counter_service_rel', 'service_id', 'counter_id', string="Counters",
        help="The counters that call this service. A counter without any service calls them all.")
    waiting_count = fields.Integer(string="Waiting", compute='_compute_waiting_count')

    _check_service_minutes = models.Constraint(
        'CHECK(service_minutes >= 0)', "The average service time cannot be negative.",
    )

    @api.depends('queue_id')
    def _compute_waiting_count(self):
        for service in self:
            queue = service.queue_id
            service.waiting_count = queue and self.env['om.queue.token'].search_count(
                queue._token_domain() & Domain('service_id', '=', service.id) & Domain('state', '=', 'waiting'))

    @api.depends('name', 'prefix')
    def _compute_display_name(self):
        for service in self:
            service.display_name = f"{service.prefix} - {service.name}" if service.prefix else service.name

    def _next_number(self, today):
        """ The next number of the service, locked: two receptions at the same time never get the same one.

        :return: (number, restarted): restarted is True for the first number of a new day
        """
        self.ensure_one()
        self.env.cr.execute(SQL(
            "SELECT last_number, last_date FROM om_queue_service WHERE id = %s FOR UPDATE", self.id))
        last_number, last_date = self.env.cr.fetchone()
        restarted = bool(self.queue_id.reset_daily and last_date != today)
        number = 1 if restarted else (last_number or 0) + 1
        self.env.cr.execute(SQL(
            "UPDATE om_queue_service SET last_number = %s, last_date = %s WHERE id = %s", number, today, self.id))
        self.invalidate_recordset(['last_number', 'last_date'])
        return number, restarted

    def _counters(self):
        """ The counters that call this service. """
        self.ensure_one()
        return self.queue_id.counter_ids.filtered(
            lambda counter: not counter.service_ids or self in counter.service_ids)

    def _estimated_wait(self, ahead):
        """ Minutes before a new token of the service is called, with the counters sharing the work. """
        self.ensure_one()
        counters = len(self._counters()) or 1
        return math.ceil(ahead * self.service_minutes / counters)

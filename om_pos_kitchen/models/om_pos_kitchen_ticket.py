from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

from .om_pos_kitchen_screen import OLD_HOURS

KEEP_TAPS_DAYS = 2


class OmPosKitchenTicket(models.Model):
    """ A card of a kitchen screen: what one order asks of one screen. The texts are copied from the order, so
    that the kitchen reads them without rights on the orders and keeps them when an order is deleted. """
    _name = 'om.pos.kitchen.ticket'
    _description = "Kitchen Order"
    _order = 'id'

    name = fields.Char(string="Order Number")
    screen_id = fields.Many2one('om.pos.kitchen.screen', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='screen_id.company_id', store=True)
    order_id = fields.Many2one('pos.order', index='btree_not_null', ondelete='set null')
    config_id = fields.Many2one('pos.config', string="Point of Sale", ondelete='set null')
    label = fields.Char(string="Order Name")
    waiter = fields.Char()
    service = fields.Char(help="Eat in, takeaway, delivery...")
    preset_time = fields.Datetime(string="Wanted For")
    note = fields.Char(string="Internal Note")
    customer_note = fields.Char()
    line_ids = fields.One2many('om.pos.kitchen.line', 'ticket_id', string="Dishes")
    is_open = fields.Boolean(compute='_compute_is_open', store=True)
    finish_date = fields.Datetime(compute='_compute_is_open', store=True)

    _open_idx = models.Index('(screen_id) WHERE is_open IS TRUE')

    @api.depends('line_ids.is_open', 'line_ids.stage_date')
    def _compute_is_open(self):
        for ticket in self:
            ticket.is_open = any(ticket.line_ids.mapped('is_open'))
            ticket.finish_date = False if ticket.is_open else max(
                ticket.line_ids.filtered('stage_date').mapped('stage_date'), default=False)

    def _filtered_old(self):
        limit = fields.Datetime.now() - timedelta(hours=OLD_HOURS)
        return self.filtered(lambda ticket: max(
            [line.sent_date for line in ticket.line_ids] + [ticket.preset_time or ticket.create_date]) < limit)

    def _finish(self):
        """ Everything that is still open on these cards is done. """
        now = fields.Datetime.now()
        for ticket in self:
            ticket.line_ids.filtered('is_open').write({
                'stage_id': ticket.screen_id.stage_ids[-1:].id, 'stage_date': now, 'done': True,
                'cancelled': 0, 'highlight': False,
            })
        self._kitchen_changed()

    def _kitchen_changed(self, ready_lines=None):
        """ Refresh the screens that show these cards, and the state of the orders in the Point of Sale. """
        self.env['om.pos.kitchen.screen']._notify_tickets(self)
        self.order_id._om_kitchen_notify_pos(ready_lines)

    def _display_label(self):
        """ What the kitchen and the waiter call this order. """
        self.ensure_one()
        return self.label or self.env._("Order %s", self.name or self.id)

    def _kitchen_data(self):
        return [ticket._ticket_data() for ticket in self]

    def _ticket_data(self):
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name or '',
            'label': self._display_label(),
            'config': self.config_id.name or '',
            'waiter': self.waiter or '',
            'service': self.service or '',
            'preset_time': fields.Datetime.to_string(self.preset_time) or False,
            'note': self.note or '',
            'customer_note': self.customer_note or '',
            'finish_date': fields.Datetime.to_string(self.finish_date) or False,
            'lines': [line._line_data() for line in self.line_ids if line.quantity > 0 or line.cancelled > 0],
        }


class OmPosKitchenLine(models.Model):
    """ A dish on a card. It follows one preparation line of the Point of Sale (key 'prep:uuid'), or the part of
    a paid order line that was never sent before the payment (key 'line:uuid'). """
    _name = 'om.pos.kitchen.line'
    _description = "Kitchen Dish"
    _order = 'course_sequence, sequence, id'

    ticket_id = fields.Many2one('om.pos.kitchen.ticket', required=True, index=True, ondelete='cascade')
    screen_id = fields.Many2one('om.pos.kitchen.screen', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='screen_id.company_id', store=True)
    source_key = fields.Char(required=True)
    sent_quantity = fields.Float(help="Technical: quantity of the preparation line when it was last read.")
    product_id = fields.Many2one('product.product', ondelete='set null')
    category_id = fields.Many2one('pos.category', ondelete='set null')
    sequence = fields.Integer()
    name = fields.Char(required=True)
    attributes = fields.Char()
    combo = fields.Char()
    note = fields.Char(string="Internal Note")
    customer_note = fields.Char()
    course = fields.Char()
    course_sequence = fields.Integer()
    on_hold = fields.Boolean(help="The course of this dish is not fired yet.")
    quantity = fields.Float(help="What the kitchen has to make.")
    cancelled = fields.Float(help="Cancelled, and not yet acknowledged in the kitchen.")
    highlight = fields.Boolean(string="New or Changed")
    stage_id = fields.Many2one('om.pos.kitchen.stage', ondelete='set null')
    stage_date = fields.Datetime()
    sent_date = fields.Datetime(default=fields.Datetime.now, required=True)
    done = fields.Boolean()
    ready_date = fields.Datetime(
        help="When the dish was ready. Empty when nobody said so: a dish cleared from the screen has no time.")
    ready_minutes = fields.Float(string="Minutes to Ready")
    is_timed = fields.Boolean(
        string="Time Measured", help="Not for an order wanted later, nor for a course made before it was fired.")
    is_late = fields.Boolean(string="Late")
    stage_minutes = fields.Json(help="Technical: minutes spent in each stage, by stage id.")
    is_open = fields.Boolean(compute='_compute_is_open', store=True)

    _source_uniq = models.Constraint('UNIQUE(screen_id, source_key)', "This dish is already on the screen.")
    _ready_idx = models.Index('(screen_id, ready_date) WHERE ready_date IS NOT NULL')

    @api.depends('quantity', 'cancelled', 'done')
    def _compute_is_open(self):
        for line in self:
            line.is_open = line.cancelled > 0 or (line.quantity > 0 and not line.done)

    def _set_stage(self, stage, moment, keep_highlight=False):
        """ Put a dish in another stage of its screen, and measure how long it took to get there. """
        self.ensure_one()
        stages = self.screen_id.stage_ids
        last_stage = stages[-1:]
        ready_stage = stages.filtered('is_ready')[:1] or last_stage
        started = self.stage_date or self.sent_date
        if not self.on_hold:
            started = max(started, self.sent_date)
        moment = max(moment, started)
        vals = {
            'stage_id': stage.id, 'stage_date': moment, 'done': stage == last_stage,
            'highlight': self.highlight and keep_highlight,
        }
        if self.stage_id and not self.done and not self.on_hold:
            minutes = dict(self.stage_minutes or {})
            key = str(self.stage_id.id)
            minutes[key] = minutes.get(key, 0) + (moment - started).total_seconds() / 60
            vals['stage_minutes'] = minutes
        if stage._is_before(ready_stage):
            vals.update(ready_date=False, ready_minutes=0, is_timed=False, is_late=False)
        elif self.stage_id._is_before(ready_stage):
            wanted = self.ticket_id.preset_time or self.sent_date
            late = timedelta(minutes=self.screen_id.late_minutes)
            vals.update(
                ready_date=moment,
                ready_minutes=max((moment - self.sent_date).total_seconds() / 60, 0),
                is_timed=not self.on_hold and wanted <= self.sent_date,
                is_late=not self.on_hold and moment >= max(wanted, self.sent_date) + late,
            )
        self.write(vals)

    def _line_data(self):
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name,
            'product_id': self.product_id.id,
            'category': [self.category_id.id, self.category_id.name] if self.category_id else False,
            'attributes': self.attributes or '',
            'combo': self.combo or '',
            'note': self.note or '',
            'customer_note': self.customer_note or '',
            'course': self.course or '',
            'on_hold': self.on_hold,
            'quantity': self.quantity,
            'cancelled': self.cancelled,
            'highlight': self.highlight,
            'stage_id': self.stage_id.id,
            'done': self.done,
            'sent_date': fields.Datetime.to_string(self.sent_date),
        }


class OmPosKitchenTap(models.Model):
    """ The taps of the tablets that were received. After a lost connection a tablet cannot know whether its last tap
    arrived: it sends it again, and it counts once. """
    _name = 'om.pos.kitchen.tap'
    _description = "Kitchen Tap"

    name = fields.Char(string="Identifier", required=True)
    skipped = fields.Json(help="The answer that was given: the dishes that were not moved, and why.")

    _name_uniq = models.Constraint('UNIQUE(name)', "This tap was already received.")

    @api.model
    def _receive(self, name):
        """ :return: the new record, or an empty one when the tap is already known """
        self.env.cr.execute(SQL(
            """ INSERT INTO om_pos_kitchen_tap (name, create_uid, create_date, write_uid, write_date)
                     VALUES (%(name)s, %(uid)s, now() AT TIME ZONE 'UTC', %(uid)s, now() AT TIME ZONE 'UTC')
                ON CONFLICT (name) DO NOTHING
                  RETURNING id """, name=name, uid=self.env.uid), log_exceptions=False)
        return self.browse(row[0] for row in self.env.cr.fetchall())

    @api.autovacuum
    def _gc_taps(self):
        self.search([('create_date', '<', fields.Datetime.now() - timedelta(days=KEEP_TAPS_DAYS))]).unlink()

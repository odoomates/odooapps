import math
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare

# the average use is measured over the last days
AVERAGE_DAYS = 90
# a due date further away than this says nothing
MAX_ESTIMATE_DAYS = 3650


class OmMaintenanceCounterType(models.Model):
    _name = 'om.maintenance.counter.type'
    _description = 'Maintenance Counter Type'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    unit = fields.Char(required=True, translate=True, help="Unit shown after the readings, such as h, km or cycles.")
    sequence = fields.Integer(default=10)


class OmMaintenanceCounter(models.Model):
    _name = 'om.maintenance.counter'
    _description = 'Equipment Counter'
    _order = 'equipment_id, type_id'

    equipment_id = fields.Many2one('maintenance.equipment', required=True, index=True,
                                   ondelete='cascade')
    type_id = fields.Many2one('om.maintenance.counter.type', string="Counter", required=True, ondelete='restrict')
    unit = fields.Char(related='type_id.unit')
    company_id = fields.Many2one(related='equipment_id.company_id', store=True)
    reading_ids = fields.One2many('om.maintenance.counter.reading', 'counter_id', string="Readings")
    line_ids = fields.One2many('om.maintenance.plan.line', 'counter_id', string="Plans")
    value = fields.Float(string="Last Reading", digits=(16, 2), readonly=True, copy=False, aggregator=None,
                         help="What the counter shows now.")
    total = fields.Float(string="Total Use", digits=(16, 2), readonly=True, copy=False, aggregator=None,
                         help="Use since the first reading, also over a counter that was replaced or reset.")
    last_date = fields.Datetime(string="Last Read On", readonly=True, copy=False)
    average_daily = fields.Float(string="Average per Day", digits=(16, 2), readonly=True, copy=False, aggregator=None,
                                 help="Average use per day, measured over the last 90 days.")
    expected_daily = fields.Float(
        string="Expected per Day", digits=(16, 2), aggregator=None,
        help="Used to estimate the next due date until there are readings on two different days.")

    _equipment_type_unique = models.Constraint(
        'unique(equipment_id, type_id)',
        'This equipment already has a counter of this type.',
    )

    @api.depends('equipment_id', 'type_id')
    def _compute_display_name(self):
        for counter in self:
            counter.display_name = f"{counter.equipment_id.name or ''} - {counter.type_id.name or ''}"

    @api.model_create_multi
    def create(self, vals_list):
        counters = super().create(vals_list)
        if not self.env.context.get('om_maintenance_no_sync'):
            counters.equipment_id._sync_plan_lines()
        return counters

    def write(self, vals):
        res = super().write(vals)
        if 'expected_daily' in vals:
            self._refresh_average()
        return res

    def _is_automatic(self):
        """ Whether the readings come from another document instead of a person. """
        self.ensure_one()
        return False

    def _refresh_feed(self):
        """ Bring the automatic readings up to date. Nothing to do for counters read by a person. """

    def _readings_changed(self):
        """ A person added, changed or removed a reading. """
        self._update_totals()

    def _update_totals(self):
        """ Recompute the total use after a change in the readings, then the plans that follow them. """
        for counter in self.sudo():
            offset = 0.0
            previous = None
            readings = self.env['om.maintenance.counter.reading'].sudo().search(
                [('counter_id', '=', counter.id)], order='date, id')
            for reading in readings:
                if not reading.is_auto:
                    if previous and float_compare(reading.value, previous._end_value(), precision_digits=2) < 0:
                        raise ValidationError(self.env._(
                            "%(counter)s: the reading %(value)s is lower than the reading %(previous)s before it. "
                            "If the counter was replaced or reset, register it as a replacement.",
                            counter=counter.display_name, value=reading.value, previous=previous._end_value()))
                    previous = reading
                total = reading.value + offset
                if float_compare(reading.total, total, precision_digits=2):
                    reading.total = total
                if reading.kind == 'replacement':
                    offset += reading.value - reading.new_value
            last = readings[-1:]
            counter.write({
                'value': last._end_value() if last else 0.0,
                'total': last.total,
                'last_date': last.date,
            })
            counter._refresh_average()

    def _refresh_average(self):
        now = fields.Datetime.now()
        for counter in self.sudo():
            average = counter._measured_average(now)
            if average is None:
                average = counter.expected_daily
            if float_compare(average, counter.average_daily, precision_digits=2):
                counter.average_daily = average
        self.sudo().line_ids._refresh()

    def _measured_average(self, now):
        """ Average use per day, None as long as it cannot be measured. """
        self.ensure_one()
        if not self.last_date:
            return None
        end = now if self._is_automatic() else self.last_date
        since = end - timedelta(days=AVERAGE_DAYS)
        Reading = self.env['om.maintenance.counter.reading'].sudo()
        first = Reading.search([('counter_id', '=', self.id), ('date', '<=', since)],
                               order='date desc, id desc', limit=1)
        start = since
        if not first:
            first = Reading.search([('counter_id', '=', self.id)], order='date, id', limit=1)
            start = first.date
        days = (end - start).total_seconds() / 86400
        if days < 1:
            return None
        return max(self.total - first.total, 0.0) / days

    def _date_at(self, target):
        """ Day the total use reaches the target: the day of the reading when it was already reached, an
        estimate from the average use otherwise, False when nothing can be said. """
        self.ensure_one()
        if not self.last_date:
            return False
        if float_compare(self.total, target, precision_digits=2) >= 0:
            reading = self.env['om.maintenance.counter.reading'].sudo().search(
                [('counter_id', '=', self.id), ('total', '>=', target - 0.005)], order='date, id', limit=1)
            return fields.Datetime.context_timestamp(self, reading.date or self.last_date).date()
        if self.average_daily <= 0:
            return False
        days = math.ceil((target - self.total) / self.average_daily)
        if days > MAX_ESTIMATE_DAYS:
            return False
        start = fields.Datetime.now() if self._is_automatic() else self.last_date
        return fields.Datetime.context_timestamp(self, start).date() + timedelta(days=days)

    def action_add_reading(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Reading"),
            'res_model': 'om.maintenance.counter.reading',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_counter_id': self.id},
        }

    def action_view_readings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Readings"),
            'res_model': 'om.maintenance.counter.reading',
            'view_mode': 'list,graph,form',
            'domain': [('counter_id', '=', self.id)],
            # no reading on a day is not a reading of zero
            'context': {'default_counter_id': self.id, 'fill_temporal': False},
        }


class OmMaintenanceCounterReading(models.Model):
    _name = 'om.maintenance.counter.reading'
    _description = 'Counter Reading'
    _order = 'date desc, id desc'
    _rec_name = 'counter_id'

    counter_id = fields.Many2one('om.maintenance.counter', required=True, index=True,
                                 ondelete='cascade')
    equipment_id = fields.Many2one(related='counter_id.equipment_id', store=True)
    type_id = fields.Many2one(related='counter_id.type_id', store=True, string="Counter Type")
    company_id = fields.Many2one(related='counter_id.company_id', store=True)
    unit = fields.Char(related='counter_id.unit')
    last_value = fields.Float(related='counter_id.value', string="Previous Reading")
    date = fields.Datetime(required=True, default=fields.Datetime.now)
    user_id = fields.Many2one('res.users', string="Read By", default=lambda self: self.env.user, readonly=True)
    kind = fields.Selection([
        ('reading', "Reading"),
        ('replacement', "Counter Replaced or Reset"),
    ], string="Type", required=True, default='reading')
    value = fields.Float(string="Reading", digits=(16, 2), required=True, aggregator='max',
                         help="What the counter shows. For a replacement: the last value of the old counter.")
    new_value = fields.Float(string="New Counter Starts At", digits=(16, 2), aggregator=None)
    total = fields.Float(string="Total Use", digits=(16, 2), readonly=True, copy=False, aggregator='max')
    note = fields.Char()
    is_auto = fields.Boolean(string="Automatic", readonly=True, copy=False)
    auto_date = fields.Date(string="Day", readonly=True, copy=False)
    auto_from_id = fields.Many2one(
        'om.maintenance.counter.reading', string="Continues From", readonly=True, copy=False, index='btree_not_null',
        ondelete='cascade', help="Reading typed by a person from which the automatic readings go on.")

    _value_positive = models.Constraint(
        'CHECK(value >= 0 AND new_value >= 0)',
        'A reading cannot be negative.',
    )
    _auto_date_unique = models.UniqueIndex('(auto_from_id, auto_date) WHERE auto_from_id IS NOT NULL')

    @api.constrains('date')
    def _check_date(self):
        limit = fields.Datetime.now() + timedelta(minutes=5)
        if any(reading.date > limit for reading in self):
            raise ValidationError(self.env._("A reading cannot be in the future."))

    def _end_value(self):
        """ What the counter shows after this reading. """
        self.ensure_one()
        return self.new_value if self.kind == 'replacement' else self.value

    @api.model_create_multi
    def create(self, vals_list):
        readings = super().create(vals_list)
        if not self.env.context.get('om_maintenance_feed'):
            readings.counter_id.sudo()._readings_changed()
        return readings

    def write(self, vals):
        counters = self.counter_id
        res = super().write(vals)
        if {'date', 'value', 'new_value', 'kind', 'counter_id'} & set(vals) \
                and not self.env.context.get('om_maintenance_feed'):
            (counters | self.counter_id).sudo()._readings_changed()
        return res

    def unlink(self):
        counters = self.counter_id
        res = super().unlink()
        if not self.env.context.get('om_maintenance_feed'):
            counters.exists().sudo()._readings_changed()
        return res

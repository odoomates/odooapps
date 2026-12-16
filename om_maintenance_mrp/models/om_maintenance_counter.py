from collections import defaultdict

from odoo import api, fields, models
from odoo.tools import float_compare, float_is_zero

# like the status of a work center: reduced speed is running time too
RUNNING_LOSS_TYPES = ('productive', 'performance')


class OmMaintenanceCounter(models.Model):
    _inherit = 'om.maintenance.counter'

    workcenter_id = fields.Many2one(related='equipment_id.workcenter_id', string="Work Center")
    feed = fields.Selection([
        ('time', "Running Time of the Work Center"),
        ('quantity', "Quantity Made at the Work Center"),
    ], string="Read From",
        help="Empty: a person types the readings.\n"
             "Running time: hours of the work orders, time of several operators on the same order counts once.\n"
             "Quantity made: quantity of the finished work orders, in the unit of the product.\n"
             "A reading typed by a person is always right: the automatic readings go on from it.")
    feed_factor = fields.Float(string="Count per Hour or Unit", default=1.0, digits=(16, 4), aggregator=None,
                               help="What the counter adds per running hour, or per unit made.")

    _feed_factor_positive = models.Constraint('CHECK(feed_factor > 0)', 'The count per hour or unit must be positive.')

    @api.model_create_multi
    def create(self, vals_list):
        counters = super().create(vals_list)
        counters._start_feed()
        return counters

    def write(self, vals):
        changed = {'feed', 'feed_factor'} & set(vals)
        if changed:
            self._refresh_feed()
        res = super().write(vals)
        if changed:
            self._start_feed()
        return res

    def _is_automatic(self):
        return bool(self.feed and self.equipment_id.workcenter_id) or super()._is_automatic()

    def _start_feed(self):
        """ Automatic readings count from now on, starting at what the counter shows. """
        for counter in self.sudo().filtered(lambda c: c.feed and c.equipment_id.workcenter_id):
            self.env['om.maintenance.counter.reading'].sudo().create({
                'counter_id': counter.id,
                'value': counter.value,
                'note': self.env._(
                    "Automatic readings of %s start from here. Correct this reading if the counter shows something "
                    "else.", counter.equipment_id.workcenter_id.name),
            })

    def _readings_changed(self):
        fed = self.filtered(lambda counter: counter.feed and counter.equipment_id.workcenter_id)
        for counter in fed:
            counter._refresh_feed()
            counter._update_totals()
        return super(OmMaintenanceCounter, self - fed)._readings_changed()

    def _refresh_feed(self):
        """ The automatic readings are computed again from the last reading typed by a person, one per day, never
        added up: a time log or a quantity corrected, added or removed later corrects them as well. """
        res = super()._refresh_feed()
        Reading = self.env['om.maintenance.counter.reading'].sudo().with_context(om_maintenance_feed=True)
        now = fields.Datetime.now()
        fed = self.sudo().filtered(lambda c: c.feed and c.equipment_id.workcenter_id)
        for counter in fed.try_lock_for_update(allow_referencing=True):
            start = Reading.search([('counter_id', '=', counter.id), ('is_auto', '=', False)],
                                   order='date desc, id desc', limit=1)
            if not start:
                counter._start_feed()
                continue
            # automatic readings of an older start stop where this one begins
            outdated = Reading.search([
                ('counter_id', '=', counter.id), ('is_auto', '=', True),
                ('auto_from_id', '!=', start.id), ('date', '>=', start.date)])
            existing = Reading.search([('auto_from_id', '=', start.id)])
            by_day = {reading.auto_date: reading for reading in existing}
            value = start._end_value()
            kept = Reading
            vals_list = []
            uses = counter._feed_uses(start.date)
            for day in sorted(uses):
                quantity, last = uses[day]
                if float_is_zero(quantity, precision_digits=6):
                    continue
                value += quantity * counter.feed_factor
                reading = by_day.get(day)
                vals = {'value': value, 'date': min(last, now)}
                if not reading:
                    vals_list.append({
                        **vals,
                        'counter_id': counter.id,
                        'user_id': False,
                        'is_auto': True,
                        'auto_date': day,
                        'auto_from_id': start.id,
                    })
                    continue
                kept |= reading
                if float_compare(reading.value, value, precision_digits=2) or reading.date != vals['date']:
                    reading.write(vals)
            removed = outdated | (existing - kept)
            removed.unlink()
            Reading.create(vals_list)
            counter._update_totals()
        return res

    def _feed_uses(self, since):
        """ Use after ``since`` per day: {day: (hours or quantity, last moment)}. """
        self.ensure_one()
        uses = defaultdict(lambda: (0.0, since))

        def add(quantity, moment):
            total, last = uses[moment.date()]
            uses[moment.date()] = (total + quantity, max(last, moment))

        workcenter = self.equipment_id.workcenter_id
        if self.feed == 'time':
            logs = self.env['mrp.workcenter.productivity'].sudo().search_fetch([
                ('workcenter_id', '=', workcenter.id),
                ('date_end', '>', since),
                ('loss_id.loss_type', 'in', RUNNING_LOSS_TYPES),
            ], ['workorder_id', 'date_start', 'date_end'], order='date_start, id')
            # time already counted per work order: operators working together run the machine once
            counted = {}
            for log in logs:
                key = log.workorder_id.id or f'log {log.id}'
                start = max(log.date_start, since, counted.get(key, since))
                if log.date_end > start:
                    add((log.date_end - start).total_seconds() / 3600, log.date_end)
                    counted[key] = log.date_end
        else:
            workorders = self.env['mrp.workorder'].sudo().search([
                ('workcenter_id', '=', workcenter.id),
                ('state', '=', 'done'),
                ('date_finished', '>', since),
            ])
            for workorder in workorders:
                quantity = workorder.uom_id._compute_quantity(
                    workorder.qty_produced, workorder.product_id.uom_id, round=False)
                add(quantity, workorder.date_finished)
        return uses

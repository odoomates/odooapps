from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import formatLang

from .om_maintenance_plan import CHECK_KINDS
from .om_maintenance_plan_line import CLOSED_STATES


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    plan_line_id = fields.Many2one('om.maintenance.plan.line', string="Plan Schedule", readonly=True, copy=False,
                                   index='btree_not_null', ondelete='set null')
    plan_id = fields.Many2one(related='plan_line_id.plan_id', store=True, string="Maintenance Plan",
                              index='btree_not_null')
    plan_due_date = fields.Date(string="Due Date", readonly=True, copy=False)
    plan_trigger = fields.Selection([('date', "Date"), ('counter', "Counter")], string="Due By", readonly=True,
                                    copy=False)
    plan_next_date = fields.Date(string="Due by Date", readonly=True, copy=False)
    plan_next_counter = fields.Float(string="Due at Counter", digits=(16, 2), readonly=True, copy=False,
                                     aggregator=None)
    plan_counter_id = fields.Many2one(related='plan_line_id.counter_id', string="Counter")
    plan_closed_date = fields.Date(string="Closed On", readonly=True, copy=False)
    plan_closed_counter = fields.Float(
        string="Counter at Maintenance", digits=(16, 2), copy=False, aggregator=None,
        help="Total use when the maintenance was closed: the next maintenance by counter is counted from here.")

    check_ids = fields.One2many('om.maintenance.request.check', 'request_id', string="Checklist")
    part_ids = fields.One2many('om.maintenance.request.part', 'request_id', string="Spare Parts")
    check_progress = fields.Char(compute='_compute_check_progress', string="Steps Done")
    check_out_count = fields.Integer(compute='_compute_check_progress', string="Values Out of Limits")

    _one_open_request_per_plan = models.UniqueIndex(
        "(plan_line_id) WHERE plan_line_id IS NOT NULL AND state NOT IN ('done', 'cancelled')",
        "This equipment already has an open request of the same maintenance plan.",
    )

    @api.depends('check_ids.is_done', 'check_ids.result')
    def _compute_check_progress(self):
        for request in self:
            checks = request.check_ids
            request.check_progress = f"{len(checks.filtered('is_done'))} / {len(checks)}" if checks else False
            request.check_out_count = len(checks.filtered(lambda check: check.result == 'out'))

    @api.constrains('plan_line_id', 'equipment_id')
    def _check_plan_equipment(self):
        for request in self:
            line = request.plan_line_id.sudo()
            if line and line.equipment_id != request.equipment_id:
                raise ValidationError(self.env._(
                    "%(request)s belongs to the maintenance plan of %(equipment)s: its equipment cannot be changed.",
                    request=request.name, equipment=line.equipment_id.display_name))

    @api.constrains('plan_line_id', 'recurring_maintenance')
    def _check_plan_recurrence(self):
        if any(request.plan_line_id and request.recurring_maintenance for request in self):
            raise ValidationError(self.env._(
                "A request of a maintenance plan cannot repeat: the plan already creates the next one."))

    def write(self, vals):
        state = vals.get('state')
        planned = self.filtered('plan_line_id') if state else self.browse()
        closing = reopening = self.browse()
        if state in CLOSED_STATES:
            closing = planned.filtered(lambda request: request.state not in CLOSED_STATES)
        elif state:
            reopening = planned.filtered(lambda request: request.state in CLOSED_STATES)
            reopening._check_no_other_open_request()
        if state == 'done':
            self.filtered(lambda request: request.state != 'done')._check_required_steps()
        res = super().write(vals)
        if closing:
            closing._plan_closed()
        if reopening:
            reopening.sudo().write({'plan_closed_date': False, 'plan_closed_counter': 0})
        if planned or 'plan_closed_counter' in vals:
            self.sudo().plan_line_id._refresh()
        return res

    def unlink(self):
        lines = self.sudo().plan_line_id
        res = super().unlink()
        lines.exists()._refresh()
        return res

    def _plan_closed(self):
        """ Keep when and at which use the maintenance was closed: the next due date is counted from there. """
        for request in self.sudo():
            line = request.plan_line_id
            line.counter_id._refresh_feed()
            request.write({
                'plan_closed_date': line._today(),
                'plan_closed_counter': line.counter_id.total,
            })
            line.warned = False

    def _check_no_other_open_request(self):
        for request in self.sudo():
            other = self.env['maintenance.request'].sudo().search([
                ('plan_line_id', '=', request.plan_line_id.id),
                ('state', 'not in', CLOSED_STATES),
                ('id', '!=', request.id),
            ], limit=1)
            if other:
                raise UserError(self.env._(
                    "%(request)s cannot be reopened: the next maintenance of the same plan is already open "
                    "(%(other)s, planned on %(date)s). Cancel or delete that one first.",
                    request=request.name, other=other.name, date=other.schedule_date or other.plan_due_date))

    def _check_required_steps(self):
        for request in self:
            missing = request.check_ids.filtered(lambda check: check.required and not check._is_complete())
            if missing:
                raise UserError(self.env._(
                    "%(request)s cannot be done yet. Required steps still to do:\n%(steps)s",
                    request=request.name, steps='\n'.join(f'- {check.name}' for check in missing)))

    def _action_open(self):
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._("Maintenance Requests"),
            'res_model': 'maintenance.request',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.ids)],
        }
        if len(self) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': self.id})
        return action

    def action_add_reading(self):
        self.ensure_one()
        counter = self.plan_counter_id or self.equipment_id.counter_ids[:1]
        if not counter:
            raise UserError(self.env._("%s has no counter.", self.equipment_id.display_name or self.name))
        return counter.action_add_reading()


class OmMaintenanceRequestCheck(models.Model):
    _name = 'om.maintenance.request.check'
    _description = 'Maintenance Request Step'
    _order = 'request_id, sequence, id'

    request_id = fields.Many2one('maintenance.request', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Step", required=True)
    kind = fields.Selection(CHECK_KINDS, string="Type", required=True, default='tick')
    required = fields.Boolean(help="The request cannot be done before this step is done.")
    unit = fields.Char()
    value_min = fields.Float(string="Minimum", digits=(16, 3), aggregator=None)
    value_max = fields.Float(string="Maximum", digits=(16, 3), aggregator=None)
    limits = fields.Char(compute='_compute_limits')
    is_done = fields.Boolean(string="Done")
    value = fields.Float(digits=(16, 3), aggregator='avg')
    photo = fields.Image(max_width=1920, max_height=1920)
    note = fields.Char()
    result = fields.Selection([
        ('todo', "To Do"),
        ('ok', "OK"),
        ('out', "Out of Limits"),
    ], compute='_compute_result', store=True)
    done_user_id = fields.Many2one('res.users', string="Done By", readonly=True)
    done_date = fields.Datetime(string="Done On", readonly=True)
    equipment_id = fields.Many2one(related='request_id.equipment_id', store=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True)

    _limits_order = models.Constraint(
        'CHECK(value_min <= value_max)', 'The maximum of a step cannot be lower than its minimum.')

    @api.depends('kind', 'value_min', 'value_max', 'unit')
    @api.depends_context('lang')
    def _compute_limits(self):
        for check in self:
            limits = ''
            if check.kind == 'value':
                if check.value_min or check.value_max:
                    limits = ' - '.join(
                        formatLang(self.env, value, digits=3) for value in (check.value_min, check.value_max))
                limits = f"{limits} {check.unit or ''}".strip()
            check.limits = limits

    @api.depends('kind', 'is_done', 'value', 'value_min', 'value_max')
    def _compute_result(self):
        for check in self:
            if not check.is_done:
                check.result = 'todo'
            elif check.kind == 'value' and (check.value_min or check.value_max) \
                    and not check.value_min <= check.value <= check.value_max:
                check.result = 'out'
            else:
                check.result = 'ok'

    def _is_complete(self):
        self.ensure_one()
        return bool(self.photo) if self.kind == 'photo' else self.is_done

    @api.onchange('value')
    def _onchange_value(self):
        if self.kind == 'value' and self.value:
            self.is_done = True

    @api.onchange('photo')
    def _onchange_photo(self):
        if self.kind == 'photo':
            self.is_done = bool(self.photo)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._with_done_values(vals) for vals in vals_list])

    def write(self, vals):
        if any(check.request_id.state in CLOSED_STATES for check in self):
            raise UserError(self.env._(
                "The checklist of a closed request cannot be changed. Reopen the request first."))
        return super().write(self._with_done_values(vals))

    def _with_done_values(self, vals):
        """ A value or a photo does the step; who and when is kept with it. """
        vals = dict(vals)
        if 'is_done' not in vals:
            if vals.get('photo'):
                vals['is_done'] = True
            elif 'value' in vals and self and set(self.mapped('kind')) == {'value'}:
                vals['is_done'] = True
        if 'is_done' in vals:
            vals['done_user_id'] = self.env.uid if vals['is_done'] else False
            vals['done_date'] = fields.Datetime.now() if vals['is_done'] else False
        return vals


class OmMaintenanceRequestPart(models.Model):
    _name = 'om.maintenance.request.part'
    _description = 'Maintenance Request Spare Part'
    _order = 'request_id, sequence, id'

    request_id = fields.Many2one('maintenance.request', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Part", required=True)
    quantity = fields.Float(default=1.0, digits=(16, 3), required=True, aggregator=None)
    unit = fields.Char()
    company_id = fields.Many2one(related='request_id.company_id', store=True)

    _quantity_positive = models.Constraint('CHECK(quantity > 0)', 'The quantity of a part must be positive.')

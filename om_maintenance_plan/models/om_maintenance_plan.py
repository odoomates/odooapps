from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

CHECK_KINDS = [
    ('tick', "Tick"),
    ('value', "Value"),
    ('photo', "Photo"),
]


class OmMaintenancePlan(models.Model):
    _name = 'om.maintenance.plan'
    _description = 'Preventive Maintenance Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name, id'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    user_id = fields.Many2one(
        'res.users', string="Responsible", default=lambda self: self.env.user, required=True, tracking=True,
        domain="[('share', '=', False)]",
        help="Gets the warnings before the maintenance is due. The days of the plan follow their time zone.")

    apply_on = fields.Selection([
        ('equipment', "One Equipment"),
        ('category', "Equipment Category"),
    ], string="Applies To", required=True, default='equipment')
    equipment_id = fields.Many2one('maintenance.equipment', check_company=True, index='btree_not_null')
    category_id = fields.Many2one('maintenance.equipment.category', string="Equipment Category", check_company=True,
                                  index='btree_not_null')

    trigger_mode = fields.Selection([
        ('date', "By Date"),
        ('counter', "By Counter"),
        ('first', "By Date or Counter, Whichever Comes First"),
    ], string="Due", required=True, default='date', tracking=True)
    schedule_mode = fields.Selection([
        ('last', "From the Last Maintenance"),
        ('fixed', "On a Fixed Schedule"),
    ], string="Counted", required=True, default='last', tracking=True,
        help="From the last maintenance: a maintenance done late moves the next ones.\n"
             "On a fixed schedule: the next ones stay where they are, occurrences missed meanwhile are skipped.")
    interval = fields.Integer(string="Every", default=1, required=True, tracking=True)
    interval_unit = fields.Selection([
        ('day', "Days"),
        ('week', "Weeks"),
        ('month', "Months"),
        ('year', "Years"),
    ], required=True, default='month', tracking=True)
    start_date = fields.Date(string="First Due Date", default=fields.Date.context_today, required=True,
                             help="Due date of equipment without any maintenance of this plan yet.")
    counter_type_id = fields.Many2one('om.maintenance.counter.type', string="Counter", ondelete='restrict')
    counter_unit = fields.Char(related='counter_type_id.unit')
    counter_interval = fields.Float(string="Every (Counter)", digits=(16, 2), tracking=True)

    warning_days = fields.Integer(string="Warn Before", default=7)
    warning_counter = fields.Float(string="Warn When Left", digits=(16, 2))
    lead_days = fields.Integer(string="Create the Request Before", default=3,
                               help="The request is created this many days before the due date.")

    maintenance_team_id = fields.Many2one('maintenance.team', string="Team", check_company=True,
                                          help="Empty: the team of the equipment.")
    technician_ids = fields.Many2many('res.users', string="Technicians", domain="[('share', '=', False)]",
                                      help="Empty: the technician of the equipment.")
    start_hour = fields.Float(string="Planned At", default=8.0)
    duration = fields.Float(default=1.0)
    priority = fields.Selection([('0', "Very Low"), ('1', "Low"), ('2', "Normal"), ('3', "High")])
    instructions = fields.Html()
    check_ids = fields.One2many('om.maintenance.plan.check', 'plan_id', string="Checklist", copy=True)
    part_ids = fields.One2many('om.maintenance.plan.part', 'plan_id', string="Spare Parts", copy=True)

    line_ids = fields.One2many('om.maintenance.plan.line', 'plan_id', string="Equipment Schedule")
    equipment_count = fields.Integer(compute='_compute_counts')
    request_count = fields.Integer(compute='_compute_counts', string="Requests")

    _interval_positive = models.Constraint('CHECK(interval > 0)', 'The interval of a plan must be at least 1.')
    _warning_positive = models.Constraint(
        'CHECK(warning_days >= 0 AND lead_days >= 0 AND warning_counter >= 0)',
        'The warning and the days before the due date cannot be negative.',
    )
    _duration_positive = models.Constraint('CHECK(duration > 0)', 'The duration must be positive.')
    _start_hour_range = models.Constraint(
        'CHECK(start_hour >= 0 AND start_hour < 24)', 'The planned time must be between 00:00 and 23:59.')

    @api.constrains('apply_on', 'equipment_id', 'category_id')
    def _check_target(self):
        for plan in self:
            if not (plan.equipment_id if plan.apply_on == 'equipment' else plan.category_id):
                raise ValidationError(self.env._(
                    "%s: choose the equipment or the equipment category of the plan.", plan.name))

    @api.constrains('trigger_mode', 'counter_type_id', 'counter_interval')
    def _check_counter(self):
        for plan in self.filtered(lambda p: p.trigger_mode != 'date'):
            if not plan.counter_type_id or plan.counter_interval <= 0:
                raise ValidationError(self.env._(
                    "%s: a plan by counter needs a counter and a positive interval.", plan.name))

    def _compute_counts(self):
        lines = dict(self.env['om.maintenance.plan.line']._read_group(
            [('plan_id', 'in', self.ids)], ['plan_id'], ['__count']))
        request_counts = dict(self.env['maintenance.request']._read_group(
            [('plan_id', 'in', self.ids)], ['plan_id'], ['__count']))
        for plan in self:
            plan.equipment_count = lines.get(plan, 0)
            plan.request_count = request_counts.get(plan, 0)

    @api.model_create_multi
    def create(self, vals_list):
        plans = super().create(vals_list)
        plans._sync_lines()
        return plans

    def write(self, vals):
        res = super().write(vals)
        if {'active', 'company_id', 'apply_on', 'equipment_id', 'category_id', 'trigger_mode',
            'counter_type_id'} & set(vals):
            self._sync_lines()
        elif {'schedule_mode', 'interval', 'interval_unit', 'start_date', 'counter_interval', 'warning_days',
              'warning_counter', 'lead_days', 'user_id'} & set(vals):
            self.line_ids._refresh()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        if self.env['maintenance.request'].sudo().search_count([('plan_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._(
                "A plan with maintenance requests cannot be deleted: archive it to keep the history."))
        self.with_context(active_test=False).line_ids.unlink()

    def _target_equipment(self):
        """ Equipment the plan applies to now. """
        self.ensure_one()
        if not self.active:
            return self.env['maintenance.equipment']
        domain = Domain('id', '=', self.equipment_id.id) if self.apply_on == 'equipment' \
            else Domain('category_id', '=', self.category_id.id)
        if self.company_id:
            domain &= Domain('company_id', 'in', [False, self.company_id.id])
        return self.env['maintenance.equipment'].search(domain)

    def _sync_lines(self):
        """ One schedule line per equipment of the plan. Equipment that left the plan keeps its archived line
        and gets it back, with its history, when it returns. """
        Line = self.env['om.maintenance.plan.line'].sudo().with_context(active_test=False)
        for plan in self.sudo():
            equipment = plan._target_equipment()
            lines = Line.search([('plan_id', '=', plan.id)])
            kept = lines.filtered(lambda line, equipment=equipment: line.equipment_id in equipment)
            kept.filtered(lambda line: not line.active).active = True
            (lines - kept).filtered('active').active = False
            created = Line.create([
                {'plan_id': plan.id, 'equipment_id': machine.id} for machine in equipment - lines.equipment_id])
            current = kept | created
            current._link_counters()
            current._refresh()

    def action_create_due_requests(self):
        """ What the daily job does, now and for these plans. """
        self.env['om.maintenance.plan.line'].check_access('write')
        self._sync_lines()
        lines = self.line_ids
        lines.counter_id._refresh_feed()
        lines._refresh()
        requests = lines.sudo()._create_due_requests()
        if not requests:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'info',
                    'message': self.env._("No maintenance is due: nothing to create."),
                },
            }
        return requests.sudo(False)._action_open()

    def action_view_equipment(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_maintenance_plan.om_maintenance_plan_line_action')
        action['domain'] = [('plan_id', '=', self.id)]
        action['context'] = {}
        return action

    def action_view_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Maintenance Requests"),
            'res_model': 'maintenance.request',
            'view_mode': 'list,kanban,form,calendar,pivot,graph',
            'domain': [('plan_id', '=', self.id)],
            'context': {'create': False},
        }


class OmMaintenancePlanCheck(models.Model):
    _name = 'om.maintenance.plan.check'
    _description = 'Maintenance Plan Step'
    _order = 'plan_id, sequence, id'

    plan_id = fields.Many2one('om.maintenance.plan', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Step", required=True)
    kind = fields.Selection(CHECK_KINDS, string="Type", required=True, default='tick')
    required = fields.Boolean(help="The request cannot be done before this step is done.")
    unit = fields.Char()
    value_min = fields.Float(string="Minimum", digits=(16, 3))
    value_max = fields.Float(string="Maximum", digits=(16, 3))

    _limits_order = models.Constraint(
        'CHECK(value_min <= value_max)', 'The maximum of a step cannot be lower than its minimum.')

    def _request_values(self):
        return [{
            'sequence': check.sequence,
            'name': check.name,
            'kind': check.kind,
            'required': check.required,
            'unit': check.unit,
            'value_min': check.value_min,
            'value_max': check.value_max,
        } for check in self]


class OmMaintenancePlanPart(models.Model):
    _name = 'om.maintenance.plan.part'
    _description = 'Maintenance Plan Spare Part'
    _order = 'plan_id, sequence, id'

    plan_id = fields.Many2one('om.maintenance.plan', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Part", required=True)
    quantity = fields.Float(default=1.0, digits=(16, 3), required=True)
    unit = fields.Char()

    _quantity_positive = models.Constraint('CHECK(quantity > 0)', 'The quantity of a part must be positive.')

    def _request_values(self):
        return [{
            'sequence': part.sequence,
            'name': part.name,
            'quantity': part.quantity,
            'unit': part.unit,
        } for part in self]

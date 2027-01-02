from odoo import api, fields, models
from odoo.exceptions import UserError

LEAVE_FIELDS = {
    'name', 'schedule_date', 'schedule_end', 'state', 'equipment_id', 'maintenance_type', 'workcenter_id',
    'block_workcenter',
}


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    workcenter_id = fields.Many2one(
        'mrp.workcenter', string="Work Center", compute='_compute_workcenter_id', store=True, readonly=False,
        check_company=True, index='btree_not_null')
    block_workcenter = fields.Boolean(
        string="Takes Work Center Time", compute='_compute_block_workcenter', store=True, readonly=False,
        help="The work center is closed from the planned start to the planned end: work orders are not planned then.")
    workcenter_leave_id = fields.Many2one('resource.calendar.leaves', string="Work Center Time", readonly=True,
                                          copy=False, ondelete='set null', index='btree_not_null')
    workcenter_state = fields.Selection(related='workcenter_id.working_state', string="Work Center Status")
    workcenter_conflict_count = fields.Integer(compute='_compute_workcenter_conflict_count', compute_sudo=True,
                                               string="Work Orders at the Same Time")

    @api.depends('equipment_id')
    def _compute_workcenter_id(self):
        for request in self:
            workcenter = request.equipment_id.sudo().workcenter_id
            if workcenter or request.equipment_id:
                request.workcenter_id = workcenter

    @api.depends('maintenance_type', 'equipment_id')
    def _compute_block_workcenter(self):
        for request in self:
            request.block_workcenter = request.maintenance_type == 'preventive'

    @api.depends('workcenter_id', 'block_workcenter', 'schedule_date', 'schedule_end', 'state')
    def _compute_workcenter_conflict_count(self):
        for request in self:
            domain = request._workcenter_conflict_domain()
            request.workcenter_conflict_count = self.env['mrp.workorder'].search_count(domain) if domain else 0

    def _workcenter_conflict_domain(self):
        """ Work orders already planned during the maintenance. They are shown, never moved. """
        self.ensure_one()
        if not self._takes_workcenter_time():
            return False
        return [
            ('workcenter_id', '=', self.workcenter_id.id),
            ('state', 'in', ('blocked', 'ready', 'progress')),
            ('date_start', '<', self.schedule_end),
            ('date_finished', '>', self.schedule_date),
        ]

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        requests._sync_workcenter_leave()
        return requests

    def write(self, vals):
        res = super().write(vals)
        if LEAVE_FIELDS & set(vals):
            self._sync_workcenter_leave()
        return res

    def unlink(self):
        leaves = self.sudo().workcenter_leave_id
        res = super().unlink()
        leaves.exists().unlink()
        return res

    def _takes_workcenter_time(self):
        self.ensure_one()
        return bool(
            self.block_workcenter and self.workcenter_id and self.state not in ('done', 'cancelled')
            and self.schedule_date and self.schedule_end and self.schedule_end > self.schedule_date)

    def _sync_workcenter_leave(self):
        """ The planned maintenance is a time off of the work center, what Community plans around. It follows the
        request, goes with a cancelled one and ends when the maintenance is done early. """
        now = fields.Datetime.now()
        for request in self.sudo():
            leave = request.workcenter_leave_id
            if request.state == 'done':
                if leave.date_from and leave.date_from >= now:
                    leave.unlink()
                elif leave.date_to and leave.date_to > now:
                    leave.date_to = now
                continue
            if not request._takes_workcenter_time():
                leave.unlink()
                continue
            values = {
                'name': self.env._("Maintenance: %s", request.name),
                'resource_id': request.workcenter_id.resource_id.id,
                'date_from': request.schedule_date,
                'date_to': request.schedule_end,
                'count_as': 'absence',
            }
            if leave:
                leave.write(values)
            else:
                request.workcenter_leave_id = self.env['resource.calendar.leaves'].sudo().create(values)

    def action_view_workcenter_conflicts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Work Orders at the Same Time"),
            'res_model': 'mrp.workorder',
            'view_mode': 'list,form',
            'domain': self._workcenter_conflict_domain() or [('id', '=', False)],
            'context': {'create': False},
        }

    def action_unblock_workcenter(self):
        self.ensure_one()
        if not self.workcenter_id:
            raise UserError(self.env._("This request has no work center."))
        return self.workcenter_id.unblock()

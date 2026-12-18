from odoo import api, fields, models
from odoo.fields import Command

# work order fields that change its slot
SLOT_FIELDS = {'name', 'state', 'date_start', 'date_finished', 'leave_id', 'duration_expected', 'workcenter_id',
               'planning_operator_ids'}


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    planning_operator_ids = fields.Many2many(
        'resource.resource', 'mrp_workorder_planning_operator_rel', 'workorder_id', 'resource_id',
        string="Planned Operators", copy=False, check_company=True, domain=[('resource_type', '=', 'user')],
        help="People booked in the planning for the time of the work order.")
    planning_slot_ids = fields.One2many('om.planning.slot', 'workorder_id', string="Operator Slots")
    planning_conflict_info = fields.Text(
        compute='_compute_planning_conflict_info', compute_sudo=True, string="Operator Conflict Details")
    planning_has_conflict = fields.Boolean(
        compute='_compute_planning_conflict_info', search='_search_planning_has_conflict', compute_sudo=True,
        string="Operator Conflict")

    @api.depends('state', 'planning_slot_ids.start_datetime', 'planning_slot_ids.end_datetime',
                 'planning_slot_ids.resource_ids')
    def _compute_planning_conflict_info(self):
        slots = self.filtered(lambda wo: wo.state not in ('done', 'cancel')).planning_slot_ids
        problems = slots._planning_check()
        for workorder in self:
            messages = [problem['message'] for slot in workorder.planning_slot_ids
                        for problem in problems.get(slot.id, [])]
            workorder.planning_conflict_info = '\n'.join(messages) or False
            workorder.planning_has_conflict = bool(messages)

    def _search_planning_has_conflict(self, operator, value):
        if operator != 'in':
            return NotImplemented
        workorders = self.search([('state', 'not in', ('done', 'cancel')), ('planning_slot_ids', '!=', False)])
        return [('id', 'in', workorders.filtered('planning_has_conflict').ids)]

    @api.depends('planning_conflict_info')
    def _compute_schedule_alerts(self):
        return super()._compute_schedule_alerts()

    def _schedule_get_alerts(self):
        alerts = super()._schedule_get_alerts()
        for workorder in self._origin.filtered('planning_has_conflict'):
            alerts[workorder.id].append({
                'code': 'operators', 'icon': 'person_alert', 'level': 'danger',
                'label': workorder.planning_conflict_info,
            })
        return alerts

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        workorders = super().create(vals_list)
        workorders.filtered('planning_operator_ids')._planning_sync_slots()
        return workorders

    def write(self, vals):
        res = super().write(vals)
        if SLOT_FIELDS & set(vals):
            self._planning_sync_slots()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_planning_slots(self):
        self.sudo().planning_slot_ids.with_context(om_planning_workorder_no_sync=True).unlink()

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _planning_sync_slots(self):
        """ A planned work order with operators has one slot, at the time of the work order. The planners of
        the production do not need rights on the planning. """
        if self.env.context.get('om_planning_workorder_no_sync'):
            return
        Slot = self.env['om.planning.slot'].sudo().with_context(
            om_planning_workorder_no_sync=True, om_planning_keep_published=True, recurrence_update='this')
        for workorder in self.sudo():
            slot = workorder.planning_slot_ids.with_env(Slot.env)
            start, stop = workorder.date_start, workorder.date_finished
            if not start or not stop or stop <= start or workorder.state == 'cancel':
                slot.unlink()
                continue
            operators = workorder.planning_operator_ids
            if not slot and not operators:
                continue
            # equipment and other resources added on the slot stay
            resources = operators | slot.resource_ids.filtered(lambda r: r.resource_type != 'user')
            values = {
                'name': workorder._schedule_label(),
                'start_datetime': start,
                'end_datetime': stop,
                # the pauses, nights and days off inside the work order are not worked
                'break_hours': max((stop - start).total_seconds() / 3600 - workorder.duration_expected / 60, 0),
            }
            if slot:
                values = {name: value for name, value in values.items() if slot[name] != value}
                if slot.resource_ids != resources:
                    values['resource_ids'] = [Command.set(resources.ids)]
                if values:
                    slot.write(values)
            else:
                role = self.env.ref('om_mrp_schedule_planning.planning_role_production', raise_if_not_found=False)
                Slot.create({
                    **values,
                    'workorder_id': workorder.id,
                    'source_ref': f'{workorder._name},{workorder.id}',
                    'company_id': workorder.company_id.id,
                    'role_id': role.id if role else False,
                    'resource_ids': [Command.set(resources.ids)],
                    'state': 'published',
                })

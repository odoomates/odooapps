from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain


class OmPlanningSlot(models.Model):
    _inherit = 'om.planning.slot'

    workorder_id = fields.Many2one(
        'mrp.workorder', string="Work Order", readonly=True, copy=False, index='btree_not_null', ondelete='cascade',
        help="The slot books the operators of this work order: moving one moves the other.")

    _unique_workorder = models.UniqueIndex(
        '(workorder_id) WHERE workorder_id IS NOT NULL',
        'A work order has only one slot.',
    )

    def write(self, vals):
        if not {'start_datetime', 'end_datetime', 'resource_ids'} & set(vals) \
                or self.env.context.get('om_planning_workorder_no_sync'):
            return super().write(vals)
        slots = self.filtered('workorder_id')
        old = {slot: (slot.start_datetime, slot.end_datetime, slot.resource_ids) for slot in slots}
        res = super().write(vals)
        for slot, (start, stop, resources) in old.items():
            slot._planning_sync_workorder(start, stop, resources)
        return res

    def _planning_sync_workorder(self, old_start, old_stop, old_resources):
        """ The work order follows its slot: operators, time and expected duration. The slot then takes the
        place the work order really got on the working hours of its work center. """
        self.ensure_one()
        workorder = self.workorder_id.sudo()
        people = self.sudo().resource_ids.filtered(lambda r: r.resource_type == 'user')
        if self.resource_ids != old_resources and people != workorder.planning_operator_ids:
            workorder.with_context(om_planning_workorder_no_sync=True).planning_operator_ids = people
        start, stop = self.start_datetime, self.end_datetime
        if (start, stop) == (old_start, old_stop):
            return
        if stop - start == old_stop - old_start:
            workorder.schedule_move(start=start)
        else:
            workorder.schedule_resize(
                start=start if start != old_start else None, stop=stop if stop != old_stop else None)
        workorder._planning_sync_slots()

    @api.ondelete(at_uninstall=False)
    def _unlink_workorder_slot(self):
        """ Without its slot, the work order has no operator. The time of a finished one is kept. """
        if self.env.context.get('om_planning_workorder_no_sync'):
            return
        if self.workorder_id.sudo().filtered(lambda wo: wo.state == 'done'):
            raise UserError(self.env._("The slots of finished work orders cannot be deleted."))
        self.workorder_id.sudo().with_context(om_planning_workorder_no_sync=True).write(
            {'planning_operator_ids': [Command.clear()]})

    @api.model
    def action_copy_previous(self, start, stop, scale='week', domain=None):
        """ The work orders of a period are not done again in the next one. """
        domain = Domain(domain or []) & Domain('workorder_id', '=', False)
        return super().action_copy_previous(start, stop, scale=scale, domain=domain)

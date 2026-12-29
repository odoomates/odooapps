from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    om_instructions = fields.Html(string='Operator Instructions', copy=False)
    om_step_ids = fields.One2many('om.mrp.workorder.step', 'workorder_id', string='Steps')

    def _om_load_steps(self):
        """ Copy the instructions and the steps of the operation: the work order keeps its own,
        a later change on the bill of materials does not touch a running order. """
        vals_list = []
        for workorder in self:
            operation = workorder.operation_id.sudo()
            if not operation or workorder.state not in ('blocked', 'ready'):
                continue
            if operation.om_instructions and not workorder.om_instructions:
                workorder.om_instructions = operation.om_instructions
            if operation.om_step_ids and not workorder.om_step_ids:
                for step in operation.om_step_ids:
                    vals = {name: step[name] for name in step._step_fields()}
                    vals_list.append({**vals, 'workorder_id': workorder.id})
        if vals_list:
            self.env['om.mrp.workorder.step'].sudo().create(vals_list)

    def _action_confirm(self):
        res = super()._action_confirm()
        self._om_load_steps()
        return res

    def button_start(self, raise_on_invalid_state=False):
        # orders confirmed before the steps were defined get them now
        self._om_load_steps()
        return super().button_start(raise_on_invalid_state=raise_on_invalid_state)

    def button_finish(self):
        missing = self.filtered(lambda wo: wo.state not in ('done', 'cancel')).om_step_ids._missing_steps()
        if missing:
            workorder = missing[0].workorder_id
            raise UserError(self.env._(
                "Record these steps of %(workorder)s first: %(steps)s.",
                workorder=workorder.name,
                steps=', '.join((missing & workorder.om_step_ids).mapped('name'))))
        return super().button_finish()

    def _action_reset_to_draft(self):
        self.sudo().om_step_ids.unlink()
        return super()._action_reset_to_draft()

    # ------------------------------------------------------------------
    # Live refresh of the tablets
    # ------------------------------------------------------------------

    def _om_notify_shop_floor(self):
        # finishing a work order frees the next one: the other work centres of the order are concerned too
        self.env['om.mrp.shop.floor']._notify(self.sudo().production_id.workorder_ids.workcenter_id)

    @api.model_create_multi
    def create(self, vals_list):
        workorders = super().create(vals_list)
        workorders._om_notify_shop_floor()
        return workorders

    def write(self, vals):
        res = super().write(vals)
        self._om_notify_shop_floor()
        return res

    def unlink(self):
        self._om_notify_shop_floor()
        return super().unlink()

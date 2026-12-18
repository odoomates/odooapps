from odoo import fields, models


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    def _prepare_timeline_vals(self, duration, date_start, date_end=False, employee_id=None):
        vals = super()._prepare_timeline_vals(duration, date_start, date_end=date_end, employee_id=employee_id)
        employee = self.env['hr.employee'].browse(employee_id or []) or self.env['om.mrp.shop.floor']._operator()
        if employee:
            vals.update({
                'employee_id': employee.id,
                'description': self.env._("Time Tracking: %(user)s", user=employee.sudo().name),
            })
        return vals

    def button_start(self, raise_on_invalid_state=False):
        """ The user of the tablet may have a timer already, for another operator: this one gets his own. """
        res = super().button_start(raise_on_invalid_state=raise_on_invalid_state)
        employee = self.env['om.mrp.shop.floor']._operator()
        if employee:
            for workorder in self.filtered(lambda wo: wo.state == 'progress' and wo._should_start_timer()):
                if not workorder.time_ids.filtered(lambda timer: not timer.date_end and timer.employee_id == employee):
                    self.env['mrp.workcenter.productivity'].create(
                        workorder._prepare_timeline_vals(workorder.duration, fields.Datetime.now()))
        return res

    def end_previous(self, doall=False):
        """ From the Shop Floor screen: the timer of the operator, not any timer of the tablet. """
        floor = self.env['om.mrp.shop.floor']
        if doall or not floor._is_shop_floor():
            return super().end_previous(doall=doall)
        for workorder in self:
            floor._own_timers(workorder)._close()
        return True

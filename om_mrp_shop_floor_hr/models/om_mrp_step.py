from odoo import fields, models


class OmMrpWorkorderStep(models.Model):
    _inherit = 'om.mrp.workorder.step'

    done_employee_id = fields.Many2one('hr.employee', string="Done By (Employee)", readonly=True, copy=False)

    def _record_author(self, is_done):
        return {
            **super()._record_author(is_done),
            'done_employee_id': self.env['om.mrp.shop.floor']._operator().id if is_done else False,
        }

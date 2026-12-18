from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    om_operator_required = fields.Boolean(
        string="Operators Sign In",
        help="On the Shop Floor screen, an employee signs in with a badge or a PIN before working on "
             "the orders of this work centre.")


class MrpWorkcenterProductivity(models.Model):
    _inherit = 'mrp.workcenter.productivity'

    employee_id = fields.Many2one(
        'hr.employee', index='btree_not_null', check_company=True,
        help="The operator who signed in on the Shop Floor screen.")

    @api.constrains('workorder_id')
    def _check_open_time_ids(self):
        """ One running timer per user and work order; several employees can share the user of a
        tablet: there it is one per employee. """
        shared = self.workorder_id.filtered(
            lambda workorder: workorder.time_ids.filtered(lambda timer: not timer.date_end and timer.employee_id))
        for workorder in shared:
            seen = set()
            for timer in workorder.time_ids.filtered(lambda timer: not timer.date_end):
                key = (timer.employee_id.id, False if timer.employee_id else timer.user_id.id)
                if key in seen:
                    raise ValidationError(self.env._(
                        "%(employee)s is already working on %(workorder)s.",
                        employee=timer.employee_id.sudo().name or timer.user_id.name, workorder=workorder.display_name))
                seen.add(key)
        others = self.filtered(lambda timer: timer.workorder_id not in shared)
        return super(MrpWorkcenterProductivity, others)._check_open_time_ids()

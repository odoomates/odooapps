from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    om_cost_sheet_ids = fields.One2many(
        'om.cost.sheet', 'project_id', string="Cost Sheets", groups='om_cost_sheet.group_cost_sheet_user')
    om_cost_sheet_count = fields.Integer(
        compute='_compute_om_cost_sheet_count', groups='om_cost_sheet.group_cost_sheet_user')

    def _compute_om_cost_sheet_count(self):
        for project in self:
            project.om_cost_sheet_count = len(project.om_cost_sheet_ids)

    def action_view_om_actual_costs(self):
        return self.env['om.cost.sheet.actual']._get_project_action(self)

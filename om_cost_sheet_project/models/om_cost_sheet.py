from odoo import api, fields, models
from odoo.exceptions import UserError


class OmCostSheet(models.Model):
    _inherit = 'om.cost.sheet'

    project_id = fields.Many2one(
        'project.project', check_company=True, copy=False, index='btree_not_null', tracking=True,
        help="The costs of this project are compared with the cost sheet.")
    project_actual_cost = fields.Monetary(string="Actual Cost", compute='_compute_project_actual_cost')

    def _compute_project_actual_cost(self):
        costs = self.env['om.cost.sheet.actual']._get_actual_costs(self.project_id)
        for sheet in self:
            sheet.project_actual_cost = costs.get(sheet.project_id.id, 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        sheets = super().create(vals_list)
        sheets._ensure_project_account()
        return sheets

    def write(self, vals):
        res = super().write(vals)
        if vals.get('project_id'):
            self._ensure_project_account()
        return res

    def _ensure_project_account(self):
        """ The costs of a project are those of its analytic account """
        for project in self.project_id.sudo().filtered(lambda project: not project.account_id):
            project._create_analytic_account()

    def action_create_project(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(self.env._("Confirm the cost sheet first."))
        if not self.project_id:
            self.project_id = self.env['project.project'].create({
                'name': self.title,
                'partner_id': self.partner_id.id,
                'company_id': self.company_id.id,
            })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'project.project',
            'view_mode': 'form',
            'res_id': self.project_id.id,
        }

    def action_new_revision(self):
        action = super().action_new_revision()
        self.browse(action['res_id']).project_id = self.project_id
        return action

    def action_view_actual_costs(self):
        return self.env['om.cost.sheet.actual']._get_project_action(self.project_id)

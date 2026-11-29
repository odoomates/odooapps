from odoo import api, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        self.env['followup.followup']._create_default_plans(companies)
        return companies

    def _followup_branches(self):
        """ The companies whose open items are followed up together with `self`: the main company of `self`
        and all its branches """
        return self.sudo().with_context(active_test=False).search([('id', 'child_of', self.root_id.ids)])

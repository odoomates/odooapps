from odoo import api, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        self.env['followup.followup']._create_default_plans(companies)
        return companies

    def _followup_branches(self):
        """ The companies sharing the follow-up settings of the customers with `self`: the main company of
        `self` and all its branches """
        return self.sudo().with_context(active_test=False).search([('id', 'child_of', self.root_id.ids)])

    def _followup_other_companies(self):
        """ The companies of the group of `self` whose open items `self` does not follow up: for a branch, its
        main company and the other branches """
        return self._followup_branches() - self._followup_scope()

    def _followup_scope(self):
        """ The companies whose open items are followed up from `self`: `self` and its own branches. A main
        company sees its branches; a branch sees neither its main company nor the other branches. """
        return self.sudo().with_context(active_test=False).search([('id', 'child_of', self.ids)])

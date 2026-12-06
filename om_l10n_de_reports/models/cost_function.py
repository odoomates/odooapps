from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmL10nDeCostFunction(models.Model):
    """Where the cost of sales method of § 275 (3) HGB puts an expense account: the share of its balance that is
    cost of sales, selling expenses, general administrative expenses or other operating expenses. An account may
    be spread over several functions (e.g. 60 % cost of sales, 40 % selling); what is not mapped goes to the
    function of its HGB item."""
    _name = 'om.l10n.de.cost.function'
    _description = 'Cost of Sales Mapping (Germany)'
    _order = 'company_id, account_id, function'
    _check_company_auto = True

    _account_function_uniq = models.Constraint(
        'UNIQUE(company_id, account_id, function)',
        "This account already has a share for this function.",
    )
    _percent_range = models.Constraint(
        'CHECK(percent > 0 AND percent <= 100)',
        "The share is more than 0 % and at most 100 %.",
    )

    company_id = fields.Many2one('res.company', string='Company', required=True, index=True,
                                 default=lambda self: self.env.company)
    account_id = fields.Many2one(
        'account.account', string='Account', required=True, check_company=True, ondelete='cascade',
        domain="[('internal_group', '=', 'expense')]")
    function = fields.Selection(
        [('cost_of_sales', 'Cost of Sales'),
         ('selling', 'Selling Expenses'),
         ('administration', 'General Administrative Expenses'),
         ('other', 'Other Operating Expenses')],
        string='Function', required=True, default='cost_of_sales')
    percent = fields.Float(string='Share (%)', required=True, default=100.0, digits=(5, 2))

    @api.constrains('account_id', 'percent', 'company_id')
    def _check_total(self):
        for mapping in self:
            total = sum(self.search([('company_id', '=', mapping.company_id.id),
                                     ('account_id', '=', mapping.account_id.id)]).mapped('percent'))
            if total > 100.0 + 1e-6:
                raise ValidationError(self.env._(
                    "The shares of %(account)s add up to %(total)s %%: at most 100 %%.",
                    account=mapping.account_id.display_name, total=round(total, 2)))

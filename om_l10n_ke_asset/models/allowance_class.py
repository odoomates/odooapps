from odoo import api, fields, models


class OmL10nKeAllowanceClass(models.Model):
    """A class of the Second Schedule to the Income Tax Act (Kenya) with its capital allowance: a rate of the cost a
    year, on a straight line, and a higher rate in the first year of use for some classes."""
    _name = 'om.l10n.ke.allowance.class'
    _description = 'Capital Allowance Class (Kenya)'
    _order = 'sequence, id'

    name = fields.Char(string='Class', required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    first_year_rate = fields.Float(
        string='First Year Rate (%)', digits=(16, 2),
        help="Rate of the cost allowed in the year of income the asset is first used, when the class has one (e.g. "
             "50% for machinery used for manufacture); empty: the yearly rate.")
    rate = fields.Float(string='Yearly Rate (%)', digits=(16, 2), required=True,
                        help="Rate of the cost allowed each year of income, on a straight line, until the cost is "
                             "fully allowed.")
    company_id = fields.Many2one('res.company', index=True,
                                 help="Leave empty to share the class with all companies.")
    note = fields.Text(string='Notes')

    _rate_range = models.Constraint(
        'CHECK(rate > 0 AND rate <= 100)', 'The yearly rate must be above 0 and at most 100%.')
    _first_year_rate_range = models.Constraint(
        'CHECK(first_year_rate >= 0 AND first_year_rate <= 100)', 'The first year rate must be between 0 and 100%.')

    @api.depends('name', 'rate', 'first_year_rate')
    def _compute_display_name(self):
        def pct(value):
            return ('%.2f' % value).rstrip('0').rstrip('.')
        for allowance_class in self:
            rates = '%s%%' % pct(allowance_class.rate)
            if allowance_class.first_year_rate and allowance_class.first_year_rate != allowance_class.rate:
                rates = '%s%% then %s' % (pct(allowance_class.first_year_rate), rates)
            allowance_class.display_name = '%s (%s)' % (allowance_class.name, rates)

    def _om_ke_rate(self, year_index):
        """The rate of the cost allowed in the year of use ``year_index`` (0: the first year)."""
        self.ensure_one()
        if year_index == 0 and self.first_year_rate:
            return self.first_year_rate
        return self.rate

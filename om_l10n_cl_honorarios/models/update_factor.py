from odoo import api, fields, models

MONTHS = [(str(month), name) for month, name in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
     'December'], start=1)]


class OmL10nClUpdateFactor(models.Model):
    """The update factors of the SII (factores de actualización) of a commercial year: the amount withheld in a
    month times the factor of the month gives the amount updated to 31 December, as the sworn statements ask."""
    _name = 'om.l10n.cl.update.factor'
    _description = 'Chile Update Factor'
    _order = 'year desc, month_number'

    year = fields.Integer(string='Commercial Year', required=True, default=lambda self: fields.Date.today().year - 1)
    month = fields.Selection(MONTHS, required=True)
    month_number = fields.Integer(compute='_compute_month_number', store=True)
    factor = fields.Float(required=True, default=1.0, digits=(16, 3),
                          help="Factor of the SII that updates an amount of the month to 31 December.")

    _year_month_uniq = models.Constraint('unique(year, month)', 'There is already a factor for this month.')

    @api.depends('month')
    def _compute_month_number(self):
        for factor in self:
            factor.month_number = int(factor.month or 0)

    @api.depends('year', 'month')
    def _compute_display_name(self):
        months = dict(MONTHS)
        for factor in self:
            factor.display_name = '%s %s' % (months.get(factor.month, ''), factor.year or '')

    @api.model
    def _om_cl_factors(self, year):
        """{month number: factor} of ``year``; a month without a factor is missing from the dict."""
        return {factor.month_number: factor.factor for factor in self.search([('year', '=', year)])}

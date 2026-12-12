from odoo import api, fields, models

DEFAULT_THRESHOLD = 460000.0


class OmL10nFrIntrastatYear(models.Model):
    _name = 'om.l10n.fr.intrastat.year'
    _description = 'French EMEBI Year'
    _order = 'year desc'
    _rec_name = 'year'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(required=True, default=lambda self: fields.Date.context_today(self).year)
    survey_arrival = fields.Boolean(
        string='Survey of Arrivals',
        help="The customs selected the company for the statistical survey (EMEBI) of its arrivals this year "
             "(letter \"lettre-avis\" received). A monthly answer is then due, also for a month without arrivals.")
    survey_dispatch = fields.Boolean(
        string='Survey of Dispatches',
        help="The customs selected the company for the statistical survey (EMEBI) of its dispatches this year.")
    threshold_arrival = fields.Monetary(
        string='Arrivals Threshold', default=DEFAULT_THRESHOLD,
        help="Yearly value of arrivals above which the company expects to be in the survey (460,000 euros by "
             "default, the threshold of the former detailed DEB). Above it without the survey ticked, the "
             "declarations warn you to check your mail from the customs.")
    threshold_dispatch = fields.Monetary(string='Dispatches Threshold', default=DEFAULT_THRESHOLD)
    value_arrival = fields.Monetary(compute='_compute_values', string='Arrivals of the Year')
    value_dispatch = fields.Monetary(compute='_compute_values', string='Dispatches of the Year')
    above_arrival = fields.Boolean(compute='_compute_values', string='Arrivals Above Threshold')
    above_dispatch = fields.Boolean(compute='_compute_values', string='Dispatches Above Threshold')

    _year_unique = models.Constraint('UNIQUE(company_id, year)', "This year is already set for the company.")

    @api.depends('year', 'company_id', 'threshold_arrival', 'threshold_dispatch')
    def _compute_values(self):
        Declaration = self.env['om.intrastat.declaration']
        for record in self:
            for flow in ('arrival', 'dispatch'):
                declarations = Declaration.search([
                    ('company_id', '=', record.company_id.id), ('year', '=', record.year), ('flow', '=', flow)])
                value = declarations._om_fr_survey_value()
                threshold = record[f'threshold_{flow}']
                record[f'value_{flow}'] = value
                record[f'above_{flow}'] = bool(threshold) and record.currency_id.compare_amounts(value, threshold) > 0

    @api.depends('year')
    def _compute_display_name(self):
        for record in self:
            record.display_name = str(record.year or '')

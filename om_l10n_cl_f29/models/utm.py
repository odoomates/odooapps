from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmL10nClUtm(models.Model):
    """The value of the UTM (unidad tributaria mensual) month by month, entered by the user from the values the SII
    publishes: the credit carried forward of the F29 is updated by its variation (article 27 of D.L. 825)."""
    _name = 'om.l10n.cl.utm'
    _description = 'Chile UTM Value'
    _order = 'month desc'
    _rec_name = 'month'

    month = fields.Date(required=True, help="Any day of the month; kept as its first day.")
    value = fields.Float(string='UTM Value', required=True, digits=(16, 2))

    _month_uniq = models.Constraint('unique(month)', 'There is already a UTM value for this month.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('month'):
                vals['month'] = fields.Date.to_date(vals['month']).replace(day=1)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('month'):
            vals['month'] = fields.Date.to_date(vals['month']).replace(day=1)
        return super().write(vals)

    @api.constrains('value')
    def _check_value(self):
        if any(record.value <= 0 for record in self):
            raise ValidationError(self.env._("A UTM value is above zero."))

    @api.model
    def _om_cl_value(self, day):
        """The UTM of the month of ``day``, or 0.0 when it was not entered."""
        return self.search([('month', '=', day.replace(day=1))], limit=1).value

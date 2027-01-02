from odoo import api, fields, models


class OmL10nHuAssetClass(models.Model):
    """A rate of Annexes 1 and 2 of the corporate tax act (Act LXXXI of 1996)."""
    _name = 'om.l10n.hu.asset.class'
    _description = 'Hungarian Tax Depreciation Class'
    _order = 'sequence, id'

    name = fields.Char(string='Class', required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    method = fields.Selection(
        [('rate', 'Rate of the cost'), ('book', 'Book depreciation')], required=True, default='rate',
        help="Rate of the cost: a yearly rate in proportion to the days the asset is held. Book depreciation: the "
             "planned "
             "depreciation of the books is accepted (annex 1, point 5).")
    rate = fields.Float(string='Yearly Rate (%)', digits=(16, 2))
    reference = fields.Char(string='Legal Reference', help="Where the rate stands in Act LXXXI of 1996.")
    company_id = fields.Many2one('res.company', index=True,
                                 help="Leave empty to share the class with all companies.")

    _rate_range = models.Constraint(
        "CHECK(method = 'book' OR (rate > 0 AND rate <= 100))", 'The yearly rate must be above 0 and at most 100%.')

    @api.depends('name', 'rate', 'method')
    def _compute_display_name(self):
        for record in self:
            rate = ('%.2f' % record.rate).rstrip('0').rstrip('.')
            record.display_name = record.name if record.method == 'book' or not record.name else '%s (%s%%)' % (
                record.name, rate)

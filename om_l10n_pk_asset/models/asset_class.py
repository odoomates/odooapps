from odoo import api, fields, models


class OmL10nPkAssetClass(models.Model):
    _name = 'om.l10n.pk.asset.class'
    _description = 'Tax Depreciation Class (Pakistan)'
    _order = 'sequence, id'

    name = fields.Char(string='Class', required=True, translate=True)
    code = fields.Char(string='Reference',
                       help="Serial number of the Third Schedule to the Income Tax Ordinance, 2001, e.g. Part I, II.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    method = fields.Selection(
        [('wdv', 'Written Down Value (section 22)'),
         ('intangible', 'Intangible, Straight Line over its Life (section 24)'),
         ('precommencement', 'Pre-commencement, Straight Line (section 25)')],
        string='Method', required=True, default='wdv')
    rate = fields.Float(
        string='Rate (%)', digits=(16, 2),
        help="Written down value method: rate of Part I of the Third Schedule on the written down value. "
             "Pre-commencement expenditure: rate of Part III on the expenditure. Not used for intangibles.")
    useful_life = fields.Integer(
        string='Useful Life (Years)', default=15,
        help="Intangibles: normal useful life in whole years given to new assets of the class; an intangible "
             "without an ascertainable useful life is treated as having fifteen years (section 24(4)).")
    allowance_type = fields.Selection(
        [('none', 'None'), ('initial', 'Initial Allowance (section 23)'),
         ('first_year', 'First Year Allowance (section 23B)')],
        string='Allowance', required=True, default='none',
        help="Allowance given by default to new assets of the class in the tax year they are put to use; it can "
             "be changed on each asset (e.g. plant used before in Pakistan gets none).")
    cost_cap = fields.Float(
        string='Cost Cap', digits=(16, 2),
        help="Highest cost taken into account for an asset of the class (0 for none), e.g. 7,500,000 rupees for a "
             "passenger transport vehicle not plying for hire (section 22(13)(a)). When the cost is capped, the "
             "consideration on disposal is scaled by cap / actual cost (section 22(10)).")
    immovable = fields.Boolean(
        string='Immovable Property',
        help="Building or structural improvement: a consideration on disposal above the cost is taken as the cost "
             "(section 22(13)(d)). The cost of the land is never part of the cost (section 22(13)(b)).")
    company_id = fields.Many2one('res.company', string='Company', index=True,
                                 help="Leave empty to share the class with all companies.")
    note = fields.Text(string='Notes')
    unconfirmed = fields.Boolean(
        string='To Confirm',
        help="A rule of this class could not be settled from the text of the Ordinance: check it before use.")

    _rate_range = models.Constraint('CHECK(rate >= 0 AND rate <= 100)', 'The rate of a class must be between 0 and 100%.')
    _cost_cap_positive = models.Constraint('CHECK(cost_cap >= 0)', 'The cost cap cannot be negative.')
    _useful_life_positive = models.Constraint('CHECK(useful_life >= 0)', 'The useful life cannot be negative.')

    @api.depends('name', 'rate', 'method')
    def _compute_display_name(self):
        for asset_class in self:
            if asset_class.method == 'intangible':
                asset_class.display_name = asset_class.name
            else:
                asset_class.display_name = '%s (%s%%)' % (
                    asset_class.name, ('%.2f' % asset_class.rate).rstrip('0').rstrip('.'))

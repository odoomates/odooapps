from odoo import api, fields, models


class OmL10nInAssetBlock(models.Model):
    _name = 'om.l10n.in.asset.block'
    _description = 'Income-tax Block of Assets'
    _order = 'sequence, id'

    name = fields.Char(string='Block', required=True, translate=True)
    code = fields.Char(string='Reference', help="Item of New Appendix I of the Income-tax Rules, e.g. III(5).")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    asset_type = fields.Selection(
        [('tangible', 'Tangible'), ('intangible', 'Intangible')], string='Type', required=True, default='tangible')
    rate = fields.Float(string='Rate (%)', digits=(16, 2), required=True,
                        help="Depreciation rate on the written down value of the block.")
    additional_allowed = fields.Boolean(
        string='Additional Depreciation',
        help="New assets of this block may get the additional depreciation of section 32(1)(iia) (new plant and "
             "machinery of a manufacturing business), when it is turned on in the settings.")
    company_id = fields.Many2one('res.company', string='Company', index=True,
                                 help="Leave empty to share the block with all companies.")
    note = fields.Text(string='Notes')
    unconfirmed = fields.Boolean(
        string='To Confirm',
        help="The rate of this block could not be checked against the official table: check it before use.")

    _rate_range = models.Constraint('CHECK(rate >= 0 AND rate <= 100)', 'The rate of a block must be between 0 and 100%.')

    @api.depends('name', 'rate')
    def _compute_display_name(self):
        for block in self:
            block.display_name = '%s (%s%%)' % (block.name, ('%.2f' % block.rate).rstrip('0').rstrip('.'))

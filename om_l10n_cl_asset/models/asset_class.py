from odoo import api, fields, models


class OmL10nClAssetClass(models.Model):
    """A line of the table of useful lives of the SII (Resolución N° 43 of 2002): the normal useful life of the asset
    and its accelerated life (one third of the normal life, article 31 N° 5 of the Ley sobre Impuesto a la Renta)."""
    _name = 'om.l10n.cl.asset.class'
    _description = 'Chile SII Useful Life'
    _order = 'sequence, id'

    name = fields.Char(string='Asset', required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    section = fields.Selection([('a', 'A - Generic assets'), ('b', 'B - Construction industry'), ('other', 'Other')],
                               default='other', required=True)
    number = fields.Integer()
    normal_life = fields.Integer(string='Normal Life (Years)', required=True)
    accelerated_life = fields.Integer(string='Accelerated Life (Years)', required=True)
    company_id = fields.Many2one('res.company', index=True,
                                 help="Leave empty to share the line with all companies.")
    note = fields.Text(string='Notes')

    _normal_life_positive = models.Constraint('CHECK(normal_life > 0)', 'The normal useful life must be positive.')
    _accelerated_life_positive = models.Constraint(
        'CHECK(accelerated_life > 0 AND accelerated_life <= normal_life)',
        'The accelerated life must be positive and not longer than the normal life.')

    @api.depends('name', 'section', 'number', 'normal_life', 'accelerated_life')
    def _compute_display_name(self):
        for line in self:
            prefix = '%s.%s ' % (line.section.upper(), line.number) if line.section in ('a', 'b') and line.number \
                else ''
            line.display_name = '%s%s (%s/%s)' % (prefix, line.name or '', line.normal_life, line.accelerated_life)

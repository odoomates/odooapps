from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmL10nIdAssetGroup(models.Model):
    _name = 'om.l10n.id.asset.group'
    _description = 'Indonesian Fiscal Asset Group'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection([('non_building', 'Not a Building'), ('building', 'Building')], required=True,
                            default='non_building')
    useful_life = fields.Integer(string='Useful Life (Years)', required=True)
    straight_line_rate = fields.Float(string='Straight Line Rate (%)', digits=(16, 4), required=True)
    declining_rate = fields.Float(
        string='Declining Balance Rate (%)', digits=(16, 4),
        help="Empty for buildings: they are depreciated on a straight line only.")
    xml_label = fields.Char(
        string='Coretax Group', required=True,
        help="Value of GroupOfAsset in the Lampiran 9 XML of the annual corporate income tax return.")
    note = fields.Text()

    _code_uniq = models.Constraint('UNIQUE(code)', 'The code of a fiscal asset group must be unique.')

    @api.constrains('useful_life', 'straight_line_rate', 'declining_rate', 'kind')
    def _check_rates(self):
        for group in self:
            if group.useful_life <= 0 or group.straight_line_rate <= 0:
                raise ValidationError(self.env._('A fiscal asset group needs a useful life and a straight line rate.'))
            if group.kind == 'building' and group.declining_rate:
                raise ValidationError(self.env._('Buildings are depreciated on a straight line only.'))


class OmL10nIdAssetCode(models.Model):
    _name = 'om.l10n.id.asset.code'
    _description = 'Indonesian Asset Code (Coretax)'
    _order = 'sequence, code'
    _rec_names_search = ['code', 'name', 'name_id']

    code = fields.Char(required=True, size=4)
    name = fields.Char(required=True, translate=True)
    name_id = fields.Char(string='Indonesian Name')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection([('tangible', 'Depreciation (tangible)'), ('intangible', 'Amortization (intangible)')],
                            required=True, default='tangible')
    building = fields.Boolean(help="Building codes take a building group (permanent or non-permanent).")

    _code_uniq = models.Constraint('UNIQUE(code)', 'The asset code must be unique.')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for code in self:
            code.display_name = '%s %s' % (code.code, code.name)

from odoo import api, fields, models
from odoo.exceptions import ValidationError

FISCAL_METHODS = [('sl', 'Straight Line'), ('db', 'Declining Balance')]


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_id_group_id = fields.Many2one(
        'om.l10n.id.asset.group', string='Fiscal Group (Indonesia)', tracking=True,
        help="Group of the Indonesian income tax depreciation (PMK 72/2023) of the assets of this category. Leave "
             "empty for assets that are not depreciated for tax, e.g. land.")
    om_id_method = fields.Selection(FISCAL_METHODS, string='Fiscal Method (Indonesia)', default='sl', tracking=True)
    om_id_code_id = fields.Many2one('om.l10n.id.asset.code', string='Coretax Asset Code', tracking=True)


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_id_group_id = fields.Many2one(
        'om.l10n.id.asset.group', string='Fiscal Group', tracking=True, index='btree_not_null',
        compute='_compute_om_id_from_category', store=True, readonly=False, precompute=True,
        help="Group of the Indonesian income tax depreciation; taken from the category. Leave empty to keep the "
             "asset out of the fiscal register.")
    om_id_method = fields.Selection(
        FISCAL_METHODS, string='Fiscal Method (Indonesia)', tracking=True,
        compute='_compute_om_id_from_category', store=True, readonly=False, precompute=True)
    om_id_code_id = fields.Many2one(
        'om.l10n.id.asset.code', string='Coretax Asset Code', tracking=True,
        compute='_compute_om_id_from_category', store=True, readonly=False, precompute=True)
    om_id_acquisition_date = fields.Date(
        string='Fiscal Acquisition Date', tracking=True, compute='_compute_om_id_acquisition_date', store=True,
        readonly=False, precompute=True,
        help="Month of the expenditure: the fiscal depreciation starts in this month.")
    om_id_cost = fields.Monetary(
        string='Fiscal Cost', tracking=True, compute='_compute_om_id_cost', store=True, readonly=False,
        precompute=True, help="Acquisition cost for tax; the gross value of the asset by default.")
    om_id_useful_life = fields.Integer(
        string='Fiscal Useful Life (Years)', tracking=True, compute='_compute_om_id_useful_life', store=True,
        readonly=False, precompute=True,
        help="Useful life of the group. A building may use a longer actual useful life (PMK 72/2023).")
    om_id_opening_date = fields.Date(
        string='Fiscal Figures Taken Over On', tracking=True,
        help="For an asset depreciated for tax before it was recorded here: last day of the fiscal year up to "
             "which the accumulated fiscal depreciation below was taken.")
    om_id_opening_accumulated = fields.Monetary(
        string='Accumulated Fiscal Depreciation Taken Over', tracking=True)

    @api.depends('category_id', 'parent_id')
    def _compute_om_id_from_category(self):
        for asset in self:
            source = asset.parent_id or asset.category_id
            if source:
                asset.om_id_group_id = source.om_id_group_id
                asset.om_id_method = source.om_id_method or 'sl'
                asset.om_id_code_id = source.om_id_code_id
            elif not asset.om_id_method:
                asset.om_id_method = 'sl'

    @api.depends('date')
    def _compute_om_id_acquisition_date(self):
        for asset in self:
            if asset.date and (not asset.om_id_acquisition_date or asset.state == 'draft'):
                asset.om_id_acquisition_date = asset.date

    @api.depends('value')
    def _compute_om_id_cost(self):
        for asset in self:
            if not asset.om_id_cost or asset.state == 'draft':
                asset.om_id_cost = asset.value

    @api.depends('om_id_group_id')
    def _compute_om_id_useful_life(self):
        for asset in self:
            asset.om_id_useful_life = asset.om_id_group_id.useful_life

    @api.constrains('om_id_group_id', 'om_id_method', 'om_id_useful_life', 'om_id_code_id')
    def _check_om_id_fiscal(self):
        for asset in self:
            group = asset.om_id_group_id
            if not group:
                continue
            if group.kind == 'building':
                if asset.om_id_method == 'db':
                    raise ValidationError(self.env._(
                        '%s: buildings are depreciated on a straight line only.', asset.name))
                if asset.om_id_useful_life < group.useful_life:
                    raise ValidationError(self.env._(
                        '%(asset)s: the fiscal useful life of a building cannot be shorter than %(years)s years.',
                        asset=asset.name, years=group.useful_life))
            elif asset.om_id_useful_life != group.useful_life:
                raise ValidationError(self.env._(
                    '%(asset)s: the fiscal useful life of %(group)s is %(years)s years.',
                    asset=asset.name, group=group.name, years=group.useful_life))
            code = asset.om_id_code_id
            if code and code.building != (group.kind == 'building'):
                raise ValidationError(self.env._(
                    '%(asset)s: the asset code %(code)s needs a %(kind)s group.', asset=asset.name,
                    code=code.code, kind=self.env._('building') if code.building else self.env._('non-building')))

    def _om_id_rate(self):
        """ Yearly fiscal rate in percent of the asset's method and useful life. """
        self.ensure_one()
        group = self.om_id_group_id
        if self.om_id_method == 'db':
            return group.declining_rate
        if group.kind == 'building' and self.om_id_useful_life and self.om_id_useful_life != group.useful_life:
            return 100.0 / self.om_id_useful_life
        return group.straight_line_rate

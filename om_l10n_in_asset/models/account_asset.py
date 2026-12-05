from odoo import api, fields, models


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_in_block_id = fields.Many2one(
        'om.l10n.in.asset.block', string='Income-tax Block', tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Block of assets of the Income-tax Act the assets of this category belong to. Leave empty for assets "
             "outside the tax depreciation, e.g. land.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_in_block_id = fields.Many2one(
        'om.l10n.in.asset.block', string='Income-tax Block', tracking=True, index='btree_not_null',
        compute='_compute_om_in_block_id', store=True, readonly=False, precompute=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Block of assets of the Income-tax Act; taken from the category. Leave empty to keep the asset out of "
             "the income-tax depreciation register.")
    om_in_put_to_use_date = fields.Date(
        string='Put to Use On', tracking=True, compute='_compute_om_in_put_to_use_date', store=True,
        readonly=False, precompute=True,
        help="Date the asset was first put to use: it decides the financial year of the addition in the income-tax "
             "register and the half rate when the asset is used less than 180 days in that year.")
    om_in_additional = fields.Boolean(
        string='Additional Depreciation', tracking=True, compute='_compute_om_in_additional', store=True,
        readonly=False, precompute=True,
        help="New plant or machinery eligible to the additional depreciation of section 32(1)(iia) (not a "
             "second-hand asset, office appliance, road vehicle, ship or aircraft).")

    @api.depends('category_id', 'parent_id')
    def _compute_om_in_block_id(self):
        for asset in self:
            if asset.parent_id:
                asset.om_in_block_id = asset.parent_id.om_in_block_id
            elif asset.category_id:
                asset.om_in_block_id = asset.category_id.om_in_block_id

    @api.depends('date')
    def _compute_om_in_put_to_use_date(self):
        for asset in self:
            if asset.date and (not asset.om_in_put_to_use_date or asset.state == 'draft'):
                asset.om_in_put_to_use_date = asset.date

    @api.depends('om_in_block_id', 'parent_id')
    def _compute_om_in_additional(self):
        for asset in self:
            if asset.parent_id:
                asset.om_in_additional = asset.parent_id.om_in_additional
            else:
                asset.om_in_additional = asset.om_in_block_id.additional_allowed

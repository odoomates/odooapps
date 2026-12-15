from odoo import api, fields, models

CLASS_DOMAIN = "['|', ('company_id', '=', False), ('company_id', '=', company_id)]"


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_hu_class_id = fields.Many2one(
        'om.l10n.hu.asset.class', string='Hungary Tax Depreciation Class', domain=CLASS_DOMAIN,
        help="Hungary: the rate of Annex 1 or 2 of the corporate tax act for the assets of this category. Leave empty "
             "for "
             "the assets without tax depreciation, e.g. land.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_hu_class_id = fields.Many2one(
        'om.l10n.hu.asset.class', string='Hungary Tax Depreciation Class', index='btree_not_null',
        compute='_compute_om_hu_class_id', store=True, readonly=False, precompute=True, domain=CLASS_DOMAIN,
        help="Hungary: the rate of the corporate tax act, taken from the category. Leave empty to keep the asset out "
             "of "
             "the tax depreciation.")
    om_hu_use_date = fields.Date(
        string='Hungary Commissioning Date', compute='_compute_om_hu_use_date', store=True, readonly=False,
        precompute=True, help="Hungary: the day the asset was put into use (uzembe helyezes): the tax depreciation "
                              "starts "
                              "on it.")
    om_hu_prior_depreciation = fields.Monetary(
        string='Hungary Tax Depreciation Already Taken', copy=False,
        help="Hungary: the tax depreciation taken before the first register kept in Odoo. Leave empty to work it out "
             "with "
             "the rate of the class from the commissioning date.")

    @api.depends('category_id', 'parent_id')
    def _compute_om_hu_class_id(self):
        for asset in self:
            if asset.parent_id:
                asset.om_hu_class_id = asset.parent_id.om_hu_class_id
            elif asset.category_id:
                asset.om_hu_class_id = asset.category_id.om_hu_class_id

    @api.depends('date')
    def _compute_om_hu_use_date(self):
        for asset in self:
            if asset.date and (not asset.om_hu_use_date or asset.state == 'draft'):
                asset.om_hu_use_date = asset.date

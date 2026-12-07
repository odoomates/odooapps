from odoo import api, fields, models


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_ke_class_id = fields.Many2one(
        'om.l10n.ke.allowance.class', string='Kenya Capital Allowance Class',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Kenya: the class of the Second Schedule the assets of this category belong to. Leave empty for the "
             "assets that get no capital allowance, e.g. land.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_ke_class_id = fields.Many2one(
        'om.l10n.ke.allowance.class', string='Kenya Capital Allowance Class', index='btree_not_null',
        compute='_compute_om_ke_class_id', store=True, readonly=False, precompute=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Kenya: the class of the Second Schedule; taken from the category. Leave empty to keep the asset out "
             "of the capital allowances.")
    om_ke_first_use_date = fields.Date(
        string='Kenya First Use Date', compute='_compute_om_ke_first_use_date', store=True, readonly=False,
        precompute=True,
        help="Kenya: the date the asset was first used in the business: its year of income gets the first year "
             "rate.")

    @api.depends('category_id', 'parent_id')
    def _compute_om_ke_class_id(self):
        for asset in self:
            if asset.parent_id:
                asset.om_ke_class_id = asset.parent_id.om_ke_class_id
            elif asset.category_id:
                asset.om_ke_class_id = asset.category_id.om_ke_class_id

    @api.depends('date')
    def _compute_om_ke_first_use_date(self):
        for asset in self:
            if asset.date and (not asset.om_ke_first_use_date or asset.state == 'draft'):
                asset.om_ke_first_use_date = asset.date

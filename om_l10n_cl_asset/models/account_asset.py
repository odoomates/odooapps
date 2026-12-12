from odoo import api, fields, models

METHODS = [
    ('normal', 'Normal (SII useful life)'),
    ('accelerated', 'Accelerated (one third, art. 31 N° 5)'),
    ('accelerated_tenth', 'Accelerated (one tenth, art. 31 N° 5 bis)'),
    ('instant', 'Instant (Pro Pyme, art. 14 D)'),
    ('none', 'No tax depreciation'),
]


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_cl_class_id = fields.Many2one(
        'om.l10n.cl.asset.class', string='Chile SII Useful Life',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Chile: the line of the table of useful lives of the SII the assets of this category belong to.")
    om_cl_method = fields.Selection(METHODS, string='Chile Tax Depreciation', default='normal',
                                    help="Chile: how the assets of this category are depreciated for tax.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_cl_class_id = fields.Many2one(
        'om.l10n.cl.asset.class', string='Chile SII Useful Life', index='btree_not_null',
        compute='_compute_om_cl_tax', store=True, readonly=False, precompute=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Chile: the line of the table of useful lives of the SII; taken from the category.")
    om_cl_method = fields.Selection(
        METHODS, string='Chile Tax Depreciation', compute='_compute_om_cl_tax', store=True, readonly=False,
        precompute=True, help="Chile: how the asset is depreciated for tax; taken from the category.")
    om_cl_use_date = fields.Date(
        string='Chile Date of Use', compute='_compute_om_cl_use_date', store=True, readonly=False, precompute=True,
        help="Chile: the date the asset started to be used in the business: the tax depreciation starts that month.")

    @api.depends('category_id', 'parent_id')
    def _compute_om_cl_tax(self):
        for asset in self:
            source = asset.parent_id or asset.category_id
            if source:
                asset.om_cl_class_id = source.om_cl_class_id
                asset.om_cl_method = source.om_cl_method or 'normal'
            elif not asset.om_cl_method:
                asset.om_cl_method = 'normal'

    @api.depends('date')
    def _compute_om_cl_use_date(self):
        for asset in self:
            if asset.date and (not asset.om_cl_use_date or asset.state == 'draft'):
                asset.om_cl_use_date = asset.date

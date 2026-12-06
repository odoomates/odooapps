from odoo import api, fields, models


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    om_pk_class_id = fields.Many2one(
        'om.l10n.pk.asset.class', string='Tax Depreciation Class', tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Class of the Third Schedule to the Income Tax Ordinance, 2001 the assets of this category belong to. "
             "Leave empty for assets outside the tax depreciation, e.g. land.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    om_pk_class_id = fields.Many2one(
        'om.l10n.pk.asset.class', string='Tax Depreciation Class', tracking=True, index='btree_not_null',
        compute='_compute_om_pk_class_id', store=True, readonly=False, precompute=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Class of the Third Schedule; taken from the category. Leave empty to keep the asset out of the tax "
             "depreciation register.")
    om_pk_method = fields.Selection(related='om_pk_class_id.method', string='Tax Method')
    om_pk_put_to_use_date = fields.Date(
        string='Tax Put to Use On', tracking=True, compute='_compute_om_pk_put_to_use_date', store=True,
        readonly=False, precompute=True,
        help="Date the asset was first used in the business: it decides the tax year of the addition, of the "
             "initial allowance and, for an intangible, the days used in that year.")
    om_pk_allowance_type = fields.Selection(
        [('none', 'None'), ('initial', 'Initial Allowance (section 23)'),
         ('first_year', 'First Year Allowance (section 23B)')],
        string='Allowance', tracking=True, compute='_compute_om_pk_allowance_type', store=True, readonly=False,
        precompute=True,
        help="Initial allowance: eligible depreciable asset placed into service in Pakistan for the first time (not "
             "a road vehicle unless plying for hire, furniture, plant used before in Pakistan or immovable property). "
             "First year allowance: plant, machinery and equipment for alternate energy of an industrial undertaking "
             "owned and managed by a company, in lieu of the initial allowance.")
    om_pk_business_use = fields.Float(
        string='Business Use (%)', digits=(16, 2), default=100.0, tracking=True,
        help="Part of the use of the asset in deriving business income chargeable to tax (sections 22(3) and "
             "24(5)).")
    om_pk_useful_life = fields.Integer(
        string='Tax Useful Life (Years)', tracking=True, compute='_compute_om_pk_useful_life', store=True,
        readonly=False, precompute=True,
        help="Intangibles: normal useful life in whole years (fifteen years when it cannot be ascertained).")
    om_pk_excluded = fields.Boolean(
        string='Withholding Not Deposited', tracking=True,
        help="The income tax to withhold under section 152 or 153 on the payment for this asset was not deducted "
             "and deposited: no tax depreciation is allowed (proviso to section 22(1)); the asset stays out of the "
             "register.")

    _om_pk_business_use_range = models.Constraint(
        'CHECK(om_pk_business_use >= 0 AND om_pk_business_use <= 100)',
        'The business use must be between 0 and 100%.')

    @api.depends('category_id', 'parent_id')
    def _compute_om_pk_class_id(self):
        for asset in self:
            if asset.parent_id:
                asset.om_pk_class_id = asset.parent_id.om_pk_class_id
            elif asset.category_id:
                asset.om_pk_class_id = asset.category_id.om_pk_class_id

    @api.depends('date')
    def _compute_om_pk_put_to_use_date(self):
        for asset in self:
            if asset.date and (not asset.om_pk_put_to_use_date or asset.state == 'draft'):
                asset.om_pk_put_to_use_date = asset.date

    @api.depends('om_pk_class_id', 'parent_id')
    def _compute_om_pk_allowance_type(self):
        for asset in self:
            if asset.parent_id:
                asset.om_pk_allowance_type = asset.parent_id.om_pk_allowance_type or 'none'
            else:
                asset.om_pk_allowance_type = asset.om_pk_class_id.allowance_type or 'none'

    @api.depends('om_pk_class_id')
    def _compute_om_pk_useful_life(self):
        for asset in self:
            asset.om_pk_useful_life = asset.om_pk_class_id.useful_life if asset.om_pk_class_id else 0

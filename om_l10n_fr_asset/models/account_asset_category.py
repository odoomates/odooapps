from odoo import api, fields, models
from odoo.exceptions import ValidationError

FISCAL_METHODS = [
    ('linear', 'Linear'),
    ('degressive', 'Degressive'),
]
FISCAL_METHOD_HELP = (
    "Depreciation allowed by the tax rules, compared every fiscal year with the accounting depreciation.\n"
    "  * Linear: the value spread evenly over the fiscal duration, prorata temporis from the fiscal start date.\n"
    "  * Degressive (French tax code, art. 39 A): linear rate times the coefficient, applied to the value left at "
    "the start of each fiscal year, from the first day of the month of the fiscal start date; it switches to linear "
    "when spreading the value left over the remaining years gives more."
)


def _degressive_coefficient(years):
    """ Coefficient of the French degressive depreciation (CGI art. 39 A) for a duration of `years`. """
    if years < 3:
        return 0.0
    if years <= 4:
        return 1.25
    if years <= 6:
        return 1.75
    return 2.25


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    derogatory = fields.Boolean(
        string='Derogatory Depreciation', tracking=True,
        help="The assets of this depreciation model get a fiscal depreciation plan: every fiscal year, the fiscal "
             "depreciation above the accounting depreciation is booked as derogatory depreciation "
             "(amortissement dérogatoire).")
    fiscal_method = fields.Selection(
        FISCAL_METHODS, default='linear', tracking=True, help=FISCAL_METHOD_HELP)
    fiscal_duration = fields.Integer(default=5, tracking=True,
                                     help="Duration of the fiscal depreciation, in years.")
    fiscal_coefficient = fields.Float(
        string='Degressive Coefficient', digits=(16, 2), tracking=True,
        compute='_compute_fiscal_coefficient', store=True, readonly=False,
        help="1.25 for 3 or 4 years, 1.75 for 5 or 6 years, 2.25 above 6 years (French tax code, art. 39 A).")
    derogatory_account_id = fields.Many2one(
        'account.account', string='Derogatory Depreciation Account', tracking=True, check_company=True,
        compute='_compute_derogatory_accounts', store=True, readonly=False,
        help="Balance sheet account of the derogatory depreciation (PCG 145).")
    derogatory_expense_account_id = fields.Many2one(
        'account.account', string='Derogatory Allowance Account', tracking=True, check_company=True,
        compute='_compute_derogatory_accounts', store=True, readonly=False,
        help="Expense of the allowances (PCG 6872).")
    derogatory_income_account_id = fields.Many2one(
        'account.account', string='Derogatory Reversal Account', tracking=True, check_company=True,
        compute='_compute_derogatory_accounts', store=True, readonly=False,
        help="Income of the reversals (PCG 7872).")

    @api.onchange('method')
    def _onchange_method_derogatory(self):
        if self.method == 'none':
            self.derogatory = False

    @api.depends('fiscal_method', 'fiscal_duration')
    def _compute_fiscal_coefficient(self):
        for category in self:
            category.fiscal_coefficient = _degressive_coefficient(category.fiscal_duration) \
                if category.fiscal_method == 'degressive' else 0.0

    @api.depends('derogatory', 'company_id')
    def _compute_derogatory_accounts(self):
        for category in self:
            company = category.company_id
            if not category.derogatory or not company:
                continue
            for field_name, key in (('derogatory_account_id', 'derogatory'),
                                    ('derogatory_expense_account_id', 'expense'),
                                    ('derogatory_income_account_id', 'income')):
                if not category[field_name] or company not in category[field_name].company_ids:
                    category[field_name] = company._get_derogatory_account(key)

    @api.constrains('derogatory', 'type', 'method', 'fiscal_method', 'fiscal_duration', 'fiscal_coefficient',
                    'derogatory_account_id', 'derogatory_expense_account_id', 'derogatory_income_account_id')
    def _check_derogatory(self):
        for category in self.filtered('derogatory'):
            if category.method == 'none':
                raise ValidationError(self.env._(
                    'Non-depreciable asset models cannot have derogatory depreciation.'))
            if category.type != 'purchase':
                raise ValidationError(self.env._('Only fixed asset models can have derogatory depreciation.'))
            _check_fiscal_plan(category, category.name)
            accounts = (category.derogatory_account_id | category.derogatory_expense_account_id
                        | category.derogatory_income_account_id)
            if len(accounts) != 3:
                raise ValidationError(self.env._(
                    'Set three different derogatory depreciation accounts on "%s" (145, 6872 and 7872 in the '
                    'French chart of accounts).', category.name))

    @api.constrains('company_id', 'derogatory_account_id', 'derogatory_expense_account_id',
                    'derogatory_income_account_id')
    def _check_derogatory_accounts_company(self):
        for category in self:
            accounts = (category.derogatory_account_id | category.derogatory_expense_account_id
                        | category.derogatory_income_account_id)
            if accounts.filtered(lambda account: category.company_id not in account.company_ids):
                raise ValidationError(self.env._(
                    'The derogatory depreciation accounts of "%s" must belong to its company.', category.name))


def _check_fiscal_plan(record, name):
    """ The fiscal plan of a category or an asset is one the French tax rules allow. """
    if record.fiscal_duration < 1:
        raise ValidationError(record.env._('The fiscal duration of "%s" must be at least one year.', name))
    if record.fiscal_method == 'degressive':
        if record.fiscal_duration < 3:
            raise ValidationError(record.env._(
                'The degressive depreciation of "%s" needs a fiscal duration of at least three years.', name))
        if record.fiscal_coefficient <= 0:
            raise ValidationError(record.env._('Set the degressive coefficient of "%s".', name))

import calendar
import math
from collections import defaultdict
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
from markupsafe import Markup

DEPRECIATION_METHODS = [
    ('linear', 'Linear'),
    ('degressive', 'Degressive'),
    ('degressive_then_linear', 'Degressive then Linear'),
    ('none', 'No Depreciation'),
]
PRORATA_COMPUTATION_TYPES = [
    ('constant_periods', 'Constant Periods'),
    ('daily_computation', 'Based on Days per Period'),
]
PRORATA_COMPUTATION_HELP = (
    "How a period is weighted in the depreciation:\n"
    "  * Constant Periods: every month counts the same, the days of an incomplete month as a fraction of it.\n"
    "  * Based on Days per Period: every day counts the same, so a period of 31 days depreciates more than one "
    "of 28 days."
)
PRORATA_MODES = [
    ('no_prorata', 'No Prorata'),
    *PRORATA_COMPUTATION_TYPES,
]
PRORATA_MODE_HELP = (
    "Choose whether the first period is prorated and how the periods are weighted. "
    "Without prorata, depreciation starts at the beginning of the first period. "
    "With prorata, it starts on the depreciation start date. Constant periods weigh "
    "months equally; the daily computation weighs calendar days. Existing assets without prorata keep their weighting."
)
FIRST_DEPRECIATION_TIMING_HELP = (
    "Use the end of the month containing the depreciation start date (or the acquisition date without "
    "prorata), or the fiscal year end for annual depreciation. A custom date sets the first entry date "
    "and the calendar of subsequent entries."
)
DEGRESSIVE_METHODS = ('degressive', 'degressive_then_linear')
DEGRESSIVE_YEARS = [
    ('fiscal', 'Fiscal Year'),
    ('asset', '12 Months from the Asset Date'),
]
DEGRESSIVE_YEAR_HELP = (
    "When a year of the degressive method starts: the factor depreciates the value left on that day, spread over "
    "the periods of the year.\n"
    "  * Fiscal Year: on the first day of each fiscal year of the company. A first or last year shorter than twelve "
    "months depreciates for its months only.\n"
    "  * 12 Months from the Asset Date: every twelve months from the start of the depreciation."
)
TIME_METHODS = [
    ('number', 'Number of Entries'),
    ('end', 'Ending Date'),
    ('rate', 'Depreciation Rate'),
]
METHOD_HELP = (
    "Choose the method to use to compute the amount of depreciation entries.\n"
    "  * Linear: Calculated on basis of: Gross Value / Number of Depreciations\n"
    "  * Degressive: Calculated on basis of: Residual Value * Degressive Factor\n"
    "  * Degressive then Linear: Degressive, switching to linear as soon as spreading "
    "the residual value over the remaining life gives a higher amount\n"
    "  * No Depreciation: the asset keeps its value, e.g. land or an asset under construction, until its "
    "depreciation is activated"
)
TIME_METHOD_HELP = (
    "Choose the method to use to compute the dates and number of entries.\n"
    "  * Number of Entries: Fix the number of entries and the time between 2 depreciations.\n"
    "  * Ending Date: Choose the time between 2 depreciations and the date the depreciations won't go beyond.\n"
    "  * Depreciation Rate: Depreciate a fixed percentage of the depreciable value every year."
)
# fields changing the depreciation board of an asset
BOARD_FIELDS = {
    'value', 'salvage_value', 'opening_depreciation', 'date', 'method', 'method_number',
    'method_period', 'method_end', 'method_rate', 'method_progress_factor', 'method_time', 'prorata',
    'date_first_depreciation', 'first_depreciation_manual_date', 'category_id', 'currency_id',
    'prorata_computation_type', 'degressive_year', 'depreciation_start_date',
    'account_depreciation_id', 'account_depreciation_expense_id', 'journal_id',
    'depreciation_account_override_id', 'expense_account_override_id', 'journal_override_id',
}
# a partial disposal removes a share of the depreciation from the board
BOARD_ENTRY_TYPES = ('depreciation', 'revaluation', 'partial_disposal')


def _days_in_month(day):
    return calendar.monthrange(day.year, day.month)[1]


def _month_fraction(start, end):
    """ Months elapsed from the end of day `start` to the end of day `end`, the days of
    an incomplete month counting as a fraction of that month (e.g. Feb 28th to Mar 16th
    is 16/31). """
    return ((end.year - start.year) * 12 + end.month - start.month
            + end.day / _days_in_month(end) - start.day / _days_in_month(start))


def _degressive_weight(start, end, daily):
    """ Length of the time from the end of day `start` to the end of day `end`: in days when `daily`, in months
    otherwise. """
    if end <= start:
        return 0.0
    return float((end - start).days) if daily else _month_fraction(start, end)


def _add_month_fraction(start, months):
    """ Inverse of `_month_fraction`: the day ending `months` months after the end of `start`. """
    whole = math.floor(months + 1e-9)
    base = start + relativedelta(months=whole)
    position = start.day / _days_in_month(start) + months - whole
    if position > 1 + 1e-9:
        base = (base + relativedelta(months=1)).replace(day=1)
        position -= 1
    day = round(position * _days_in_month(base))
    if day < 1:
        return base.replace(day=1) - timedelta(days=1)
    return base.replace(day=min(day, _days_in_month(base)))


class AccountAssetCategory(models.Model):
    _name = 'account.asset.category'
    _description = 'Asset Category'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'analytic.mixin']

    exclude_types = ['asset_receivable', 'asset_cash', 'liability_payable',
                     'liability_credit_card', 'equity', 'equity_unaffected', 'equity_retained']

    active = fields.Boolean(default=True, tracking=True)
    name = fields.Char(required=True, index=True, string="Name", tracking=True)
    account_analytic_id = fields.Many2one('account.analytic.account', string='Analytic Account', tracking=True)
    account_asset_id = fields.Many2one(
        'account.account', string='Asset Account',
        required=True,
        domain=[('account_type', 'not in', exclude_types)],
        help="Account used to record the purchase of the asset at its original price.",
        tracking=True
    )
    account_depreciation_id = fields.Many2one(
        'account.account', string='Depreciation Entries: Asset Account',
        domain=[('account_type', 'not in', exclude_types)],
        help="Account used in the depreciation entries, to decrease the asset value.",
        tracking=True
    )
    account_depreciation_expense_id = fields.Many2one(
        'account.account', string='Depreciation Entries: Expense Account',
        domain=[('account_type', 'not in', exclude_types)],
        help="Account used in the periodical entries "
             "to record a part of the asset as expense.",
        tracking=True
    )
    journal_id = fields.Many2one(
        'account.journal', string='Journal', required=True,
        tracking=True
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        required=True, default=lambda self: self.env.company
    )
    method = fields.Selection(
        DEPRECIATION_METHODS, string='Computation Method', required=True, default='linear',
        help=METHOD_HELP,
        tracking=True,
    )
    method_number = fields.Integer(
        string='Number of Depreciations', default=5,
        help="The number of depreciations needed to depreciate your asset",
        tracking=True
    )
    method_period = fields.Integer(
        string='Period Length', default=1,
        help="State here the time between 2 depreciations, in months", required=True,
        tracking=True
    )
    method_progress_factor = fields.Float(
        'Degressive Factor', default=0.3,
        tracking=True,
        help='Yearly rate of the degressive method: 0.3 depreciates 30% of the value left at the start of each year, '
             'spread over the periods of the year.'
    )
    degressive_year = fields.Selection(
        DEGRESSIVE_YEARS, string='Degressive Year', required=True, default='fiscal', tracking=True,
        help=DEGRESSIVE_YEAR_HELP)
    method_time = fields.Selection(
        TIME_METHODS, string='Time Method', required=True, default='number',
        help=TIME_METHOD_HELP,
        tracking=True,
    )
    method_end = fields.Date('Ending date', tracking=True)
    method_rate = fields.Float(
        string='Depreciation Rate (%)',
        help="Percentage of the depreciable value depreciated every year.",
        tracking=True
    )
    prorata = fields.Boolean(
        string='Prorata Temporis',
        help='Indicates that the first depreciation entry for this asset have to be done from the '
             'purchase date instead of the first of January',
        tracking=True
    )
    open_asset = fields.Boolean(
        string='Auto-Confirm Assets',
        help="Check this if you want to automatically confirm the assets "
             "of this category when created by invoices.",
        tracking=True
    )
    create_from_bill = fields.Boolean(
        string='Assets from Bills on the Asset Account',
        help="Vendor bill lines booked on the asset account of this category get this category, "
             "so that their assets are created when the bill is posted.",
        tracking=True
    )
    asset_per_unit = fields.Boolean(
        string='One Asset per Unit',
        help="A bill line of several units creates one asset for each unit instead of one for the line.",
        tracking=True
    )
    type = fields.Selection(
        [('sale', 'Sale: Revenue Recognition'), ('purchase', 'Purchase: Asset')],
        required=True, index=True, default='purchase'
    )
    date_first_depreciation = fields.Selection([
        ('last_day_period', 'End of Period'),
        ('manual', 'Custom Date (Defaults to Start Date)')],
        string='First Depreciation Timing', default='last_day_period', required=True,
        help=FIRST_DEPRECIATION_TIMING_HELP, tracking=True)

    prorata_computation_type = fields.Selection(
        PRORATA_COMPUTATION_TYPES, string='Computation', required=True, default='constant_periods',
        help=PRORATA_COMPUTATION_HELP, tracking=True)
    prorata_mode = fields.Selection(
        PRORATA_MODES, string='Prorata Calculation',
        compute='_compute_prorata_mode', inverse='_inverse_prorata_mode',
        help=PRORATA_MODE_HELP)
    asset_properties_definition = fields.PropertiesDefinition(string='Asset Properties')
    salvage_value_pct = fields.Float(
        string='Salvage Value (%)', tracking=True,
        help='Share of the gross value of a new asset of this category that is not depreciated.')

    asset_count = fields.Integer(compute='_compute_asset_count', string='# Assets')

    @api.depends('prorata', 'prorata_computation_type')
    def _compute_prorata_mode(self):
        for record in self:
            record.prorata_mode = record.prorata_computation_type if record.prorata else 'no_prorata'

    def _inverse_prorata_mode(self):
        for record in self:
            mode = record.prorata_mode
            # A legacy asset without prorata can still use daily weighting.
            if not mode or (mode == 'no_prorata' and not record.prorata):
                continue
            record.write({
                'prorata': mode != 'no_prorata',
                'prorata_computation_type': mode if mode != 'no_prorata' else 'constant_periods',
            })

    @api.constrains('salvage_value_pct')
    def _check_salvage_value_pct(self):
        for category in self:
            if not 0.0 <= category.salvage_value_pct < 100.0:
                raise ValidationError(_('The salvage value of "%s" must be between 0 and 100%%.', category.name))

    def _get_salvage_value(self, value):
        """ The salvage value of a new asset of this category worth `value`. """
        self.ensure_one()
        return self.company_id.currency_id.round(value * self.salvage_value_pct / 100.0)

    def _compute_asset_count(self):
        counts = dict(self.env['account.asset.asset']._read_group(
            [('category_id', 'in', self.ids)], ['category_id'], ['__count']))
        for category in self:
            category.asset_count = counts.get(category, 0)

    def action_view_assets(self):
        self.ensure_one()
        assets = self.env['account.asset.asset'].search([('category_id', '=', self.id)])
        action = assets._get_assets_action(
            _('Assets of %s', self.name) if self.type == 'purchase' else _('Deferred Revenues of %s', self.name))
        action['context'] = {'default_category_id': self.id}
        return action

    @api.constrains('method', 'account_depreciation_id', 'account_depreciation_expense_id')
    def _check_required_depreciation_accounts(self):
        for category in self:
            if category.account_depreciation_id and category.account_depreciation_expense_id:
                continue
            if category.method != 'none':
                raise ValidationError(self.env._(
                    'Depreciation accounts are required for depreciable asset categories.'))
            if self.env['account.asset.asset'].with_context(active_test=False).search_count([
                ('category_id', '=', category.id),
                ('method', '!=', 'none'),
            ], limit=1):
                raise ValidationError(self.env._(
                    'Depreciation accounts cannot be removed from a category used by depreciable assets.'))
            if not category.account_depreciation_id and self.env['account.asset.asset'].with_context(
                    active_test=False).search_count([
                        ('category_id', '=', category.id),
                        '|', ('opening_depreciation', '!=', 0), ('depreciation_move_ids', '!=', False),
                    ], limit=1):
                raise ValidationError(self.env._(
                    'The accumulated depreciation account cannot be removed from a category used by assets '
                    'already depreciated or written down.'))

    @api.constrains('method', 'method_period')
    def _check_method_period(self):
        for category in self:
            if category.method != 'none' and category.method_period <= 0:
                raise ValidationError(self.env._(
                    'The period length of "%s" must be at least one month.', category.name))

    @api.constrains('method', 'method_time', 'method_rate')
    def _check_method_rate(self):
        for category in self.filtered(lambda c: c.method != 'none'):
            if category.method_time == 'rate' and float_compare(category.method_rate, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('The depreciation rate of "%s" must be greater than 0.', category.name))

    @api.constrains('type', 'account_asset_id', 'account_depreciation_id', 'account_depreciation_expense_id')
    def _check_depreciation_expense_account(self):
        for category in self.filtered(lambda c: c.type == 'purchase'):
            if category.account_depreciation_expense_id in (
                    category.account_asset_id | category.account_depreciation_id):
                raise ValidationError(_(
                    'The depreciation expense account of the asset category "%(category)s" must differ from its '
                    'asset account and its accumulated depreciation account: booked on the same account, the '
                    'depreciation would cancel itself and never reach the profit and loss.',
                    category=category.name))

    @api.constrains('create_from_bill', 'account_asset_id', 'company_id', 'type', 'active')
    def _check_create_from_bill(self):
        for category in self.filtered(lambda c: c.create_from_bill and c.active):
            if category.type != 'purchase':
                raise ValidationError(
                    _('Only asset categories can create their assets from the bills on their account.'))
            if category._get_bill_categories(category.account_asset_id, category.company_id) != category:
                raise ValidationError(_(
                    'Another category already creates its assets from the bills on the account %s.',
                    category.account_asset_id.display_name))

    @api.model
    def _get_bill_categories(self, account, company):
        """ Categories giving their assets to the vendor bill lines booked on `account`. """
        return self.search([
            ('create_from_bill', '=', True),
            ('type', '=', 'purchase'),
            ('account_asset_id', '=', account.id),
            ('company_id', '=', company.id),
        ])

    @api.onchange('account_asset_id')
    def onchange_account_asset(self):
        if self.method == 'none':
            return
        if self.type == "purchase":
            self.account_depreciation_id = self.account_asset_id
        elif self.type == "sale":
            self.account_depreciation_expense_id = self.account_asset_id

    @api.onchange('type')
    def onchange_type(self):
        if self.type == 'sale':
            self.prorata = True
            self.method_period = 1
        else:
            self.method_period = 12


class AccountAssetAsset(models.Model):
    _name = 'account.asset.asset'
    _description = 'Asset/Revenue Recognition'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'analytic.mixin']

    @api.constrains('method', 'category_id', 'opening_depreciation',
                    'account_asset_id', 'account_depreciation_id', 'account_depreciation_expense_id',
                    'asset_account_override_id', 'depreciation_account_override_id', 'expense_account_override_id')
    def _check_asset_depreciation_accounts(self):
        for asset in self:
            if asset.method != 'none' and (
                    not asset.account_depreciation_id or not asset.account_depreciation_expense_id):
                raise ValidationError(self.env._(
                    'Depreciation accounts are required for depreciable assets.'))
            if asset.opening_depreciation and not asset.account_depreciation_id:
                raise ValidationError(self.env._(
                    'An accumulated depreciation account is required for assets with depreciation before import.'))
            if (asset.type == 'purchase' and asset.method != 'none'
                    and asset.account_depreciation_expense_id in (
                        asset.account_asset_id | asset.account_depreciation_id)):
                raise ValidationError(self.env._(
                    'The depreciation expense account must differ from the asset '
                    'and accumulated depreciation accounts.'))

    @api.constrains('company_id', 'asset_account_override_id', 'depreciation_account_override_id',
                    'expense_account_override_id', 'journal_override_id')
    def _check_asset_account_override_company(self):
        self._check_company([
            'asset_account_override_id', 'depreciation_account_override_id',
            'expense_account_override_id', 'journal_override_id'])


    entry_count = fields.Integer(compute='_entry_count', string='# Asset Entries')
    name = fields.Char(string='Asset Name', required=True, tracking=True)
    code = fields.Char(string='Reference', tracking=True)
    value = fields.Monetary(string='Gross Value', required=True, tracking=True)
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.user.company_id.currency_id.id
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    note = fields.Text()
    category_id = fields.Many2one(
        'account.asset.category', string='Asset Category',
        required=True, change_default=True,
        tracking=True
    )
    date = fields.Date(string='Acquisition Date', required=True, default=fields.Date.context_today, tracking=True)
    depreciation_start_date = fields.Date(
        tracking=True,
        help="Start of depreciation when prorata is enabled. Leave empty to use the acquisition date. "
             "The first entry is scheduled automatically unless a custom date is selected in Additional Options.")
    state = fields.Selection([
        ('draft', 'Draft'),
        ('open', 'Running'),
        ('paused', 'Paused'),
        ('close', 'Close'),
        ('cancelled', 'Cancelled')],
        'Status', required=True, copy=False, default='draft',
        help="When an asset is created, the status is 'Draft'.\n"
             "If the asset is confirmed, the status goes in 'Running': its depreciation entries "
             "are created and each one is posted on its date.\n"
             "A running asset can be put 'Paused': no depreciation is computed until it is resumed.\n"
             "The asset is closed once its last depreciation is posted, or when it is sold or disposed.\n"
             "A cancelled asset had its journal entries removed or reversed.", tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    partner_id = fields.Many2one('res.partner', string='Partner', tracking=True)
    method = fields.Selection(
        DEPRECIATION_METHODS, string='Computation Method', required=True, default='linear',
        help=METHOD_HELP,
        tracking=True,
    )
    method_number = fields.Integer(string='Number of Depreciations', default=5,
                                   help="The number of depreciations needed to depreciate your asset", tracking=True)
    method_period = fields.Integer(
        string='Number of Months in a Period', required=True, default=12,
        help="The amount of time between two depreciations, in months",
        tracking=True
    )
    method_end = fields.Date(string='Ending Date', tracking=True)
    method_rate = fields.Float(
        string='Depreciation Rate (%)',
        help="Percentage of the depreciable value depreciated every year.",
        tracking=True
    )
    method_progress_factor = fields.Float(
        string='Degressive Factor', default=0.3,
        tracking=True,
        help='Yearly rate of the degressive method: 0.3 depreciates 30% of the value left at the start of each year, '
             'spread over the periods of the year.'
    )
    degressive_year = fields.Selection(
        DEGRESSIVE_YEARS, string='Degressive Year', required=True, default='fiscal', tracking=True,
        help=DEGRESSIVE_YEAR_HELP)
    value_residual = fields.Monetary(
        compute='_amount_residual', string='Residual Value',
        help="Depreciable value left once the posted depreciation entries are deducted."
    )
    book_value = fields.Monetary(
        compute='_amount_residual', string='Book Value',
        help="Residual value plus salvage value: what the asset is still worth in the books."
    )
    method_time = fields.Selection(
        TIME_METHODS, string='Time Method', required=True, default='number',
        help=TIME_METHOD_HELP,
        tracking=True,
    )
    prorata = fields.Boolean(
        string='Prorata Temporis',
        help='Indicates that the first depreciation entry for this asset'
             ' have to be done from the asset date (purchase date) '
             'instead of the first January / Start date of fiscal year',
        tracking=True
    )
    depreciation_move_ids = fields.One2many(
        'account.move', 'depreciation_asset_id', string='Depreciation Board',
        domain=[('asset_entry_type', 'in', BOARD_ENTRY_TYPES)],
    )
    salvage_value = fields.Monetary(
        string='Salvage Value',
        help="It is the amount you plan to have that you cannot depreciate.",
        tracking=True
    )
    opening_depreciation = fields.Monetary(
        string='Opening Depreciation',
        help="Depreciation already booked before the asset was recorded in Odoo, e.g. in a previous "
             "software. The board is computed from the asset date and this amount is deducted from "
             "the first depreciations, so no journal entry is created for it."
    )
    invoice_id = fields.Many2one('account.move', string='Invoice', copy=False)
    original_move_line_ids = fields.Many2many(
        'account.move.line', 'om_asset_move_line_rel', 'asset_id', 'line_id', string='Journal Items', copy=False,
        readonly=True, help='The journal items the asset was created from.')
    refunded_asset_id = fields.Many2one(
        'account.asset.asset', string='Refund Of', copy=False, readonly=True, index='btree_not_null',
        help='Set on the negative asset of a vendor refund: the asset of the bill that was refunded.')
    refund_ids = fields.One2many('account.asset.asset', 'refunded_asset_id', string='Refunds')
    group_id = fields.Many2one('account.asset.group', string='Asset Group', tracking=True, index='btree_not_null',
                               check_company=True)
    asset_properties = fields.Properties(string='Properties', definition='category_id.asset_properties_definition',
                                         copy=True)
    prorata_computation_type = fields.Selection(
        PRORATA_COMPUTATION_TYPES, string='Computation', required=True, default='constant_periods',
        help=PRORATA_COMPUTATION_HELP, tracking=True)
    prorata_mode = fields.Selection(
        PRORATA_MODES, string='Prorata Calculation',
        compute='_compute_prorata_mode', inverse='_inverse_prorata_mode',
        help=PRORATA_MODE_HELP)
    type = fields.Selection(related="category_id.type", string='Type', required=True)
    account_analytic_id = fields.Many2one('account.analytic.account', string='Analytic Account', tracking=True)
    date_first_depreciation = fields.Selection([
        ('last_day_period', 'End of Period'),
        ('manual', 'Custom Date')],
        string='First Depreciation Timing', default='last_day_period', required=True,
        help=FIRST_DEPRECIATION_TIMING_HELP, tracking=True)
    first_depreciation_manual_date = fields.Date(
        string='First Depreciation Date',
        help="Date of the first depreciation entry, which also anchors subsequent periods. Leave empty to use "
             "the depreciation start date when prorata is enabled, otherwise the acquisition date.",
        tracking=True
    )
    pause_date = fields.Date(string='Paused Since', copy=False, readonly=True)
    paused_months = fields.Float(
        copy=False, readonly=True, digits=(16, 6),
        help="Technical field: months the asset was on hold, added to its life.")
    depreciation_restart_date = fields.Date(
        copy=False, readonly=True,
        help="Technical field: date the depreciation restarted after the last pause.")
    disposal_date = fields.Date(string='Disposal Date', copy=False, readonly=True)
    disposal_move_id = fields.Many2one('account.move', string='Disposal Entry', copy=False, readonly=True)
    disposal_result = fields.Monetary(
        string='Disposal Gain/Loss', copy=False, readonly=True,
        help="Selling price minus book value at the disposal date, in company currency."
    )
    parent_id = fields.Many2one(
        'account.asset.asset', string='Parent Asset', index='btree_not_null', copy=False, readonly=True,
        help="Set on value increases: the asset whose value was increased by a re-evaluation."
    )
    children_ids = fields.One2many('account.asset.asset', 'parent_id', string='Value Increases')
    increase_count = fields.Integer(compute='_compute_gross_increase_count')
    increase_value = fields.Monetary(
        compute='_compute_gross_increase_count', string='Value Increase',
        help="Value added to the asset by its value increases.")
    asset_account_override_id = fields.Many2one(
        'account.account', check_company=True, tracking=True)
    account_asset_id = fields.Many2one(
        'account.account', string='Fixed Asset Account', compute='_compute_account_asset_id',
        inverse='_inverse_account_asset_id', store=True, precompute=True, check_company=True)
    depreciation_account_override_id = fields.Many2one(
        'account.account', string='Accumulated Depreciation Account Override', check_company=True, tracking=True)
    account_depreciation_id = fields.Many2one(
        'account.account', string='Accumulated Depreciation Account', compute='_compute_account_depreciation_id',
        inverse='_inverse_account_depreciation_id', store=True, precompute=True, check_company=True)
    expense_account_override_id = fields.Many2one(
        'account.account', string='Depreciation Expense Account Override', check_company=True, tracking=True)
    account_depreciation_expense_id = fields.Many2one(
        'account.account', string='Depreciation Expense Account', compute='_compute_account_depreciation_expense_id',
        inverse='_inverse_account_depreciation_expense_id', store=True, precompute=True, check_company=True)
    journal_override_id = fields.Many2one(
        'account.journal', check_company=True, tracking=True)
    journal_id = fields.Many2one(
        'account.journal', compute='_compute_journal_id',
        inverse='_inverse_journal_id', store=True, precompute=True, check_company=True)
    increase_move_id = fields.Many2one(
        'account.move', string='Value Increase Entry', copy=False, readonly=True,
    )
    value_increase_move_ids = fields.One2many(
        'account.move', 'depreciation_asset_id', string='Value Increase Entries',
        domain=[('asset_entry_type', '=', 'value_increase')],
    )
    acquisition_move_id = fields.Many2one(
        'account.move', string='Acquisition Entry', copy=False, readonly=True,
        help="The entry bringing an asset entered by hand into the books, created on request.",
    )
    can_create_acquisition = fields.Boolean(compute='_compute_can_create_acquisition')

    @api.depends('category_id.account_asset_id', 'asset_account_override_id')
    def _compute_account_asset_id(self):
        for asset in self:
            asset.account_asset_id = asset.asset_account_override_id or asset.category_id.account_asset_id

    def _inverse_account_asset_id(self):
        for asset in self:
            asset.asset_account_override_id = (
                asset.account_asset_id if asset.account_asset_id != asset.category_id.account_asset_id else False)

    @api.depends('category_id.account_depreciation_id', 'depreciation_account_override_id')
    def _compute_account_depreciation_id(self):
        for asset in self:
            asset.account_depreciation_id = (
                asset.depreciation_account_override_id or asset.category_id.account_depreciation_id)

    def _inverse_account_depreciation_id(self):
        for asset in self:
            asset.depreciation_account_override_id = (
                asset.account_depreciation_id
                if asset.account_depreciation_id != asset.category_id.account_depreciation_id else False)

    @api.depends('category_id.account_depreciation_expense_id', 'expense_account_override_id')
    def _compute_account_depreciation_expense_id(self):
        for asset in self:
            asset.account_depreciation_expense_id = (
                asset.expense_account_override_id or asset.category_id.account_depreciation_expense_id)

    def _inverse_account_depreciation_expense_id(self):
        for asset in self:
            asset.expense_account_override_id = (
                asset.account_depreciation_expense_id
                if asset.account_depreciation_expense_id != asset.category_id.account_depreciation_expense_id
                else False)

    @api.depends('category_id.journal_id', 'journal_override_id')
    def _compute_journal_id(self):
        for asset in self:
            asset.journal_id = asset.journal_override_id or asset.category_id.journal_id

    def _inverse_journal_id(self):
        for asset in self:
            asset.journal_override_id = (
                asset.journal_id if asset.journal_id != asset.category_id.journal_id else False)

    def unlink(self):
        for asset in self:
            if asset.state in ['open', 'paused', 'close']:
                raise UserError(_('You cannot delete a document that is in %s state.') % (asset.state,))
            if asset._get_board_moves().filtered(lambda m: m.state == 'posted'):
                raise UserError(_('You cannot delete a document that contains posted entries.'))
        self.depreciation_move_ids.with_context(om_asset_board_update=True).unlink()
        return super().unlink()

    @api.depends('prorata', 'prorata_computation_type')
    def _compute_prorata_mode(self):
        for record in self:
            record.prorata_mode = record.prorata_computation_type if record.prorata else 'no_prorata'

    def _inverse_prorata_mode(self):
        for record in self:
            mode = record.prorata_mode
            # A legacy asset without prorata can still use daily weighting.
            if not mode or (mode == 'no_prorata' and not record.prorata):
                continue
            record.write({
                'prorata': mode != 'no_prorata',
                'prorata_computation_type': mode if mode != 'no_prorata' else 'constant_periods',
            })

    # -------------------------------------------------------------------------
    # BOARD COMPUTATION
    # -------------------------------------------------------------------------

    def _get_first_period_end(self):
        """ Date of the first depreciation of the asset. """
        self.ensure_one()
        reference_date = (self.depreciation_start_date or self.date) if self.prorata else self.date
        first_date = reference_date
        if self.date_first_depreciation == 'last_day_period':
            first_date = first_date + relativedelta(day=31)
            if self.method_period == 12:
                first_date = first_date + relativedelta(month=int(self.company_id.fiscalyear_last_month),
                                                        day=int(self.company_id.fiscalyear_last_day))
                if first_date < reference_date:
                    first_date = first_date + relativedelta(years=1)
        elif self.first_depreciation_manual_date:
            first_date = self.first_depreciation_manual_date
        return first_date

    def _get_period_end(self, first_end, periods):
        """ Date of the depreciation `periods` periods after `first_end`. """
        period_end = first_end + relativedelta(months=periods * self.method_period)
        if first_end.day == _days_in_month(first_end):
            period_end = period_end + relativedelta(day=31)
        return period_end

    def _get_period_end_after(self, cursor):
        """ First depreciation date of the calendar of the asset strictly after `cursor`. """
        first_end = self._get_first_period_end()
        if cursor < first_end:
            return first_end
        periods = max(int(_month_fraction(first_end, cursor) // self.method_period) - 1, 0)
        period_end = self._get_period_end(first_end, periods)
        while period_end <= cursor:
            periods += 1
            period_end = self._get_period_end(first_end, periods)
        return period_end

    def _is_period_end(self, day):
        """ Whether `day` is a depreciation date of the calendar of the asset, or the day before its first period. """
        first_end = self._get_first_period_end()
        periods = round(_month_fraction(first_end, day) / self.method_period)
        return self._get_period_end(first_end, periods) == day

    def _get_board_months(self, start, end):
        """ Months from the end of day `start` to the end of day `end` on the depreciation board. With constant
        periods, a whole period of the calendar of the asset counts its length exactly, whatever the length of its
        months; a part of a period (e.g. the first one of a prorata temporis asset) counts its fraction of months. """
        if self.prorata_computation_type != 'constant_periods' or end <= start:
            return _month_fraction(start, end)
        months = 0.0
        cursor = start
        on_calendar = self._is_period_end(cursor)
        while cursor < end:
            period_end = self._get_period_end_after(cursor)
            if on_calendar and period_end <= end:
                months += self.method_period
            else:
                months += _month_fraction(cursor, min(period_end, end))
            cursor = min(period_end, end)
            on_calendar = cursor == period_end
        return months

    def _get_lifetime_start(self):
        """ Day before the depreciation starts: the depreciation start date with prorata temporis,
        the start of the first period otherwise. """
        self.ensure_one()
        if self.prorata:
            return (self.depreciation_start_date or self.date) - timedelta(days=1)
        first_end = self._get_first_period_end()
        return self._get_period_end(first_end, -1)

    def _get_lifetime_months(self):
        """ Length of the depreciation in months, time on hold included. """
        self.ensure_one()
        if self.method_period <= 0:
            raise UserError(_('The period length of "%s" must be greater than 0.', self.name))
        start = self._get_lifetime_start()
        if self.method_time == 'rate':
            if float_compare(self.method_rate, 0.0, precision_digits=2) <= 0:
                raise UserError(_('Set a depreciation rate on "%s".', self.name))
            months = 1200.0 / self.method_rate
        elif self.method_time == 'end':
            if not self.method_end:
                raise UserError(_('Set an ending date on "%s" to compute its depreciation board.', self.name))
            if self.prorata:
                months = _month_fraction(start, self.method_end)
            else:
                first_end = self._get_first_period_end()
                periods = 0
                while self._get_period_end(first_end, periods + 1) <= self.method_end:
                    periods += 1
                months = (periods + 1) * self.method_period
        else:
            months = self.method_number * self.method_period
        return max(months, 0.0) + self.paused_months

    def _get_lifetime_end(self):
        return _add_month_fraction(self._get_lifetime_start(), self._get_lifetime_months())

    def _get_board_moves(self):
        """ Entries of the depreciation board, i.e. changing the value left to depreciate. """
        return self.depreciation_move_ids.filtered(lambda m: m.asset_entry_type in BOARD_ENTRY_TYPES)

    def _get_own_increase_moves(self):
        """ The value increases booked on the asset itself, its value including them (e.g. made in an older
        version): not the entry of a value increase carried by an asset of its own (`increase_move_id`). """
        self.ensure_one()
        return self.value_increase_move_ids - self.increase_move_id

    def _get_increase_amount(self, move):
        """ Value added to the asset by its value increase entry `move`, in the currency of the asset. """
        self.ensure_one()
        company = self.company_id
        lines = move.line_ids.filtered(lambda line: line.account_id == self.account_asset_id) \
            or move.line_ids.filtered(lambda line: line.balance > 0)
        return sum(
            line.amount_currency if line.currency_id == self.currency_id
            else company.currency_id._convert(line.balance, self.currency_id, company, move.date)
            for line in lines)

    def _get_board_cursor(self, moves):
        """ Last day covered by the depreciation of `moves`. """
        cursor = self._get_lifetime_start()
        dated_moves = moves.filtered(lambda m: m.state != 'cancel' and not m.reversed_entry_id)
        if dated_moves:
            cursor = max(cursor, max(dated_moves.mapped('date')))
        if self.depreciation_restart_date:
            cursor = max(cursor, self.depreciation_restart_date - timedelta(days=1))
        return cursor

    def _compute_board_values(self, residual_amount, cursor, imported_amount):
        """ Depreciations of `residual_amount` from the day after `cursor` to the end of the life.

        :param imported_amount: depreciation booked before the import, deducted from the first depreciations
        :return: list of ``(period_start, period_end, amount)``
        """
        self.ensure_one()
        if self.method == 'none':
            return []
        currency = self.currency_id
        # a negative asset (a vendor refund) is depreciated the other way round: computed as a positive one
        sign = -1 if float_compare(self.value - self.salvage_value, 0.0, precision_rounding=currency.rounding) < 0 else 1
        residual_amount, imported_amount = sign * residual_amount, sign * imported_amount
        start = self._get_lifetime_start()
        elapsed_months = self._get_board_months(start, cursor)
        remaining_months = self._get_lifetime_months() - elapsed_months
        daily = self.prorata_computation_type == 'daily_computation'
        lifetime_end = self._get_lifetime_end() if daily else False
        depreciable_value = sign * (self.value - self.salvage_value)
        # the degressive factor is a yearly rate: the depreciation of a year of the life of the asset is its value at
        # the start of the year times the factor, spread over the periods of the year
        year_months, year_residual, year_booked = self._get_degressive_year_start(
            start, cursor, elapsed_months, sign * residual_amount)
        year_residual, year_booked = sign * year_residual, sign * year_booked
        # what the year may still depreciate: nothing more once its share is reached, e.g. an asset depreciated too
        # much before, which then follows the method from the next year
        year_left = year_residual * self.method_progress_factor - year_booked
        # a year of the degressive method that is a fiscal year: (last day, depreciation it has left, weight left)
        fiscal_year = self._uses_fiscal_degressive_year()
        if fiscal_year:
            year_end, year_left, year_weight = self._get_degressive_fiscal_year(cursor, sign * residual_amount, daily)
            year_left = sign * year_left
        values = []
        fiscal_taken = 0.0
        for _dummy in range(5000):
            if currency.is_zero(residual_amount):
                break
            period_end = self._get_period_end_after(cursor)
            months = self._get_board_months(cursor, period_end)
            if daily:
                # every day weighs the same: the share of the period in the life left, a year counting 365 days
                days = (period_end - cursor).days
                remaining_days = (lifetime_end - cursor).days
                life_share = days / remaining_days if remaining_days > 0 else 1.0
                year_share = days / 365.0
            else:
                life_share = months / remaining_months if remaining_months > 1e-6 else 1.0
                year_share = months / 12.0
            if self.method_period >= 12:
                # a period of a year or more is a year of its own, whatever its length (e.g. a prorata first year)
                year_months, year_residual, year_left = 0.0, residual_amount, None
            elif fiscal_year:
                pass
            elif year_months >= 12 - 1e-6:
                year_months -= 12
                year_residual = residual_amount
                year_left = year_residual * self.method_progress_factor
            is_last = remaining_months <= months + 1e-6
            if self.method_time == 'rate':
                amount = depreciable_value * self.method_rate / 100.0 * year_share
            elif is_last:
                amount = residual_amount
            elif self.method == 'linear':
                amount = residual_amount * life_share
            else:
                if fiscal_year:
                    degressive = 0.0
                    segment_start = cursor
                    # a period running over the end of a fiscal year takes its share of each year
                    while segment_start < period_end:
                        if segment_start >= year_end:
                            year_end, year_left, year_weight = self._get_degressive_fiscal_year(
                                segment_start, sign * (residual_amount - degressive), daily)
                            year_left = sign * year_left
                        segment_end = min(period_end, year_end)
                        weight = self._get_degressive_weight(cursor, period_end, segment_start, segment_end, daily)
                        # what is left of the year, spread evenly over what is left of it
                        part = year_left * weight / year_weight if year_weight > 1e-6 else year_left
                        part = max(part, 0.0)
                        degressive += part
                        year_left -= part
                        year_weight -= weight
                        segment_start = segment_end
                    fiscal_taken = degressive
                else:
                    degressive = year_residual * self.method_progress_factor * year_share
                    if year_left is not None:
                        degressive = max(min(degressive, year_left), 0.0)
                amount = degressive if self.method == 'degressive' \
                    else max(degressive, residual_amount * life_share)
            if is_last or abs(amount) > abs(residual_amount):
                amount = residual_amount
            amount = currency.round(amount)
            residual_amount -= amount
            if fiscal_year:
                # the part of the year already taken out above, the rest of the amount comes from the year too
                year_left -= amount - fiscal_taken
                fiscal_taken = 0.0
            elif year_left is not None:
                year_left -= amount

            entry_amount = amount
            if imported_amount:
                if abs(imported_amount) >= abs(entry_amount):
                    imported_amount -= entry_amount
                    entry_amount = 0.0
                else:
                    entry_amount = currency.round(entry_amount - imported_amount)
                    imported_amount = 0.0
            if not currency.is_zero(entry_amount):
                values.append((cursor, period_end, sign * entry_amount))
            remaining_months -= months
            year_months += months
            cursor = period_end
        return values

    def _uses_fiscal_degressive_year(self):
        """ Whether the years of the degressive method are the fiscal years of the company. A period of a year or
        more stays a year of its own, a depreciation rate does not use the factor. """
        self.ensure_one()
        return (self.degressive_year == 'fiscal' and self.method in DEGRESSIVE_METHODS
                and self.method_period < 12 and self.method_time != 'rate')

    def _get_degressive_fiscal_year(self, cursor, residual_amount, daily):
        """ The fiscal year running on the day after `cursor`, for the degressive method. The factor applies to
        the value left at the start of the year, for the part of the year the asset depreciates in; what the
        entries posted in the year have not taken yet is spread evenly over the rest of the year.

        :param residual_amount: value left to depreciate after `cursor`
        :param daily: weigh the periods in days instead of months
        :return: (last day of the year, depreciation it has left, its weight left after `cursor`)
        """
        self.ensure_one()
        dates = self.company_id.compute_fiscalyear_dates(cursor + timedelta(days=1))
        year_start, year_end = dates['date_from'] - timedelta(days=1), dates['date_to']
        life_start, life_end = self._get_lifetime_start(), self._get_lifetime_end()
        moves = self._get_board_moves().filtered(
            lambda move: move.state != 'cancel' and year_start < move.date <= cursor)
        booked = sum(moves.mapped('asset_depreciation_amount'))
        # the part of the year the depreciation entries of the year cover, a pause left out
        covered = 0.0
        for move in moves:
            if move.asset_entry_type == 'depreciation' and not move.reversed_entry_id and not move.reversal_move_ids:
                start = max(move.asset_period_start or life_start, life_start)
                covered += self._get_degressive_weight(start, move.date, max(start, year_start), move.date, daily)
        # the periods still to come in the year
        left = 0.0
        period_start = cursor
        while period_start < min(year_end, life_end):
            period_end = min(self._get_period_end_after(period_start), life_end)
            left += self._get_degressive_weight(period_start, period_end, period_start, min(period_end, year_end), daily)
            period_start = period_end
        year_value = residual_amount + booked
        allowance = year_value * self.method_progress_factor * (covered + left) / (365.0 if daily else 12.0)
        return year_end, allowance - booked, left

    def _get_degressive_weight(self, start, end, part_start, part_end, daily):
        """ Weight of the part from `part_start` to `part_end` of the period from `start` to `end`, for the
        degressive method by fiscal year: a period of the calendar of the asset weighs its number of months, every
        one counting the same; a shorter one (e.g. the first one of a prorata temporis asset) the months it covers;
        with the computation based on days, a period weighs its days. A period running over the end of a fiscal year
        weighs in each year in proportion to its time in it. """
        total = _degressive_weight(start, end, daily)
        if total <= 1e-9:
            return 0.0
        weight = total
        if not daily:
            first = start == self._get_lifetime_start() and not self.prorata
            regular = first or self._get_period_end_after(start - timedelta(days=1)) == start
            if regular and self._get_period_end_after(start) == end:
                weight = float(self.method_period)
        return weight * _degressive_weight(part_start, part_end, daily) / total

    def _get_degressive_year_start(self, start, cursor, elapsed_months, residual_amount):
        """ The months already gone in the current year of the life of the asset, and the residual value at its start:
        the residual now plus the depreciation booked since the start of the year.

        :return: (months, residual value, depreciation booked in the year so far)
        """
        self.ensure_one()
        year_months = elapsed_months % 12 if elapsed_months > 1e-6 else 0.0
        if self.method_period >= 12 or year_months < 1e-6:
            return 0.0, residual_amount, 0.0
        year_start = start + relativedelta(months=int(elapsed_months - year_months + 1e-6))
        booked = sum(self._get_board_moves().filtered(
            lambda move: move.state != 'cancel' and year_start < move.date <= cursor).mapped('asset_depreciation_amount'))
        return year_months, residual_amount + booked, booked

    def _recompute_board(self, keep_until=None):
        """ Replace the draft depreciation entries by a new board.

        :param keep_until: keep the draft entries dated on or before this date
        """
        self.ensure_one()
        drafts = self._get_board_moves().filtered(lambda m: m.state == 'draft')
        if keep_until:
            drafts = drafts.filtered(lambda m: m.date > keep_until)
        drafts.with_context(om_asset_board_update=True).unlink()
        if self.state not in ('draft', 'open'):
            return self.env['account.move']

        kept_moves = self._get_board_moves().filtered(lambda m: m.state != 'cancel')
        has_depreciation = bool(kept_moves.filtered(lambda m: not m.reversed_entry_id))
        imported_amount = 0.0 if has_depreciation else self.opening_depreciation
        residual_amount = (self.value - self.salvage_value - self.opening_depreciation
                           - sum(kept_moves.mapped('asset_depreciation_amount')) + imported_amount)
        cursor = self._get_board_cursor(kept_moves)
        board_values = self._compute_board_values(residual_amount, cursor, imported_amount)
        moves = self.env['account.move'].create([
            self._prepare_depreciation_move_vals(amount, period_start, period_end)
            for period_start, period_end, amount in board_values
        ])
        if self.state == 'open':
            # past entries are posted now, the others on their date
            moves._post(soft=True)
        return moves

    def compute_depreciation_board(self):
        """ Preview the board of draft assets, recompute the rest of the board of running ones. """
        for asset in self:
            asset._recompute_board()
        return True

    def _prepare_depreciation_move_vals(self, amount, period_start, move_date, entry_type='depreciation'):
        self.ensure_one()
        company = self.company_id
        company_currency = company.currency_id
        balance = self.currency_id._convert(amount, company_currency, company, move_date)
        name = _('%s: Depreciation', self.name) if entry_type == 'depreciation' else _('%s: Re-evaluation', self.name)
        line_vals = {
            'name': name,
            'partner_id': self.partner_id.id,
            'analytic_distribution': self.analytic_distribution,
            'currency_id': self.currency_id.id,
        }
        return {
            'ref': name,
            'date': move_date,
            'journal_id': self.journal_id.id,
            'move_type': 'entry',
            'partner_id': self.partner_id.id,
            'depreciation_asset_id': self.id,
            'asset_entry_type': entry_type,
            'asset_depreciation_amount': amount,
            'asset_period_start': period_start,
            'line_ids': [
                Command.create({
                    **line_vals,
                    'account_id': self.account_depreciation_id.id,
                    'balance': -balance,
                    'amount_currency': -amount,
                }),
                Command.create({
                    **line_vals,
                    'account_id': self.account_depreciation_expense_id.id,
                    'balance': balance,
                    'amount_currency': amount,
                }),
            ],
        }

    def _get_residual_at(self, at_date):
        """ Value left to depreciate once the entries dated on or before `at_date` are posted. """
        self.ensure_one()
        moves = self._get_board_moves().filtered(lambda m: m.state != 'cancel' and m.date <= at_date)
        return (self.value - self.salvage_value - self.opening_depreciation
                - sum(moves.mapped('asset_depreciation_amount')))

    def _get_partial_depreciation(self, operation_date):
        """ :return: the draft entry running over `operation_date` and the part of its amount
                     depreciated up to that date """
        self.ensure_one()
        next_move = self._get_board_moves().filtered(
            lambda m: m.state == 'draft' and m.date > operation_date
        ).sorted(lambda m: (m.date, m.id))[:1]
        if not next_move:
            return next_move, 0.0
        period_start = next_move.asset_period_start or self._get_lifetime_start()
        period_months = _month_fraction(period_start, next_move.date)
        elapsed_months = _month_fraction(period_start, operation_date)
        ratio = 1.0 if period_months <= 0 else min(max(elapsed_months / period_months, 0.0), 1.0)
        return next_move, self.currency_id.round(next_move.asset_depreciation_amount * ratio)

    def _depreciate_until(self, operation_date):
        """ Depreciate the running period up to `operation_date` and remove the later entries.
        The entries due up to that date are posted. """
        self.ensure_one()
        due_moves = self._get_board_moves().filtered(lambda m: m.state == 'draft' and m.date <= operation_date)
        due_moves._post(soft=True)
        next_move, amount = self._get_partial_depreciation(operation_date)
        period_start = next_move.asset_period_start or self._get_lifetime_start()
        self._get_board_moves().filtered(
            lambda m: m.state == 'draft' and m.date > operation_date
        ).with_context(om_asset_board_update=True).unlink()
        if next_move and not self.currency_id.is_zero(amount):
            partial_move = self.env['account.move'].create(
                self._prepare_depreciation_move_vals(amount, period_start, operation_date))
            partial_move._post(soft=True)

    # -------------------------------------------------------------------------
    # LIFECYCLE
    # -------------------------------------------------------------------------

    def validate(self):
        self.write({'state': 'open'})
        fields = [
            'method',
            'method_number',
            'method_period',
            'method_end',
            'method_rate',
            'method_progress_factor',
            'method_time',
            'salvage_value',
            'opening_depreciation',
            'invoice_id',
        ]
        ref_tracked_fields = self.env['account.asset.asset'].fields_get(fields)
        for asset in self:
            preview_moves = asset._get_board_moves().filtered(lambda m: m.state == 'draft')
            if preview_moves:
                # keep the amounts that may have been changed on the preview
                preview_moves._post(soft=True)
            else:
                asset._recompute_board()
            tracked_fields = ref_tracked_fields.copy()
            if asset.method == 'none':
                for field_name in ('method_number', 'method_period', 'method_progress_factor',
                                   'method_time', 'method_end', 'method_rate'):
                    tracked_fields.pop(field_name, None)
            elif asset.method == 'linear':
                tracked_fields.pop('method_progress_factor', None)
            if asset.method_time != 'end':
                tracked_fields.pop('method_end', None)
            if asset.method_time != 'number':
                tracked_fields.pop('method_number', None)
            if asset.method_time != 'rate':
                tracked_fields.pop('method_rate', None)
            tracking_asset = asset.with_context(lang=asset.env.lang or asset.env.user.lang or 'en_US')
            dummy, tracking_values = tracking_asset._mail_track(tracked_fields, dict.fromkeys(fields))
            asset.message_post(subject=_('Asset created'), message_type='tracking', tracking_values=tracking_values)

    def _check_lock_date(self, operation_date):
        for asset in self:
            lock_date = asset.company_id._get_user_fiscal_lock_date(asset.journal_id)
            if lock_date and operation_date <= lock_date:
                raise UserError(_(
                    'The operation date %(date)s on "%(asset)s" is on or before the lock date %(lock_date)s.',
                    date=operation_date, asset=asset.name, lock_date=lock_date,
                ))

    def _check_no_posted_entries_after(self, operation_date):
        """ Refuse an operation dated before posted entries of the board: they would stay in the books
        after the asset stopped depreciating. Reversed entries and their reversals cancel out. """
        for asset in self:
            later_moves = asset._get_board_moves().filtered(
                lambda m: m.state == 'posted' and m.date > operation_date
                and not m.reversed_entry_id and not m.asset_entry_reversed
            )
            if later_moves:
                raise UserError(_(
                    '"%(asset)s" has depreciation entries posted after %(date)s (%(entries)s): '
                    'choose a date on or after the last posted entry.',
                    asset=asset.name, date=operation_date,
                    entries=', '.join(str(d) for d in sorted(set(later_moves.mapped('date')))),
                ))

    def _close_if_depreciated(self):
        for asset in self.filtered(lambda a: a.state == 'open'):
            if asset.currency_id.is_zero(asset.value_residual) \
                    and not asset._get_board_moves().filtered(lambda m: m.state == 'draft'):
                # a bookkeeper posts the entries of an asset without having the right to change it
                asset.sudo().write({'state': 'close'})
                asset.sudo().message_post(body=self.env._("Document closed."))

    def _with_running_increases(self, states):
        """ The assets and their value increases in `states`, which follow them when paused,
        resumed or disposed of. """
        return self | self.children_ids.filtered(lambda increase: increase.state in states)

    def _in_books(self):
        """ The assets still carried in the books: the running and paused ones, and the ones
        closed by their last depreciation entry. A fully depreciated asset is only worth its
        salvage value, and it stays on the books until it is sold or disposed of, which is what
        `disposal_date` records. """
        return self.filtered(lambda asset: asset.state in ('open', 'paused')
                             or (asset.state == 'close' and not asset.disposal_date))

    @api.model
    def _links_markup(self, records):
        return Markup(' / ').join([record._get_html_link() for record in records])

    def pause(self, on_date, note=None):
        """ Stop depreciating on `on_date`: the running period is depreciated up to that day
        and the scheduled entries are removed until the asset is resumed. """
        for asset in self._with_running_increases(('open',)):
            if asset.state != 'open':
                raise UserError(_('Only running assets can be paused.'))
            if on_date < asset.date - timedelta(days=1):
                raise UserError(_('"%s" cannot be paused before its acquisition.', asset.name))
            asset._check_lock_date(on_date)
            asset._check_no_posted_entries_after(on_date)
            asset._depreciate_until(on_date)
            if asset.state == 'open':  # else the last partial entry fully depreciated it
                asset.write({'state': 'paused', 'pause_date': on_date})
                asset.message_post(body=_('Depreciation paused on %(date)s. %(note)s', date=on_date, note=note or ''))

    def resume(self, on_date, note=None):
        """ Depreciate again from `on_date`, the paused time lengthens the life of the asset. """
        for asset in self._with_running_increases(('paused',)):
            if asset.state != 'paused':
                raise UserError(_('Only paused assets can be resumed.'))
            if on_date <= asset.pause_date:
                raise UserError(_('"%(asset)s" was paused on %(date)s, resume it after that day.',
                                  asset=asset.name, date=asset.pause_date))
            asset._check_lock_date(on_date)
            pause_date = asset.pause_date
            paused_months = _month_fraction(pause_date, on_date - timedelta(days=1))
            asset.write({
                'state': 'open',
                'pause_date': False,
                'paused_months': asset.paused_months + paused_months,
                'depreciation_restart_date': on_date,
            })
            # the entries up to the pause depreciate the time before it, also when not posted yet
            asset._recompute_board(keep_until=pause_date)
            asset.message_post(body=_('Depreciation resumed on %(date)s. %(note)s', date=on_date, note=note or ''))

    def activate_depreciation(self, on_date, category, note=None):
        """ Start depreciating an asset kept at its value (no depreciation method), e.g. a building finished or land
        prepared for use, with the method of `category`. When the category books its assets on other accounts, the
        value and the depreciation already booked are moved there by a journal entry. The time before `on_date` does
        not shorten the life of the asset. Its value increases are activated with it, until the end of its life. """
        self.ensure_one()
        if self.method != 'none' or self.state != 'open':
            raise UserError(_('Only running assets without depreciation can have their depreciation activated.'))
        if category.method == 'none':
            raise UserError(_('Choose a category with a depreciation method.'))
        self._check_lock_date(on_date)
        increases = self.children_ids.filtered(lambda a: a.state == 'open' and a.method == 'none')
        transfer_lines = []
        for asset in self | increases:
            transfer_lines += asset._prepare_category_transfer_lines(category)
        values = self.onchange_category_id_values(category.id)['value']
        values.pop('account_analytic_id', None)
        values.pop('analytic_distribution', None)
        values.update({
            'asset_account_override_id': False,
            'depreciation_account_override_id': False,
            'expense_account_override_id': False,
            'journal_override_id': False,
        })
        self.with_context(om_asset_account_transfer=True).write({**values, 'category_id': category.id})
        transfer = self.env['account.move']
        if transfer_lines:
            transfer = self.env['account.move'].create({
                'ref': self.env._('%s: Depreciation activated', self.name),
                'date': on_date,
                'journal_id': category.journal_id.id,
                'move_type': 'entry',
                'partner_id': self.partner_id.id,
                'line_ids': transfer_lines,
            })
            transfer._post(soft=False)
        # the life starts on the day the depreciation is activated
        waited = max(_month_fraction(self._get_lifetime_start(), on_date - timedelta(days=1)), 0.0)
        self.write({
            'paused_months': self.paused_months + waited,
            'depreciation_restart_date': on_date,
        })
        self._recompute_board()
        for increase in increases:
            increase.with_context(om_asset_account_transfer=True).write({
                **values,
                **self._get_increase_depreciation_values(max(on_date, increase.date) - timedelta(days=1)),
                'category_id': category.id,
                'depreciation_restart_date': on_date,
            })
            increase._recompute_board()
        body = _('Depreciation activated on %(date)s with the category %(category)s. %(note)s',
                 date=on_date, category=category.name, note=note or '')
        if transfer:
            body = Markup('%s %s') % (body, _('The value is moved to the new account by %s', self._links_markup(transfer)))
        for asset in self | increases:
            asset.message_post(body=body)
        return transfer

    def _prepare_category_transfer_lines(self, category):
        """ The lines moving the gross value and the accumulated depreciation of the asset to the accounts of
        `category`, at the amounts they have in the books. """
        self.ensure_one()
        currency = self.company_id.currency_id
        gross_value, accumulated = self._get_booked_company_amounts()
        depreciation = self.opening_depreciation + sum(self._get_board_moves().filtered(
            lambda m: m.state == 'posted').mapped('asset_depreciation_amount'))
        lines = []
        for old_account, new_account, balance, amount_currency in (
            (self.account_asset_id, category.account_asset_id, gross_value, self.value),
            (self.account_depreciation_id, category.account_depreciation_id, -accumulated, -depreciation),
        ):
            if old_account == new_account or currency.is_zero(balance):
                continue
            for account, sign in ((new_account, 1), (old_account, -1)):
                lines.append(Command.create({
                    'name': self.env._('%s: Depreciation activated', self.name),
                    'partner_id': self.partner_id.id,
                    'analytic_distribution': self.analytic_distribution,
                    'currency_id': self.currency_id.id,
                    'account_id': account.id,
                    'balance': sign * balance,
                    'amount_currency': sign * amount_currency,
                }))
        return lines

    def _get_increase_depreciation_values(self, start_date):
        """ The duration of a value increase of `self` depreciated after `start_date`: it ends with `self`. """
        self.ensure_one()
        return {
            'method': 'linear' if self.method_time == 'rate' and self.method != 'none' else self.method,
            'method_time': 'end',
            'method_end': self._get_lifetime_end() if self.method != 'none' else False,
            'prorata': True,
            'date_first_depreciation': 'manual',
            'first_depreciation_manual_date': self._get_period_end_after(start_date),
        }

    def _create_value_increase(self, increase_date, amount, counterpart_account):
        """ Create and confirm the asset carrying a value increase of `self`, depreciated
        until the end of the life of `self`. """
        self.ensure_one()
        category = self.category_id
        company = self.company_id
        balance = self.currency_id._convert(amount, company.currency_id, company, increase_date)
        name = _('%s: value increase', self.name)
        child = self.create({
            'name': name,
            'code': self.code,
            'category_id': category.id,
            'asset_account_override_id': self.asset_account_override_id.id,
            'depreciation_account_override_id': self.depreciation_account_override_id.id,
            'expense_account_override_id': self.expense_account_override_id.id,
            'journal_override_id': self.journal_override_id.id,
            'prorata_computation_type': self.prorata_computation_type,
            'value': amount,
            'salvage_value': 0.0,
            'currency_id': self.currency_id.id,
            'company_id': company.id,
            'partner_id': self.partner_id.id,
            # the parent depreciates the day of the increase, the increase starts the day after
            'date': increase_date + timedelta(days=1),
            'parent_id': self.id,
            'method_progress_factor': self.method_progress_factor,
            'degressive_year': self.degressive_year,
            'method_period': self.method_period,
            **self._get_increase_depreciation_values(increase_date),
            'account_analytic_id': self.account_analytic_id.id,
            'analytic_distribution': self.analytic_distribution,
        })
        move = self.env['account.move'].create({
            'ref': name,
            'date': increase_date,
            'journal_id': child.journal_id.id,
            'move_type': 'entry',
            'depreciation_asset_id': child.id,
            'asset_entry_type': 'value_increase',
            'line_ids': [
                Command.create({
                    'name': name,
                    'account_id': child.account_asset_id.id,
                    'balance': balance,
                    'partner_id': self.partner_id.id,
                    'analytic_distribution': self.analytic_distribution,
                }),
                Command.create({
                    'name': name,
                    'account_id': counterpart_account.id,
                    'balance': -balance,
                    'partner_id': self.partner_id.id,
                }),
            ],
        })
        move._post(soft=False)
        child.increase_move_id = move
        child.validate()
        self.message_post(body=_('Value increase recorded in %s', child._get_html_link()))
        return child

    @api.depends('invoice_id', 'original_move_line_ids', 'parent_id', 'refunded_asset_id', 'acquisition_move_id',
                 'acquisition_move_id.state', 'state', 'type')
    def _compute_can_create_acquisition(self):
        for asset in self:
            asset.can_create_acquisition = (
                asset.type == 'purchase' and asset.state in ('draft', 'open', 'paused')
                and not (asset.invoice_id or asset.original_move_line_ids or asset.parent_id
                         or asset.refunded_asset_id)
                and (not asset.acquisition_move_id or asset.acquisition_move_id.state == 'cancel'))

    def _create_acquisition_move(self, acquisition_date, counterpart_account):
        """ The draft entry bringing an asset entered by hand into the books: its gross value on the asset
        account, against `counterpart_account` (a supplier, an equity contribution...). The depreciation entries
        are those of the board; an opening depreciation stays without entry. """
        self.ensure_one()
        if not self.can_create_acquisition:
            raise UserError(self.env._('"%s" already has its entry in the books: from its bill, its journal items '
                                       'or an acquisition entry.', self.name))
        self._check_lock_date(acquisition_date)
        company = self.company_id
        currency_values = {}
        balance = self.currency_id._convert(self.value, company.currency_id, company, acquisition_date)
        if self.currency_id != company.currency_id:
            currency_values = {'currency_id': self.currency_id.id}
        name = self.env._('%s: acquisition', self.name)
        move = self.env['account.move'].create({
            'ref': name,
            'date': acquisition_date,
            'journal_id': self.journal_id.id,
            'move_type': 'entry',
            'line_ids': [
                Command.create({
                    'name': name, 'account_id': self.account_asset_id.id, 'balance': balance,
                    'partner_id': self.partner_id.id, 'analytic_distribution': self.analytic_distribution,
                    **currency_values, **({'amount_currency': self.value} if currency_values else {}),
                }),
                Command.create({
                    'name': name, 'account_id': counterpart_account.id, 'balance': -balance,
                    'partner_id': self.partner_id.id,
                    **currency_values, **({'amount_currency': -self.value} if currency_values else {}),
                }),
            ],
        })
        self.acquisition_move_id = move
        self.message_post(body=self.env._('Acquisition entry created: %s', move._get_html_link()))
        return move

    def set_to_close(self, sale_lines=None, disposal_date=None, note=None):
        """ Remove the asset and its value increases from the books.

        :param sale_lines: customer invoice lines when the asset is sold, disposed of otherwise
        :param disposal_date: today when not given
        :return: action opening the disposal entries
        """
        self.ensure_one()
        sale_lines = sale_lines or self.env['account.move.line']
        disposal_date = disposal_date or fields.Date.context_today(self)
        if not self._in_books():
            raise UserError(_('"%s" is no longer in the books: only an asset that is running, paused '
                              'or fully depreciated can be sold or disposed of.', self.name))
        assets = self | self.children_ids._in_books()
        if sale_lines and assets != self:
            raise UserError(_('"%s" has running value increases: dispose of them before selling it.', self.name))

        disposal_moves = self.env['account.move']
        for asset in assets:
            disposal_moves |= asset._dispose(disposal_date, sale_lines if asset == self else sale_lines.browse(), note)
        if not disposal_moves:
            return self.open_entries()
        if len(disposal_moves) == 1:
            return self._open_record_action(disposal_moves)
        return {
            'name': _('Disposal Entries'),
            'res_model': 'account.move',
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'domain': [('id', 'in', disposal_moves.ids)],
        }

    def _get_booked_company_amounts(self):
        """ Gross value and accumulated depreciation of the asset in the books, in company currency. """
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id

        def to_company_currency(amount, at_date):
            return currency.round(self.currency_id._convert(amount, currency, company, at_date))

        # the value increases booked on the asset come in on their date
        increases = self._get_own_increase_moves().filtered(lambda m: m.state == 'posted')
        increase_amounts = [(self._get_increase_amount(move), move.date) for move in increases]
        gross_value = to_company_currency(self.value - sum(amount for amount, _day in increase_amounts), self.date)
        for amount, day in increase_amounts:
            gross_value += to_company_currency(amount, day)
        accumulated = to_company_currency(self.opening_depreciation, self.date)
        for move in self._get_board_moves().filtered(lambda m: m.state == 'posted'):
            accumulated += to_company_currency(move.asset_depreciation_amount, move.date)
        return gross_value, accumulated

    def _get_disposal_balances(self, disposal_date, sale_lines, disposed=None):
        """ Balance per account of the entry removing the asset from the books, in company currency:
        the gross value leaves the asset account, the accumulated depreciation is cancelled, the sale
        price leaves the income accounts of the invoice and the rest is a gain or a loss.

        :param disposed: partial disposal, amounts in the currency of the asset removed from the books:
                         value, opening (depreciation before import) and depreciation (posted)
        :return: (list of (account, balance), book value, sale price)
        """
        company = self.company_id
        currency = company.currency_id

        if disposed:
            gross_value, accumulated = self._get_disposed_company_amounts(
                disposed['value'], disposed['opening'], disposed['depreciation'], disposal_date)
        else:
            gross_value, accumulated = self._get_booked_company_amounts()
        sale_price_by_account = defaultdict(float)
        for line in sale_lines:
            sale_price_by_account[line.account_id] -= line.balance
        sale_price = currency.round(sum(sale_price_by_account.values()))
        book_value = currency.round(gross_value - accumulated)
        if company.asset_disposal_gross:
            return self._get_gross_disposal_balances(
                gross_value, accumulated, sale_price_by_account, sale_price, book_value)
        result = currency.round(sale_price - book_value)
        result_account = company.asset_gain_account_id if result > 0 else company.asset_loss_account_id
        if not currency.is_zero(result) and not result_account:
            raise UserError(_('Set the gain and loss accounts for assets in the Accounting settings.'))

        balances = [(self.account_asset_id, -gross_value), (self.account_depreciation_id, accumulated)]
        balances += [(account, currency.round(amount)) for account, amount in sale_price_by_account.items()]
        balances.append((result_account, -result))
        return [(account, balance) for account, balance in balances
                if account and not currency.is_zero(balance)], book_value, sale_price

    def _get_gross_disposal_balances(self, gross_value, accumulated, sale_price_by_account, sale_price, book_value):
        """ The balances of a disposal booked gross: the sale price moves from the income accounts of the invoice
        to the disposal proceeds account, the book value goes to the disposal cost account. """
        company = self.company_id
        currency = company.currency_id
        proceeds_account = company.asset_disposal_proceeds_account_id
        cost_account = company.asset_disposal_cost_account_id
        if (not currency.is_zero(sale_price) and not proceeds_account) or \
                (not currency.is_zero(book_value) and not cost_account):
            raise UserError(self.env._(
                'Set the disposal proceeds and cost accounts for assets in the Accounting settings.'))
        by_account = defaultdict(float)
        by_account[self.account_asset_id] -= gross_value
        by_account[self.account_depreciation_id] += accumulated
        for account, amount in sale_price_by_account.items():
            by_account[account] += amount
        by_account[proceeds_account] -= sale_price
        by_account[cost_account] += book_value
        return [(account, currency.round(balance)) for account, balance in by_account.items()
                if account and not currency.is_zero(balance)], book_value, sale_price

    def _dispose_partially(self, disposal_date, share, sale_lines=None, note=None):
        """ Sell or dispose of `share` (between 0 and 1) of the asset: the running period is depreciated up to
        `disposal_date`, the same share of the gross value, salvage value and depreciation leaves the books with a
        posted entry booking the gain or the loss, and the rest of the asset depreciates on.

        :return: the partial disposal entry
        """
        self.ensure_one()
        currency = self.currency_id
        sale_lines = sale_lines or self.env['account.move.line']
        if self.state not in ('open', 'paused'):
            raise UserError(_('"%s" is not depreciating: sell or dispose of the whole asset.', self.name))
        if not 0.0 < share < 1.0:
            raise UserError(_('The share of the asset disposed of must be between 0 and 100%.'))
        if self.children_ids.filtered(lambda increase: increase.state in ('open', 'paused')):
            raise UserError(_('"%s" has running value increases: sell or dispose of the whole asset.', self.name))
        if disposal_date < self.date - timedelta(days=1):
            raise UserError(_('"%s" cannot be disposed of before its acquisition.', self.name))
        if disposal_date > fields.Date.context_today(self):
            raise UserError(_('A partial disposal cannot be recorded in the future.'))
        self._check_lock_date(disposal_date)
        self._check_no_posted_entries_after(disposal_date)
        if self.state == 'open':
            self._depreciate_until(disposal_date)
        else:
            # the entries up to the pause may not be posted yet
            self._get_board_moves().filtered(lambda m: m.state == 'draft' and m.date <= disposal_date)._post(soft=True)

        posted_moves = self._get_board_moves().filtered(lambda m: m.state == 'posted')
        disposed = {
            'value': currency.round(self.value * share),
            'salvage': currency.round(self.salvage_value * share),
            'opening': currency.round(self.opening_depreciation * share),
            'depreciation': currency.round(sum(posted_moves.mapped('asset_depreciation_amount')) * share),
        }
        balances, book_value, sale_price = self._get_disposal_balances(disposal_date, sale_lines, disposed=disposed)
        self.write({
            'value': self.value - disposed['value'],
            'salvage_value': self.salvage_value - disposed['salvage'],
            'opening_depreciation': self.opening_depreciation - disposed['opening'],
        })
        label = _('%(asset)s: Partial Sale (%(share)s%%)', asset=self.name, share=round(share * 100, 2)) if sale_lines \
            else _('%(asset)s: Partial Disposal (%(share)s%%)', asset=self.name, share=round(share * 100, 2))
        move = self.env['account.move'].create({
            'ref': label,
            'date': disposal_date,
            'journal_id': self.journal_id.id,
            'move_type': 'entry',
            'depreciation_asset_id': self.id,
            'asset_entry_type': 'partial_disposal',
            'asset_depreciation_amount': -disposed['depreciation'],
            'asset_period_start': disposal_date,
            'asset_disposed_value': disposed['value'],
            'asset_disposed_salvage': disposed['salvage'],
            'asset_disposed_opening': disposed['opening'],
            'line_ids': [
                Command.create({
                    'name': label,
                    'account_id': account.id,
                    'balance': balance,
                    'analytic_distribution': self.analytic_distribution,
                })
                for account, balance in balances
            ],
        })
        move._post(soft=False)
        if self.state == 'open':
            self._recompute_board(keep_until=disposal_date)
        company_currency = self.company_id.currency_id
        result = company_currency.round(sale_price - book_value)
        body = _('%(share)s%% sold on %(date)s (%(invoices)s), %(entry)s. Gain or loss: %(result)s. %(note)s',
                 share=round(share * 100, 2), date=disposal_date, invoices=self._links_markup(sale_lines.move_id),
                 entry=move._get_html_link(), result=result, note=note or '') if sale_lines else \
            _('%(share)s%% disposed of on %(date)s, %(entry)s. Loss: %(result)s. %(note)s',
              share=round(share * 100, 2), date=disposal_date, entry=move._get_html_link(), result=-result,
              note=note or '')
        self.message_post(body=body)
        return move

    def _get_disposed_company_amounts(self, value, opening, depreciation, disposal_date):
        """ Gross value and accumulated depreciation removed by a partial disposal, in company currency. """
        company = self.company_id
        currency = company.currency_id

        def to_company_currency(amount, at_date):
            return currency.round(self.currency_id._convert(amount, currency, company, at_date))

        return (to_company_currency(value, self.date),
                to_company_currency(opening, self.date) + to_company_currency(depreciation, disposal_date))

    def _dispose(self, disposal_date, sale_lines, note=None):
        """ Depreciate up to `disposal_date` and create the draft entry removing the asset from the books. """
        self.ensure_one()
        if disposal_date < self.date - timedelta(days=1):
            raise UserError(_('"%s" cannot be disposed of before its acquisition.', self.name))
        self._check_lock_date(disposal_date)
        self._check_no_posted_entries_after(disposal_date)
        waiting_moves = self._get_board_moves().filtered(lambda m: m.state == 'draft')
        if self.state == 'open' or (self.state == 'paused' and waiting_moves):
            self._depreciate_until(disposal_date)
        # the entries left are dated up to the disposal but wait for their date: the value in the books, so the gain
        # or the loss, depends on them
        due_moves = self._get_board_moves().filtered(lambda m: m.state == 'draft')
        due_moves.auto_post = 'no'
        due_moves._post(soft=False)

        balances, book_value, sale_price = self._get_disposal_balances(disposal_date, sale_lines)
        label = _('%s: Sale', self.name) if sale_lines else _('%s: Disposal', self.name)
        disposal_move = self.env['account.move']
        if balances:
            disposal_move = disposal_move.create({
                'ref': label,
                'date': disposal_date,
                'journal_id': self.journal_id.id,
                'move_type': 'entry',
                'depreciation_asset_id': self.id,
                'asset_entry_type': 'sale' if sale_lines else 'disposal',
                'line_ids': [
                    Command.create({
                        'name': label,
                        'account_id': account.id,
                        'balance': balance,
                        'analytic_distribution': self.analytic_distribution,
                    })
                    for account, balance in balances
                ],
            })
        self.write({
            'state': 'close',
            'pause_date': False,
            'disposal_date': disposal_date,
            'disposal_move_id': disposal_move.id,
            'disposal_result': sale_price - book_value,
        })
        if sale_lines:
            body = _('Sold on %(date)s (%(invoices)s). %(note)s', date=disposal_date,
                     invoices=self._links_markup(sale_lines.move_id), note=note or '')
        else:
            body = _('Disposed of on %(date)s. %(note)s', date=disposal_date, note=note or '')
        self.message_post(body=body)
        return disposal_move

    def set_to_cancelled(self):
        """ Cancel the asset: its journal entries are deleted, or reversed when they cannot be. """
        for asset in self | self.children_ids.filtered(lambda a: a.state not in ('draft', 'cancelled')):
            if asset.state == 'cancelled':
                continue
            if asset.state == 'draft':
                raise UserError(_('Delete the draft asset "%s" instead of cancelling it.', asset.name))
            moves = (asset.depreciation_move_ids | asset.disposal_move_id | asset.increase_move_id
                     | asset.value_increase_move_ids | asset.acquisition_move_id).filtered(
                lambda m: m.state != 'cancel' and not m.reversed_entry_id and not m.reversal_move_ids)
            reversals = moves.with_context(om_asset_board_update=True)._unlink_or_reverse()
            asset.write({
                'state': 'cancelled',
                'pause_date': False,
                'disposal_date': False,
                'disposal_move_id': False,
            })
            if reversals:
                asset.message_post(body=_('Cancelled, the entries that could not be deleted are reversed by %s',
                                          self._links_markup(reversals)))
            else:
                asset.message_post(body=_('Cancelled, its entries are deleted.'))

    def set_to_draft(self):
        for asset in self:
            if asset._get_board_moves().filtered(lambda m: m.state == 'posted'):
                raise UserError(_('"%s" has posted depreciation entries, cancel it instead.', asset.name))
        self.depreciation_move_ids.with_context(om_asset_board_update=True).unlink()
        self.write({'state': 'draft', 'pause_date': False, 'paused_months': 0.0, 'depreciation_restart_date': False})

    @api.depends('value', 'salvage_value', 'opening_depreciation', 'disposal_date',
                 'depreciation_move_ids.state', 'depreciation_move_ids.asset_depreciation_amount')
    def _amount_residual(self):
        for rec in self:
            if rec.disposal_date:
                # sold or disposed of: nothing of it is left in the books
                rec.value_residual = rec.book_value = 0.0
                continue
            posted_moves = rec._get_board_moves().filtered(lambda m: m.state == 'posted')
            rec.value_residual = (rec.value - rec.salvage_value - rec.opening_depreciation
                                  - sum(posted_moves.mapped('asset_depreciation_amount')))
            rec.book_value = rec.value_residual + rec.salvage_value

    @api.depends('children_ids.value', 'children_ids.state')
    def _compute_gross_increase_count(self):
        for asset in self:
            increases = asset.children_ids.filtered(lambda a: a.state != 'cancelled')
            asset.increase_count = len(asset.children_ids)
            asset.increase_value = sum(increases.mapped('value'))

    @api.onchange('company_id')
    def onchange_company_id(self):
        self.currency_id = self.company_id.currency_id.id

    @api.depends('depreciation_move_ids.state', 'disposal_move_id', 'increase_move_id', 'value_increase_move_ids.state',
                 'acquisition_move_id.state')
    def _entry_count(self):
        for asset in self:
            moves = asset.depreciation_move_ids | asset.disposal_move_id | asset.increase_move_id \
                | asset.value_increase_move_ids | asset.acquisition_move_id
            asset.entry_count = len(moves.filtered(lambda m: m.state == 'posted'))

    @api.constrains('date', 'depreciation_start_date', 'prorata', 'method',
                    'date_first_depreciation', 'first_depreciation_manual_date', 'method_time', 'method_end')
    def _check_depreciation_start_date(self):
        for asset in self.filtered(lambda a: a.method != 'none' and a.prorata and a.depreciation_start_date):
            if asset.depreciation_start_date < asset.date:
                raise ValidationError(self.env._('The depreciation start date cannot precede the acquisition date.'))
            if (asset.date_first_depreciation == 'manual' and asset.first_depreciation_manual_date
                    and asset.first_depreciation_manual_date < asset.depreciation_start_date):
                raise ValidationError(self.env._(
                    'The first depreciation entry cannot precede the depreciation start date.'))
            if asset.method_time == 'end' and asset.method_end and asset.method_end < asset.depreciation_start_date:
                raise ValidationError(self.env._('The ending date cannot precede the depreciation start date.'))

    @api.constrains('method', 'method_time', 'method_end', 'method_rate')
    def _check_time_method(self):
        for asset in self.filtered(lambda a: a.method != 'none'):
            if asset.method_time == 'end' and not asset.method_end:
                raise ValidationError(_('Set the ending date of "%s".', asset.name))
            if asset.method_time == 'rate' and float_compare(asset.method_rate, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('The depreciation rate of "%s" must be greater than 0.', asset.name))

    @api.constrains('method', 'method_period')
    def _check_method_period(self):
        for asset in self:
            if asset.method != 'none' and asset.method_period <= 0:
                raise ValidationError(self.env._('The period length of "%s" must be at least one month.', asset.name))

    @api.constrains('value', 'salvage_value', 'opening_depreciation')
    def _check_already_depreciated_amount(self):
        for asset in self:
            # a negative asset (a vendor refund) has a negative depreciation before import, if any
            sign = -1 if asset.value < 0 else 1
            if float_compare(sign * asset.opening_depreciation, 0.0, precision_rounding=asset.currency_id.rounding) < 0 \
                    or float_compare(sign * asset.opening_depreciation, sign * (asset.value - asset.salvage_value),
                                     precision_rounding=asset.currency_id.rounding) > 0:
                raise ValidationError(_(
                    'The depreciation before import of "%s" must be between 0 and its depreciable value.', asset.name))

    @api.onchange('category_id')
    def onchange_category_id(self):
        vals = self.onchange_category_id_values(self.category_id.id)
        # We cannot use 'write' on an object that doesn't exist yet
        if vals:
            for k, v in vals['value'].items():
                setattr(self, k, v)

    @api.onchange('category_id', 'value')
    def _onchange_salvage_value_pct(self):
        for asset in self:
            if asset.category_id.salvage_value_pct:
                asset.salvage_value = asset.category_id._get_salvage_value(asset.value)

    def onchange_category_id_values(self, category_id):
        if category_id:
            category = self.env['account.asset.category'].browse(category_id)
            return {
                'value': {
                    'method': category.method,
                    'method_number': category.method_number,
                    'method_time': category.method_time,
                    'method_period': category.method_period,
                    'method_progress_factor': category.method_progress_factor,
                    'degressive_year': category.degressive_year,
                    'method_end': category.method_end,
                    'method_rate': category.method_rate,
                    'prorata': category.prorata,
                    'prorata_computation_type': category.prorata_computation_type,
                    'date_first_depreciation': category.date_first_depreciation,
                    'account_analytic_id': category.account_analytic_id.id,
                    'analytic_distribution': category.analytic_distribution,
                }
            }

    def copy_data(self, default=None):
        if default is None:
            default = {}
        default['name'] = self.name + _(' (copy)')
        return super().copy_data(default)

    @api.model_create_multi
    def create(self, vals_list):
        # Billing users may create assets but cannot write on them.
        # Resolve inverse fields before creation to avoid a subsequent write.
        account_fields = {
            'account_asset_id': 'asset_account_override_id',
            'account_depreciation_id': 'depreciation_account_override_id',
            'account_depreciation_expense_id': 'expense_account_override_id',
            'journal_id': 'journal_override_id',
        }
        inverse_fields = ['prorata_mode', *account_fields]
        defaults = self.default_get(['category_id', 'prorata', *inverse_fields])
        prepared_vals = []
        for vals in vals_list:
            vals = dict(vals)
            category = self.env['account.asset.category'].browse(
                vals.get('category_id', defaults.get('category_id')) or False
            )

            mode = vals.pop('prorata_mode', defaults.get('prorata_mode'))
            if mode and (mode != 'no_prorata' or vals.get('prorata', defaults.get('prorata'))):
                vals['prorata'] = mode != 'no_prorata'
                vals['prorata_computation_type'] = (
                    mode if mode != 'no_prorata' else 'constant_periods'
                )

            for field, override in account_fields.items():
                if field in vals or field in defaults:
                    target_id = vals.pop(field, defaults.get(field))
                    vals[override] = (
                        target_id if target_id and target_id != category[field].id else False
                    )

            prepared_vals.append(vals)

        context = dict(self.env.context, mail_create_nolog=True)
        for field in inverse_fields:
            context.pop(f'default_{field}', None)
        return super(AccountAssetAsset, self.with_env(self.env(context=context))).create(prepared_vals)

    def write(self, vals):
        account_fields = {
            'account_asset_id': 'asset_account_override_id',
            'account_depreciation_id': 'depreciation_account_override_id',
            'account_depreciation_expense_id': 'expense_account_override_id',
            'journal_id': 'journal_override_id',
        }
        if not self.env.context.get('om_asset_account_transfer'):
            for asset in self:
                for field, override in account_fields.items():
                    if field not in vals and override not in vals:
                        continue
                    target_id = vals.get(override, vals.get(field)) or asset.category_id[field].id
                    if target_id == asset[field].id:
                        continue
                    if asset.state != 'draft':
                        raise UserError(self.env._('Asset accounts can only be changed in draft.'))
                    if field == 'account_asset_id' and (asset.invoice_id or asset.original_move_line_ids
                            or (asset.acquisition_move_id and asset.acquisition_move_id.state != 'cancel')):
                        raise UserError(self.env._(
                            'The asset account cannot be changed after an acquisition entry has been created.'))
                    if (field == 'journal_id' and asset.acquisition_move_id
                            and asset.acquisition_move_id.state != 'cancel'):
                        raise UserError(self.env._(
                            'The journal cannot be changed after an acquisition entry has been created.'))
        res = super().write(vals)
        if 'analytic_distribution' in vals:
            self._get_board_moves().filtered(
                lambda m: m.state == 'draft').line_ids.analytic_distribution = vals['analytic_distribution']
        if BOARD_FIELDS & set(vals):
            # refresh the preview of draft assets, running boards change through the asset actions
            for asset in self.filtered(lambda a: a.state == 'draft' and a.depreciation_move_ids):
                asset._recompute_board()
        return res

    def open_entries(self):
        moves = (self.depreciation_move_ids | self.disposal_move_id | self.increase_move_id
                 | self.value_increase_move_ids | self.acquisition_move_id)
        # same list as the Journal Entries menu, with its "Posted" filter set as the button counts posted entries
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')],
            'search_view_id': [self.env.ref('account.view_account_move_filter').id, 'search'],
            'domain': [('id', 'in', moves.ids)],
            'context': {'create': False, 'view_no_maturity': True},
        }

    def _open_record_action(self, record):
        return {
            'res_model': record._name,
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': record.id,
        }

    def _get_assets_action(self, name):
        """ :return: the action showing these assets, the form when there is only one """
        action = self.env['ir.actions.act_window']._for_xml_id('om_account_asset.action_account_asset_asset_form')
        action.update({
            'name': name,
            'domain': [('id', 'in', self.ids)],
            'context': {'create': False},
        })
        if len(self) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': self.id})
        return action

    def open_invoice(self):
        self.ensure_one()
        return self._open_record_action(self.invoice_id)

    def open_refunded_asset(self):
        self.ensure_one()
        return self._open_record_action(self.refunded_asset_id)

    def open_refunds(self):
        self.ensure_one()
        return self.refund_ids._get_assets_action(_('Refunds of %s', self.name))

    def open_parent_asset(self):
        self.ensure_one()
        return self._open_record_action(self.parent_id)

    def open_disposal_move(self):
        self.ensure_one()
        return self._open_record_action(self.disposal_move_id)

    def action_view_increases(self):
        self.ensure_one()
        action = {
            'name': _('Value Increases'),
            'res_model': 'account.asset.asset',
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.children_ids.ids)],
            'context': {'create': False},
        }
        if len(self.children_ids) == 1:
            action.update({'view_mode': 'form', 'res_id': self.children_ids.id})
        return action


class AccountAssetGroup(models.Model):
    """ Assets that belong together, whatever their category: the machines of a production line, the equipment of
    an office, the parts of a building. """
    _name = 'account.asset.group'
    _description = 'Asset Group'
    _order = 'name, id'
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    active = fields.Boolean(default=True)
    note = fields.Text()
    asset_ids = fields.One2many('account.asset.asset', 'group_id', string='Assets')
    asset_count = fields.Integer(compute='_compute_asset_count', string='# Assets')

    @api.depends('asset_ids')
    def _compute_asset_count(self):
        counts = dict(self.env['account.asset.asset']._read_group(
            [('group_id', 'in', self.ids)], ['group_id'], ['__count']))
        for group in self:
            group.asset_count = counts.get(group, 0)

    def action_view_assets(self):
        self.ensure_one()
        action = self.asset_ids._get_assets_action(_('Assets of %s', self.name))
        if len(self.asset_ids) != 1:
            action['domain'] = [('group_id', '=', self.id)]
        action['context'] = {'default_group_id': self.id}
        return action

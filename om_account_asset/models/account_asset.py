# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import bisect
import calendar
import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero, formatLang
from markupsafe import Markup, escape

DEPRECIATION_METHODS = [
    ('linear', 'Linear'),
    ('degressive', 'Degressive'),
    ('degressive_then_linear', 'Degressive then Linear'),
    ('none', 'No Depreciation'),
]
DEGRESSIVE_METHODS = ('degressive', 'degressive_then_linear')
TIME_METHODS = [
    ('number', 'Number of Entries'),
    ('end', 'Ending Date'),
    ('rate', 'Depreciation Rate'),
]
TIME_METHOD_HELP = (
    "Choose the method to use to compute the dates and number of entries.\n"
    "  * Number of Entries: Fix the number of entries and the time between 2 depreciations.\n"
    "  * Ending Date: Choose the time between 2 depreciations and the date the depreciations won't go beyond.\n"
    "  * Depreciation Rate: Depreciate a fixed percentage of the depreciable value every year."
)
METHOD_HELP = (
    "Choose the method to use to compute the amount of depreciation lines.\n"
    "  * Linear: Calculated on basis of: Gross Value / Number of Depreciations\n"
    "  * Degressive: Calculated on basis of: Residual Value * Degressive Factor\n"
    "  * Degressive then Linear: Degressive, switching to linear as soon as spreading "
    "the residual value over the remaining life gives a higher amount\n"
    "  * No Depreciation: the asset keeps its value, e.g. land or an asset under construction, until its "
    "depreciation is activated"
)
PRORATA_COMPUTATION_TYPES = [
    ('constant_periods', 'Constant Periods'),
    ('daily_computation', 'Based on Days per Period'),
]
PRORATA_COMPUTATION_HELP = (
    "How a period is weighted in the depreciation:\n"
    "  * Constant Periods: every period counts the same.\n"
    "  * Based on Days per Period: every day counts the same, so a period of 31 days depreciates more than one "
    "of 28 days."
)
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

# movements of an asset over a period, read by the Depreciation Schedule reports
MOVEMENT_KEYS = (
    'cost_opening', 'cost_additions', 'cost_disposals', 'cost_closing',
    'depreciation_opening', 'depreciation_acquired', 'depreciation_charge', 'depreciation_disposals',
    'depreciation_closing', 'nbv_opening', 'nbv_closing', 'salvage_value',
)


def _month_fraction(start, end):
    """ Months from the end of day `start` to the end of day `end`, a part of a month counted in days of that
    month. """
    return ((end.year - start.year) * 12 + end.month - start.month
            + end.day / calendar.monthrange(end.year, end.month)[1]
            - start.day / calendar.monthrange(start.year, start.month)[1])


class AccountAssetCategory(models.Model):
    _name = 'account.asset.category'
    _description = 'Asset category'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'analytic.mixin']

    exclude_types = ['asset_receivable', 'asset_cash', 'liability_payable',
                     'liability_credit_card', 'equity', 'equity_unaffected']

    active = fields.Boolean(default=True)
    name = fields.Char(required=True, index=True, string="Asset Type")
    account_analytic_id = fields.Many2one('account.analytic.account', string='Analytic Account')
    # analytic_tag_ids = fields.Many2many('account.analytic.tag', string='Analytic Tag')
    account_asset_id = fields.Many2one('account.account', string='Asset Account',
                                       required=True,
                                       domain=[('account_type', 'not in', exclude_types), ('deprecated', '=', False)],
                                       help="Account used to record the purchase of the asset at its original price.")
    account_depreciation_id = fields.Many2one('account.account',
                                              string='Depreciation Entries: Asset Account',
                                              required=True, domain=[('account_type', 'not in', exclude_types), ('deprecated', '=', False)],
                                              help="Account used in the depreciation entries, to decrease the asset value.")
    account_depreciation_expense_id = fields.Many2one('account.account',
                                                      string='Depreciation Entries: Expense Account',
                                                      required=True,
                                                      domain=[('account_type', 'not in', exclude_types), ('deprecated', '=', False)],
                                                      help="Account used in the periodical entries,"
                                                           " to record a part of the asset as expense.")
    account_asset_gain_id = fields.Many2one('account.account',
                                            string='Disposal Entries: Gain Account',
                                            domain=[('account_type', 'not in', exclude_types), ('deprecated', '=', False)],
                                            help="Account used by the disposal entry to record a sale above"
                                                 " the book value of the asset.")
    account_asset_loss_id = fields.Many2one('account.account',
                                            string='Disposal Entries: Loss Account',
                                            domain=[('account_type', 'not in', exclude_types), ('deprecated', '=', False)],
                                            help="Account used by the disposal entry to record the book value"
                                                 " an asset still carried when it left the books.")
    journal_id = fields.Many2one('account.journal', string='Journal', required=True)
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 default=lambda self: self.env.company)
    method = fields.Selection(
        DEPRECIATION_METHODS, string='Computation Method', required=True, default='linear', help=METHOD_HELP
    )
    method_number = fields.Integer(string='Number of Depreciations', default=5,
                                   help="The number of depreciations needed to depreciate your asset")
    method_period = fields.Integer(string='Period Length', default=1,
                                   help="State here the time between 2 depreciations, in months", required=True)
    method_progress_factor = fields.Float(
        'Degressive Factor', default=0.3,
        help='Yearly rate of the degressive method: 0.3 depreciates 30% of the value left at the start of each year, '
             'spread over the periods of the year.')
    degressive_year = fields.Selection(
        DEGRESSIVE_YEARS, string='Degressive Year', required=True, default='fiscal', tracking=True,
        help=DEGRESSIVE_YEAR_HELP)
    method_time = fields.Selection(TIME_METHODS, string='Time Method', required=True, default='number',
                                   help=TIME_METHOD_HELP)
    method_end = fields.Date('Ending date')
    method_rate = fields.Float(string='Depreciation Rate (%)',
                               help="Percentage of the depreciable value depreciated every year.")
    prorata = fields.Boolean(string='Prorata Temporis',
                             help='Indicates that the first depreciation entry for this asset have to be done from the '
                                  'purchase date instead of the first of January')
    open_asset = fields.Boolean(string='Auto-Confirm Assets',
                                help="Check this if you want to automatically confirm the assets "
                                     "of this category when created by invoices.")
    group_entries = fields.Boolean(string='Group Journal Entries',
                                   help="Check this if you want to group the generated entries by categories.")
    type = fields.Selection([('sale', 'Sale: Revenue Recognition'), ('purchase', 'Purchase: Asset')],
                            required=True, index=True, default='purchase')
    date_first_depreciation = fields.Selection([
        ('last_day_period', 'Based on Last Day of Purchase Period'),
        ('manual', 'Manual (Defaulted on Purchase Date)')],
        string='Depreciation Dates', default='manual', required=True,
        help='The way to compute the date of the first depreciation.\n'
             '  * Based on last day of purchase period: The depreciation dates will'
             ' be based on the last day of the purchase month or the purchase'
             ' year (depending on the periodicity of the depreciations).\n'
             '  * Based on purchase date: The depreciation dates will be based on the purchase date.')
    prorata_computation_type = fields.Selection(
        PRORATA_COMPUTATION_TYPES, string='Computation', required=True, default='constant_periods',
        help=PRORATA_COMPUTATION_HELP)
    asset_properties_definition = fields.PropertiesDefinition(string='Asset Properties')
    salvage_value_pct = fields.Float(
        string='Salvage Value (%)',
        help='Share of the gross value of a new asset of this category that is not depreciated.')

    @api.constrains('method_time', 'method_rate')
    def _check_method_rate(self):
        for category in self:
            if category.method_time == 'rate' and float_compare(category.method_rate, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('The depreciation rate of "%s" must be greater than 0.', category.name))

    @api.constrains('method', 'method_period')
    def _check_method_period(self):
        for category in self:
            if category.method != 'none' and category.method_period <= 0:
                raise ValidationError(_('The period length of "%s" must be at least one month.', category.name))

    @api.constrains('salvage_value_pct')
    def _check_salvage_value_pct(self):
        for category in self:
            if not 0.0 <= category.salvage_value_pct < 100.0:
                raise ValidationError(_('The salvage value of "%s" must be between 0 and 100%%.', category.name))

    def _get_salvage_value(self, value):
        """ The salvage value of a new asset of this category worth `value`. """
        self.ensure_one()
        return self.company_id.currency_id.round(value * self.salvage_value_pct / 100.0)

    @api.onchange('account_asset_id')
    def onchange_account_asset(self):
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

    @api.onchange('method_time')
    def _onchange_method_time(self):
        if self.method_time not in ('number', 'rate'):
            self.prorata = False


class AccountAssetAsset(models.Model):
    _name = 'account.asset.asset'
    _description = 'Asset/Revenue Recognition'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'analytic.mixin']

    entry_count = fields.Integer(compute='_entry_count', string='# Asset Entries')
    name = fields.Char(string='Asset Name', required=True,
                       readonly=True, states={'draft': [('readonly', False)]})
    code = fields.Char(string='Reference', readonly=True,
                       states={'draft': [('readonly', False)]})
    value = fields.Monetary(string='Gross Value', required=True, readonly=True,
                         states={'draft': [('readonly', False)]})
    currency_id = fields.Many2one('res.currency', string='Currency', required=True,
                                  readonly=True, states={'draft': [('readonly', False)]},
        default=lambda self: self.env.user.company_id.currency_id.id)
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 readonly=True, states={'draft': [('readonly', False)]},
                                 default=lambda self: self.env.company)
    note = fields.Text()
    category_id = fields.Many2one('account.asset.category', string='Category',
                                  required=True, change_default=True,
                                  readonly=True, states={'draft': [('readonly', False)]})
    date = fields.Date(string='Date', required=True, readonly=True,
                       states={'draft': [('readonly', False)]}, default=fields.Date.context_today)
    state = fields.Selection([('draft', 'Draft'), ('open', 'Running'), ('paused', 'Paused'), ('close', 'Close'),
                              ('cancelled', 'Cancelled')],
                             'Status', required=True, copy=False, default='draft',
        help="When an asset is created, the status is 'Draft'.\n"
            "If the asset is confirmed, the status goes in 'Running' and the depreciation "
             "lines can be posted in the accounting.\n"
             "A running asset can be put 'Paused': no depreciation is computed until it is resumed.\n"
            "You can manually close an asset when the depreciation is over. If the last line"
             " of depreciation is posted, the asset automatically goes in that status.\n"
             "A cancelled asset had its journal entries removed or reversed.")
    active = fields.Boolean(default=True)
    partner_id = fields.Many2one('res.partner', string='Partner',
                                 readonly=True, states={'draft': [('readonly', False)]})
    method = fields.Selection(
        DEPRECIATION_METHODS, string='Computation Method', required=True, readonly=True,
        states={'draft': [('readonly', False)]}, default='linear', help=METHOD_HELP
    )
    method_number = fields.Integer(string='Number of Depreciations', readonly=True,
                                   states={'draft': [('readonly', False)]}, default=5,
                                   help="The number of depreciations needed to depreciate your asset")
    method_period = fields.Integer(string='Number of Months in a Period', required=True,
                                   readonly=True, default=12, states={'draft': [('readonly', False)]},
        help="The amount of time between two depreciations, in months")
    method_end = fields.Date(string='Ending Date', readonly=True, states={'draft': [('readonly', False)]})
    method_progress_factor = fields.Float(string='Degressive Factor',
                                          readonly=True, default=0.3, states={'draft': [('readonly', False)]},
                                          help='Yearly rate of the degressive method: 0.3 depreciates 30% of the value '
                                               'left at the start of each year, spread over the periods of the year.')
    degressive_year = fields.Selection(
        DEGRESSIVE_YEARS, string='Degressive Year', required=True, default='fiscal', tracking=True,
        readonly=True, states={'draft': [('readonly', False)], 'open': [('readonly', False)]},
        help=DEGRESSIVE_YEAR_HELP)
    value_residual = fields.Monetary(compute='_amount_residual', string='Residual Value')
    method_time = fields.Selection(TIME_METHODS, string='Time Method', required=True, readonly=True, default='number',
                                   states={'draft': [('readonly', False)]}, help=TIME_METHOD_HELP)
    method_rate = fields.Float(string='Depreciation Rate (%)', readonly=True, states={'draft': [('readonly', False)]},
                               help="Percentage of the depreciable value depreciated every year.")
    prorata = fields.Boolean(string='Prorata Temporis', readonly=True, states={'draft': [('readonly', False)]},
        help='Indicates that the first depreciation entry for this asset'
             ' have to be done from the asset date (purchase date) '
             'instead of the first January / Start date of fiscal year')
    depreciation_line_ids = fields.One2many('account.asset.depreciation.line', 'asset_id',
                                            string='Depreciation Lines', readonly=True,
                                            states={'draft': [('readonly', False)], 'open': [('readonly', False)]})
    salvage_value = fields.Monetary(string='Salvage Value', readonly=True,
                                 states={'draft': [('readonly', False)]},
        help="It is the amount you plan to have that you cannot depreciate.")
    opening_depreciation = fields.Monetary(
        string='Opening Depreciation', copy=False, readonly=True, states={'draft': [('readonly', False)]},
        help="Depreciation already booked before the asset was recorded in Odoo, e.g. in a previous "
             "software. The board is computed from the asset date and this amount is deducted from "
             "the first depreciations, so no journal entry is created for it.")
    invoice_id = fields.Many2one('account.move', string='Invoice', states={'draft': [('readonly', False)]}, copy=False)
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
        help=PRORATA_COMPUTATION_HELP)
    book_value = fields.Monetary(
        compute='_compute_book_value', string='Book Value',
        help="Gross value of the asset less the depreciation already recorded. A fully "
             "depreciated asset is still worth its salvage value.")
    pause_date = fields.Date(string='Paused Since', copy=False, readonly=True)
    paused_months = fields.Float(
        copy=False, readonly=True, digits=(16, 6),
        help="Technical field: months the asset was on hold, added to its life.")
    depreciation_restart_date = fields.Date(
        copy=False, readonly=True,
        help="Technical field: date the depreciation restarted after the last pause.")
    increase_move_ids = fields.One2many(
        'account.move', 'asset_increase_id', string='Value Increase Entries', readonly=True)
    disposal_date = fields.Date(string='Disposal Date', readonly=True, copy=False)
    disposal_move_id = fields.Many2one(
        'account.move', string='Disposal Entry', readonly=True, copy=False)
    disposal_result = fields.Monetary(
        string='Gain / Loss on Disposal', readonly=True, copy=False)
    type = fields.Selection(related="category_id.type", string='Type', required=True)
    account_analytic_id = fields.Many2one('account.analytic.account', string='Analytic Account')
    # analytic_tag_ids = fields.Many2many('account.analytic.tag', string='Analytic Tag')
    date_first_depreciation = fields.Selection([
        ('last_day_period', 'Based on Last Day of Purchase Period'),
        ('manual', 'Manual')],
        string='Depreciation Dates', default='manual',
        readonly=True, states={'draft': [('readonly', False)]}, required=True,
        help='The way to compute the date of the first depreciation.\n'
             '  * Based on last day of purchase period: The depreciation'
             ' dates will be based on the last day of the purchase month or the '
             'purchase year (depending on the periodicity of the depreciations).\n'
             '  * Based on purchase date: The depreciation dates will be based on the purchase date.\n')
    first_depreciation_manual_date = fields.Date(
        string='First Depreciation Date',
        readonly=True, states={'draft': [('readonly', False)]},
        help='Note that this date does not alter the computation of the first '
             'journal entry in case of prorata temporis assets. It simply changes its accounting date'
    )

    def unlink(self):
        for asset in self:
            if asset.state in ['open', 'paused', 'close']:
                raise UserError(_('You cannot delete a document that is in %s state.') % (asset.state,))
            for depreciation_line in asset.depreciation_line_ids:
                if depreciation_line.move_id:
                    raise UserError(_('You cannot delete a document that contains posted entries.'))
        return super(AccountAssetAsset, self).unlink()

    @api.model
    def _cron_generate_entries(self):
        self.compute_generated_entries(datetime.today())

    @api.model
    def compute_generated_entries(self, date, asset_type=None):
        # Entries generated : one by grouped category and one by asset from ungrouped category
        created_move_ids = []
        type_domain = []
        if asset_type:
            type_domain = [('type', '=', asset_type)]

        # a paused asset only has the lines up to its pause date left: they are booked when due, like the others
        ungrouped_assets = self.env['account.asset.asset'].search(type_domain + [('state', 'in', ('open', 'paused')), ('category_id.group_entries', '=', False)])
        created_move_ids += ungrouped_assets._compute_entries(date, group_entries=False)

        for grouped_category in self.env['account.asset.category'].search(type_domain + [('group_entries', '=', True)]):
            assets = self.env['account.asset.asset'].search([('state', 'in', ('open', 'paused')), ('category_id', '=', grouped_category.id)])
            created_move_ids += assets._compute_entries(date, group_entries=True)
        return created_move_ids

    def _compute_board_amount(self, sequence, residual_amount, amount_to_depr,
                              undone_dotation_number, posted_depreciation_line_ids,
                              total_days, depreciation_date, year_residual=None, days=None):
        """ :param year_residual: for a degressive asset depreciated by periods shorter than a year, the residual
        value at the start of the year of the life of the asset the line belongs to
        :param days: with the computation based on days, (days of the period of the line, days left in the life of
        the asset from the start of that period) """
        amount = 0
        if sequence == undone_dotation_number:
            amount = residual_amount
        elif days and self.method == 'linear':
            # every day weighs the same: the share of the period in the life left
            period_days, remaining_days = days
            amount = residual_amount * period_days / remaining_days if remaining_days > 0 else residual_amount
        elif days and self.method in DEGRESSIVE_METHODS and self.method_period < 12 and year_residual is not None:
            # the share of the yearly rate of the days of the period, a year counting 365 days
            amount = year_residual * self.method_progress_factor * days[0] / 365.0
        else:
            if self.method == 'linear':
                amount = amount_to_depr / (undone_dotation_number - len(posted_depreciation_line_ids))
                if self.prorata:
                    amount = amount_to_depr / self.method_number
                    if sequence == 1:
                        date = self.date
                        if self.method_period % 12 != 0:
                            month_days = calendar.monthrange(date.year, date.month)[1]
                            days = month_days - date.day + 1
                            amount = (amount_to_depr / self.method_number) / month_days * days
                        else:
                            days = (self.company_id.compute_fiscalyear_dates(date)['date_to'] - date).days + 1
                            amount = (amount_to_depr / self.method_number) / total_days * days
            elif self.method in DEGRESSIVE_METHODS:
                # the degressive factor is a yearly rate: a period shorter than a year depreciates its share of the
                # value left at the start of the year
                if self.method_period < 12 and year_residual is not None:
                    period_amount = year_residual * self.method_progress_factor * self.method_period / 12.0
                else:
                    period_amount = residual_amount * self.method_progress_factor
                amount = period_amount
                if self.prorata:
                    if sequence == 1:
                        date = self.date
                        if self.method_period % 12 != 0:
                            month_days = calendar.monthrange(date.year, date.month)[1]
                            days = month_days - date.day + 1
                            amount = period_amount / month_days * days
                        else:
                            days = (self.company_id.compute_fiscalyear_dates(date)['date_to'] - date).days + 1
                            amount = (residual_amount * self.method_progress_factor) / total_days * days
        return amount

    def _get_degressive_year(self, sequence):
        """ The year of the life of the asset of the depreciation line `sequence` (from 1): with the prorata
        temporis, the first line is a part of the first period. """
        self.ensure_one()
        return int((sequence - 1) * self.method_period // 12)

    def _get_degressive_year_start(self, sequence, residual_amount, posted_lines):
        """ The year of the life of the asset of the line `sequence`, the residual value at its start (the residual
        now plus the depreciation posted since the start of the year) and what the year may still depreciate.

        :return: (year, residual value at the start of the year, amount left for the year)
        """
        self.ensure_one()
        year = self._get_degressive_year(sequence)
        booked = sum(line.amount for line in posted_lines if self._get_degressive_year(line.sequence) == year)
        year_residual = residual_amount + booked
        return year, year_residual, year_residual * self.method_progress_factor - booked

    def _get_board_days(self, depreciation_date, month_day, posted_lines, undone_dotation_number):
        """ For the computation based on days: the days of the period of each line still to compute, and the days
        left in the life of the asset from the start of that period.

        :return: {sequence: (days of the period, days left)}
        """
        self.ensure_one()
        periods = self._get_board_periods(depreciation_date, month_day, posted_lines,
                                          undone_dotation_number)[len(posted_lines):]
        if not periods:
            return {}
        life_end = periods[-1][2]
        return {sequence: ((end - start).days, (life_end - start).days) for sequence, start, end in periods}

    def _get_board_periods(self, depreciation_date, month_day, posted_lines, undone_dotation_number):
        """ The periods of the lines of the board, the posted ones first, then the ones still to compute.

        :return: [(sequence, day before the period, last day of the period)]
        """
        self.ensure_one()
        if self.prorata:
            # the first period starts on the purchase date
            period_start = self.date - timedelta(days=1)
        else:
            first_end = posted_lines[0].depreciation_date if posted_lines else depreciation_date
            period_start = first_end - relativedelta(months=self.method_period)
        periods = []
        for line in posted_lines:
            periods.append((line.sequence, period_start, line.depreciation_date))
            period_start = line.depreciation_date
        cursor = depreciation_date
        for sequence in range(len(posted_lines) + 1, undone_dotation_number + 1):
            periods.append((sequence, period_start, cursor))
            period_start = cursor
            cursor = self._next_depreciation_date(cursor, month_day)
        return periods

    def _uses_fiscal_degressive_year(self):
        """ Whether the years of the degressive method are the fiscal years of the company. A period of a year or
        more stays a year of its own, a depreciation rate does not use the factor. """
        self.ensure_one()
        return (self.degressive_year == 'fiscal' and self.method in DEGRESSIVE_METHODS
                and self.method_period < 12 and self.method_time != 'rate')

    def _get_degressive_fiscal_years(self, periods, posted_lines, sign, daily):
        """ The lines of the board split by fiscal year, for the degressive method by fiscal year. A line weighs
        its months (its days with the computation based on days); a line running over the end of a fiscal year
        takes its share of each year.

        :param periods: the periods of the lines, as `_get_board_periods` gives them
        :return: ({sequence: [(last day of a fiscal year, weight of the line in it)]},
                  {last day of a fiscal year: [weight of its lines, weight of its posted lines, posted amount]})
        """
        self.ensure_one()
        fiscal_ends = {}

        def fiscal_end(day):
            if day not in fiscal_ends:
                fiscal_ends[day] = self.company_id.compute_fiscalyear_dates(day)['date_to']
            return fiscal_ends[day]

        def measure(start, end):
            return float((end - start).days) if daily else _month_fraction(start, end)

        segments = {}
        years = defaultdict(lambda: [0.0, 0.0, 0.0])
        for index, (sequence, start, end) in enumerate(periods):
            if daily:
                weight = float((end - start).days)
            elif self.prorata and sequence == 1:
                # the first period of a prorata temporis asset counts from the purchase date
                month_days = calendar.monthrange(self.date.year, self.date.month)[1]
                weight = self.method_period * (month_days - self.date.day + 1) / month_days
            else:
                weight = float(self.method_period)
            total = measure(start, end)
            parts = []
            cursor = start
            while total > 1e-6:
                year_end = fiscal_end(cursor + timedelta(days=1))
                if year_end >= end:
                    parts.append((year_end, weight * measure(cursor, end) / total))
                    break
                parts.append((year_end, weight * measure(cursor, year_end) / total))
                cursor = year_end
            if not parts:
                parts = [(fiscal_end(end), weight)]
            segments[sequence] = parts
            posted = index < len(posted_lines)
            for year_end, part in parts:
                years[year_end][0] += part
                if posted:
                    years[year_end][1] += part
                    years[year_end][2] += sign * posted_lines[index].amount * (part / weight if weight else 1.0)
        return segments, years

    def _compute_board_undone_dotation_nb(self, depreciation_date, total_days):
        undone_dotation_number = self.method_number
        if self.method_time == 'end':
            end_date = self.method_end
            undone_dotation_number = 0
            while depreciation_date <= end_date:
                depreciation_date = date(depreciation_date.year, depreciation_date.month,
                                         depreciation_date.day) + relativedelta(months=+self.method_period)
                undone_dotation_number += 1
        elif self.method_time == 'rate':
            # the periods of a life of 100 / rate years, the last one shorter when they do not divide it
            undone_dotation_number = math.ceil(1200.0 / self.method_rate / self.method_period - 1e-9)
        if self.prorata:
            undone_dotation_number += 1
        return undone_dotation_number

    def _next_depreciation_date(self, depreciation_date, month_day):
        """ Advance the board cursor by one period, keeping the day of the month. """
        depreciation_date = depreciation_date + relativedelta(months=+self.method_period)

        if month_day > 28 and self.date_first_depreciation == 'manual':
            max_day_in_month = calendar.monthrange(depreciation_date.year, depreciation_date.month)[1]
            depreciation_date = depreciation_date.replace(day=min(max_day_in_month, month_day))

        # datetime doesn't take into account that the number of days is not the same
        # for each month: without this, relativedelta clamps 31-Jan to 28-Feb and the
        # whole board then stays on the 28th (this must apply with prorata too)
        if self.method_period % 12 != 0 and self.date_first_depreciation == 'last_day_period':
            max_day_in_month = calendar.monthrange(depreciation_date.year, depreciation_date.month)[1]
            depreciation_date = depreciation_date.replace(day=max_day_in_month)

        return depreciation_date

    def compute_depreciation_board(self):
        self.ensure_one()

        if self.state == 'paused':
            # nothing is computed until the asset is resumed: the lines up to the pause date stay
            return True
        if self.state == 'cancelled':
            # any write of the asset computes its board: a cancelled asset keeps the lines of its reversed entries
            return True
        if self.depreciation_restart_date:
            return self._compute_board_after_restart()

        # a re-evaluation lowers the value left to depreciate, it is not a period of the board
        posted_depreciation_line_ids = self.depreciation_line_ids.filtered(lambda x: x.move_check and not x.revaluation).sorted(key=lambda l: l.depreciation_date)
        unposted_depreciation_line_ids = self.depreciation_line_ids.filtered(lambda x: not x.move_check)

        # Remove old unposted depreciation lines. We cannot use unlink() with One2many field
        commands = [(2, line_id.id, False) for line_id in unposted_depreciation_line_ids]

        # an asset without depreciation keeps its value until its depreciation is activated
        if self.value_residual != 0.0 and self.method != 'none':
            if self.currency_id.is_zero(self.opening_depreciation):
                vals_list = self._get_board_vals(posted_depreciation_line_ids, self.value_residual)
            else:
                vals_list = self._get_board_vals_with_opening(posted_depreciation_line_ids)
            commands += [(0, False, vals) for vals in vals_list]

        self.write({'depreciation_line_ids': commands})

        return True

    def _get_board_vals(self, posted_depreciation_line_ids, residual_amount):
        """ Values of the depreciation lines still to compute, after `posted_depreciation_line_ids`, depreciating
        `residual_amount`. """
        self.ensure_one()
        vals_list = []
        amount_to_depr = residual_amount

        # if we already have some previous validated entries, starting date is last entry + method period
        if posted_depreciation_line_ids and posted_depreciation_line_ids[-1].depreciation_date:
            last_depreciation_date = fields.Date.from_string(posted_depreciation_line_ids[-1].depreciation_date)
            depreciation_date = last_depreciation_date + relativedelta(months=+self.method_period)
        else:
            # depreciation_date computed from the purchase date
            depreciation_date = self.date
            if self.date_first_depreciation == 'last_day_period':
                # depreciation_date = the last day of the month
                depreciation_date = depreciation_date + relativedelta(day=31)
                # ... or fiscalyear depending the number of period
                if self.method_period == 12:
                    depreciation_date = depreciation_date + relativedelta(month=int(self.company_id.fiscalyear_last_month))
                    depreciation_date = depreciation_date + relativedelta(day=int(self.company_id.fiscalyear_last_day))
                    if depreciation_date < self.date:
                        depreciation_date = depreciation_date + relativedelta(years=1)
            elif self.first_depreciation_manual_date and self.first_depreciation_manual_date != self.date:
                # depreciation_date set manually from the 'first_depreciation_manual_date' field
                depreciation_date = self.first_depreciation_manual_date
        total_days = (depreciation_date.year % 4) and 365 or 366
        month_day = depreciation_date.day
        undone_dotation_number = self._compute_board_undone_dotation_nb(depreciation_date, total_days)
        if self.method_time == 'rate':
            # a higher rate set after some lines were posted: what is left goes on the next line
            undone_dotation_number = max(undone_dotation_number, len(posted_depreciation_line_ids) + 1)

        # a negative asset (a vendor refund) is depreciated the other way round
        sign = -1 if float_compare(residual_amount, 0.0, precision_rounding=self.currency_id.rounding) < 0 else 1
        daily_days = self._get_board_days(depreciation_date, month_day, posted_depreciation_line_ids,
                                          undone_dotation_number) \
            if self.prorata_computation_type == 'daily_computation' else {}
        # a degressive asset depreciated by periods shorter than a year: the residual value at the start of the
        # current year of its life, and what the year may still depreciate
        fiscal = self._uses_fiscal_degressive_year()
        rate = self.method_time == 'rate'
        yearly = self.method in DEGRESSIVE_METHODS and self.method_period < 12 and not fiscal and not rate
        year, year_residual, year_left = self._get_degressive_year_start(
            len(posted_depreciation_line_ids) + 1, residual_amount, posted_depreciation_line_ids)
        if fiscal:
            # the years are the fiscal years: (last day of the year, depreciation it has left, weight left)
            daily = self.prorata_computation_type == 'daily_computation'
            segments, fiscal_years = self._get_degressive_fiscal_years(
                self._get_board_periods(depreciation_date, month_day, posted_depreciation_line_ids,
                                        undone_dotation_number),
                posted_depreciation_line_ids, sign, daily)
            year_end, year_left, year_weight = None, 0.0, 0.0
        for x in range(len(posted_depreciation_line_ids), undone_dotation_number):
            sequence = x + 1
            if yearly and self._get_degressive_year(sequence) != year:
                year = self._get_degressive_year(sequence)
                year_residual = residual_amount
                year_left = year_residual * self.method_progress_factor
            if rate:
                amount = self._get_rate_amount(sequence, residual_amount, undone_dotation_number, total_days,
                                               daily_days.get(sequence))
            elif fiscal and sequence != undone_dotation_number:
                taken = 0.0
                for segment_year, weight in segments[sequence]:
                    if segment_year != year_end:
                        # a new fiscal year: the factor applies to the value left at its start, for the part
                        # of the year the asset depreciates in, less what the year has posted already
                        year_end = segment_year
                        year_total, year_posted, booked = fiscal_years[year_end]
                        year_value = sign * residual_amount - taken + booked
                        year_left = year_value * self.method_progress_factor * year_total \
                            / (365.0 if daily else 12.0) - booked
                        year_weight = year_total - year_posted
                    # what is left of the year, spread evenly over what is left of it
                    part = year_left * weight / year_weight if year_weight > 1e-6 else year_left
                    part = max(part, 0.0)
                    taken += part
                    year_left -= part
                    year_weight -= weight
                amount = self.currency_id.round(min(taken, sign * residual_amount))
                # the rounding stays in the year
                year_left -= amount - taken
                amount = sign * amount
            else:
                amount = self._compute_board_amount(sequence, residual_amount, amount_to_depr,
                                                    undone_dotation_number, posted_depreciation_line_ids,
                                                    total_days, depreciation_date,
                                                    year_residual=year_residual if yearly else None,
                                                    days=daily_days.get(sequence))
            if yearly and sequence != undone_dotation_number:
                # nothing more once the share of the year is reached, e.g. an asset depreciated too much before,
                # which then follows the method from the next year
                amount = sign * max(min(sign * amount, sign * year_left), 0.0)
            if self.method == 'degressive_then_linear' and sequence != undone_dotation_number and not rate:
                # linear as soon as spreading the residual value over the remaining life gives more
                linear = self._get_linear_share(sequence, residual_amount, undone_dotation_number, total_days,
                                                daily_days.get(sequence))
                if sign * linear > sign * amount:
                    if fiscal:
                        year_left -= sign * (linear - amount)
                    amount = linear
            amount = self.currency_id.round(amount)
            if yearly:
                year_left -= amount
            if float_is_zero(amount, precision_rounding=self.currency_id.rounding):
                # skip the line but still move on to the next period, otherwise the following lines would all be
                # dated on the same day (e.g. a degressive year whose share is already depreciated)
                depreciation_date = self._next_depreciation_date(depreciation_date, month_day)
                continue
            residual_amount -= amount
            vals = {
                'amount': amount,
                'asset_id': self.id,
                'sequence': sequence,
                'name': (self.code or '') + '/' + str(sequence),
                'remaining_value': residual_amount,
                'depreciated_value': self.value - (self.salvage_value + residual_amount),
                'depreciation_date': depreciation_date,
            }
            vals_list.append(vals)

            depreciation_date = self._next_depreciation_date(depreciation_date, month_day)
        return vals_list

    def _get_rate_amount(self, sequence, residual_amount, undone_dotation_number, total_days, days=None):
        """ What the line `sequence` depreciates with a depreciation rate: the depreciable value times the yearly
        rate times the share of a year of its period, the last line what is left. A first period of a prorata
        temporis asset is the part of a period of the linear method. """
        self.ensure_one()
        if sequence == undone_dotation_number:
            return residual_amount
        if days:
            year_share = days[0] / 365.0
        else:
            year_share = self.method_period / 12.0
            if self.prorata and sequence == 1:
                if self.method_period % 12 != 0:
                    month_days = calendar.monthrange(self.date.year, self.date.month)[1]
                    year_share *= (month_days - self.date.day + 1) / month_days
                else:
                    fiscal_end = self.company_id.compute_fiscalyear_dates(self.date)['date_to']
                    year_share *= ((fiscal_end - self.date).days + 1) / total_days
        amount = (self.value - self.salvage_value) * self.method_rate / 100.0 * year_share
        # never more than what is left
        return residual_amount if abs(amount) > abs(residual_amount) else amount

    def _get_linear_share(self, sequence, residual_amount, undone_dotation_number, total_days, days=None):
        """ What the line `sequence` depreciates when `residual_amount` is spread evenly over the rest of the life
        of the asset, its first period being a part of a period with the prorata temporis. """
        self.ensure_one()
        if days:
            period_days, remaining_days = days
            return residual_amount * period_days / remaining_days if remaining_days > 0 else residual_amount
        if not self.prorata:
            return residual_amount / (undone_dotation_number - sequence + 1)
        if self.method_period % 12 != 0:
            month_days = calendar.monthrange(self.date.year, self.date.month)[1]
            first = (month_days - self.date.day + 1) / month_days
        else:
            first = ((self.company_id.compute_fiscalyear_dates(self.date)['date_to'] - self.date).days + 1) / total_days
        if sequence == 1:
            return residual_amount * first / (undone_dotation_number - 1)
        return residual_amount / (undone_dotation_number - sequence + 1 - first)

    def _get_board_vals_with_opening(self, posted_depreciation_line_ids):
        """ Values of the depreciation lines still to compute of an asset depreciated in part before it was
        recorded. The board is computed from the asset date as if nothing were depreciated yet, and the opening
        depreciation is deducted from its first periods: a period it covers fully gets no line, the period it
        covers in part depreciates the rest. Once lines are posted, the periods it covers count as depreciated
        before them. """
        self.ensure_one()
        currency = self.currency_id
        Line = self.env['account.asset.depreciation.line']
        full_board = self._get_board_vals(Line, self.value - self.salvage_value)
        sign = 1 if self.opening_depreciation > 0 else -1
        left = self.opening_depreciation
        covered = []
        for vals in full_board:
            if currency.compare_amounts(sign * left, sign * vals['amount']) < 0:
                break
            covered.append(vals)
            left -= vals['amount']
        if not posted_depreciation_line_ids:
            vals_list = full_board[len(covered):]
            if vals_list and not currency.is_zero(left):
                vals_list[0] = dict(vals_list[0], amount=currency.round(vals_list[0]['amount'] - left))
            return vals_list
        opening_lines = Line
        for index, vals in enumerate(covered):
            amount = vals['amount'] + (left if index == len(covered) - 1 else 0.0)
            opening_lines |= Line.new({
                'name': vals['name'],
                'sequence': vals['sequence'],
                'amount': amount,
                'depreciation_date': vals['depreciation_date'],
            })
        return self._get_board_vals(opening_lines | posted_depreciation_line_ids, self.value_residual)

    def _get_lifetime_start(self):
        """ Day before the first period of the board: a period before its first depreciation date, every line
        closing a period. """
        self.ensure_one()
        board = self._get_board_vals(self.env['account.asset.depreciation.line'], self.value - self.salvage_value)
        first_date = board[0]['depreciation_date'] if board else self.date
        return first_date - relativedelta(months=self.method_period)

    def _compute_board_after_restart(self):
        """ The board of an asset resumed after a pause: the lines before the restart stay as they are, the value
        left is depreciated from the restart over the rest of its life, longer by the time it was on hold.

        The rest of the life follows the board the asset would have without any pause, delayed by the time on hold:
        each period of the board after the restart takes the depreciation of the same stretch of that board, the
        whole adjusted to the value left. """
        self.ensure_one()
        currency = self.currency_id
        Line = self.env['account.asset.depreciation.line']
        restart = self.depreciation_restart_date
        kept = self.depreciation_line_ids.filtered(
            lambda line: line.move_check or line.depreciation_date < restart)
        commands = [(2, line.id, False) for line in self.depreciation_line_ids - kept]
        residual = self.value - self.salvage_value - self.opening_depreciation - sum(kept.mapped('amount'))
        theoretical = self._get_board_vals(Line, self.value - self.salvage_value) \
            if self.method != 'none' else []
        if currency.is_zero(residual) or not theoretical:
            self.write({'depreciation_line_ids': commands})
            return True
        # the calendar of the board: the day before its first period, then the end of each period
        calendar_ends = [theoretical[0]['depreciation_date'] - relativedelta(months=self.method_period)]
        calendar_ends += [vals['depreciation_date'] for vals in theoretical]
        month_day = theoretical[0]['depreciation_date'].day
        daily = self.prorata_computation_type == 'daily_computation'

        def position(day):
            """ Months from the start of the board to the end of `day`, a whole period counting its length
            exactly, a part of a period its share of the period (in days with the computation based on days). """
            while calendar_ends[-1] < day:
                calendar_ends.append(self._next_depreciation_date(calendar_ends[-1], month_day))
            index = max(bisect.bisect_left(calendar_ends, day), 1)
            period_start, period_end = calendar_ends[index - 1], calendar_ends[index]
            if daily:
                share = (day - period_start).days / max((period_end - period_start).days, 1)
            else:
                length = _month_fraction(period_start, period_end)
                share = _month_fraction(period_start, day) / length if length > 0 else 1.0
            return (index - 1 + share) * self.method_period

        # the board without pause, as stretches of months: [(from, to, amount)]
        segments = []
        start_position = 0.0
        for vals in theoretical:
            end_position = position(vals['depreciation_date'])
            segments.append((start_position, end_position, vals['amount']))
            start_position = end_position
        # on the board after the restart, the board without pause comes later by the time on hold
        shift = self.paused_months
        life_end = start_position + shift
        cursor = max([restart - timedelta(days=1)] + kept.mapped('depreciation_date'))
        # the period ends after the restart, up to the period the longer life ends in
        ends = []
        index = bisect.bisect_right(calendar_ends, cursor)
        for _dummy in range(5000):
            while index >= len(calendar_ends):
                calendar_ends.append(self._next_depreciation_date(calendar_ends[-1], month_day))
            ends.append(calendar_ends[index])
            if position(calendar_ends[index]) >= life_end - 1e-6:
                break
            index += 1

        def depreciation_between(from_position, to_position):
            amount = 0.0
            for seg_from, seg_to, seg_amount in segments:
                overlap = min(seg_to, to_position) - max(seg_from, from_position)
                if overlap > 1e-9 and seg_to - seg_from > 1e-9:
                    amount += seg_amount * overlap / (seg_to - seg_from)
            return amount

        weights = []
        period_start = cursor
        for end in ends:
            weights.append(depreciation_between(position(period_start) - shift, position(end) - shift))
            period_start = end
        weight_left = sum(weights)
        sequence = len(kept)
        remaining = residual
        for index, (end, weight) in enumerate(zip(ends, weights)):
            if index == len(ends) - 1:
                amount = remaining
            elif abs(weight_left) > 1e-9:
                # the share of the period in what is left, as the board without pause does
                amount = currency.round(remaining * weight / weight_left)
                weight_left -= weight
            else:
                continue
            if currency.is_zero(amount):
                continue
            remaining -= amount
            sequence += 1
            commands.append((0, False, {
                'amount': amount,
                'asset_id': self.id,
                'sequence': sequence,
                'name': (self.code or '') + '/' + str(sequence),
                'remaining_value': remaining,
                'depreciated_value': self.value - (self.salvage_value + remaining),
                'depreciation_date': end,
            }))
        self.write({'depreciation_line_ids': commands})
        return True

    @api.constrains('opening_depreciation', 'value', 'salvage_value')
    def _check_opening_depreciation(self):
        for asset in self:
            if asset.currency_id.is_zero(asset.opening_depreciation):
                continue
            depreciable = asset.value - asset.salvage_value
            sign = -1 if depreciable < 0 else 1
            if sign * asset.opening_depreciation < 0 or asset.currency_id.compare_amounts(
                    sign * asset.opening_depreciation, sign * depreciable) > 0:
                raise ValidationError(_(
                    'The depreciation at import of "%s" must be between zero and its gross value less its salvage '
                    'value.', asset.name))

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
            'invoice_id',
        ]
        ref_tracked_fields = self.env['account.asset.asset'].fields_get(fields)
        for asset in self:
            tracked_fields = ref_tracked_fields.copy()
            if asset.method in ('linear', 'none'):
                del(tracked_fields['method_progress_factor'])
            if asset.method_time != 'end':
                del(tracked_fields['method_end'])
            if asset.method_time == 'end':
                del(tracked_fields['method_number'])
            if asset.method_time != 'rate':
                del(tracked_fields['method_rate'])
            dummy, tracking_value_ids = asset._mail_track(tracked_fields, dict.fromkeys(fields))
            asset.message_post(subject=_('Asset created'), tracking_value_ids=tracking_value_ids)

    def _return_disposal_view(self, move_ids):
        name = _('Disposal Move')
        view_mode = 'form'
        if len(move_ids) > 1:
            name = _('Disposal Moves')
            view_mode = 'tree,form'
        return {
            'name': name,
            'view_type': 'form',
            'view_mode': view_mode,
            'res_model': 'account.move',
            'type': 'ir.actions.act_window',
            'target': 'current',
            'res_id': move_ids[0],
        }

    def _in_books(self):
        """ The assets still carried in the books: the running and paused ones, and the ones closed by
        their last depreciation entry. A fully depreciated asset is only worth its salvage
        value, and it stays on the books until it is sold or disposed of, which is what
        `disposal_date` records. """
        return self.filtered(lambda asset: asset.state in ('open', 'paused')
                             or (asset.state == 'close' and not asset.disposal_date))

    def _check_lock_date(self, operation_date):
        for asset in self:
            lock_date = asset.company_id._get_user_fiscal_lock_date()
            if lock_date and operation_date <= lock_date:
                raise UserError(_(
                    'The operation date %(date)s on "%(asset)s" is on or before the lock date %(lock_date)s.',
                    date=operation_date, asset=asset.name, lock_date=lock_date,
                ))

    def _check_no_posted_lines_after(self, operation_date):
        """ Refuse an operation dated before depreciation lines with an entry: they would stay in the books after
        the asset stopped depreciating. """
        for asset in self:
            later = asset.depreciation_line_ids.filtered(
                lambda line: line.move_check and line.depreciation_date > operation_date)
            if later:
                raise UserError(_(
                    '"%(asset)s" has depreciation entries after %(date)s (%(entries)s): '
                    'choose a date on or after the last one.',
                    asset=asset.name, date=operation_date,
                    entries=', '.join(str(d) for d in sorted(set(later.mapped('depreciation_date')))),
                ))

    def _get_partial_line(self, operation_date):
        """ :return: the line still to post whose period runs over `operation_date` and the part of its amount
        depreciated up to that date. """
        self.ensure_one()
        lines = self.depreciation_line_ids.sorted(lambda line: (line.depreciation_date, line.id))
        next_line = lines.filtered(lambda line: not line.move_check and line.depreciation_date > operation_date)[:1]
        if not next_line:
            return next_line, 0.0
        before = lines.filtered(
            lambda line: line.depreciation_date < next_line.depreciation_date and not line.revaluation)
        period_start = before[-1].depreciation_date if before else self._get_lifetime_start()
        period_months = _month_fraction(period_start, next_line.depreciation_date)
        elapsed_months = _month_fraction(period_start, operation_date)
        ratio = 1.0 if period_months <= 0 else min(max(elapsed_months / period_months, 0.0), 1.0)
        return next_line, self.currency_id.round(next_line.amount * ratio)

    def _depreciate_until_pause(self, operation_date):
        """ Depreciate the running period up to `operation_date` and remove the later lines still to post. The
        lines up to that date stay, booked when due like the other lines. """
        self.ensure_one()
        next_line, amount = self._get_partial_line(operation_date)
        later = self.depreciation_line_ids.filtered(
            lambda line: not line.move_check and line.depreciation_date > operation_date)
        commands = [(2, line.id, False) for line in later]
        if next_line and not self.currency_id.is_zero(amount):
            left = next_line.amount - amount
            commands.append((0, False, {
                'amount': amount,
                'asset_id': self.id,
                'sequence': next_line.sequence,
                'name': next_line.name,
                'remaining_value': next_line.remaining_value + left,
                'depreciated_value': next_line.depreciated_value - left,
                'depreciation_date': operation_date,
            }))
        self.write({'depreciation_line_ids': commands})

    def _revaluate(self, on_date, new_value, counterpart_account=None):
        """ Change the value left to depreciate to `new_value` on `on_date`: a lower value is recorded by a
        re-evaluation entry on the depreciation accounts, a higher one raises the gross value of the asset by an
        entry on its asset account against `counterpart_account`. The lines due up to that day are posted first.

        :return: the difference of value
        """
        self.ensure_one()
        currency = self.currency_id
        if self.state != 'open':
            raise UserError(_('Only running assets can be re-evaluated.'))
        if currency.compare_amounts(self.value, 0.0) < 0:
            raise UserError(_('"%s" is a refund: it cannot be re-evaluated.', self.name))
        if on_date < self.date - timedelta(days=1):
            raise UserError(_('"%s" cannot be modified before its acquisition.', self.name))
        if on_date > fields.Date.context_today(self):
            raise UserError(_('The value of "%s" can only be changed on a past date or today.', self.name))
        if currency.compare_amounts(new_value, 0.0) < 0:
            raise UserError(_('The new depreciable value must be positive.'))
        self._check_lock_date(on_date)
        self._check_no_posted_lines_after(on_date)
        due = self.depreciation_line_ids.filtered(
            lambda line: not line.move_check and line.depreciation_date <= on_date)
        if due:
            due.create_move(post_move=True)
        difference = currency.round(new_value - self.value_residual)
        if currency.is_zero(difference):
            return 0.0
        category = self.category_id
        company = self.company_id
        balance = currency._convert(abs(difference), company.currency_id, company, on_date)
        line_vals = {
            'partner_id': self.partner_id.id,
            'analytic_distribution': self.analytic_distribution,
            'currency_id': currency.id,
        }
        if difference < 0:
            name = _('%s: Re-evaluation', self.name)
            move = self.env['account.move'].create({
                'ref': name,
                'date': on_date,
                'journal_id': category.journal_id.id,
                'move_type': 'entry',
                'line_ids': [
                    Command.create({**line_vals, 'name': name, 'account_id': category.account_depreciation_id.id,
                                    'balance': -balance, 'amount_currency': difference}),
                    Command.create({**line_vals, 'name': name,
                                    'account_id': category.account_depreciation_expense_id.id,
                                    'balance': balance, 'amount_currency': -difference}),
                ],
            })
            sequence = len(self.depreciation_line_ids.filtered(lambda line: line.move_check and not line.revaluation))
            remaining = self.value_residual + difference
            self.write({'depreciation_line_ids': [(0, False, {
                'amount': -difference,
                'asset_id': self.id,
                'sequence': sequence + 1,
                # the name tells a re-evaluation from a depreciation, also in the newer versions
                'name': (self.code or '') + '/re-evaluation',
                'remaining_value': remaining,
                'depreciated_value': self.value - (self.salvage_value + remaining),
                'depreciation_date': on_date,
                'move_id': move.id,
                'revaluation': True,
            })]})
            move.action_post()
        else:
            if not counterpart_account:
                raise UserError(_('Choose the counterpart account of the value increase of "%s".', self.name))
            name = _('%s: value increase', self.name)
            move = self.env['account.move'].create({
                'ref': name,
                'date': on_date,
                'journal_id': category.journal_id.id,
                'move_type': 'entry',
                'asset_increase_id': self.id,
                'asset_increase_amount': difference,
                'line_ids': [
                    Command.create({**line_vals, 'name': name, 'account_id': category.account_asset_id.id,
                                    'balance': balance, 'amount_currency': difference}),
                    Command.create({**line_vals, 'name': name, 'account_id': counterpart_account.id,
                                    'balance': -balance, 'amount_currency': -difference,
                                    'analytic_distribution': False}),
                ],
            })
            move.action_post()
            self.write({'value': self.value + difference})
        return difference

    def pause(self, on_date, note=None):
        """ Stop depreciating on `on_date`: the running period is depreciated up to that day and the later lines
        are removed until the asset is resumed. """
        for asset in self:
            if asset.state != 'open':
                raise UserError(_('Only running assets can be paused.'))
            if on_date < asset.date - timedelta(days=1):
                raise UserError(_('"%s" cannot be paused before its acquisition.', asset.name))
            asset._check_lock_date(on_date)
            asset._check_no_posted_lines_after(on_date)
            asset._depreciate_until_pause(on_date)
            asset.write({'state': 'paused', 'pause_date': on_date})
            asset.message_post(body=escape(_('Depreciation paused on %(date)s. %(note)s')) % {
                'date': on_date, 'note': note or ''})

    def resume(self, on_date, note=None):
        """ Depreciate again from `on_date`, the paused time lengthens the life of the asset. """
        for asset in self:
            if asset.state != 'paused':
                raise UserError(_('Only paused assets can be resumed.'))
            if on_date <= asset.pause_date:
                raise UserError(_('"%(asset)s" was paused on %(date)s, resume it after that day.',
                                  asset=asset.name, date=asset.pause_date))
            asset._check_lock_date(on_date)
            paused_months = _month_fraction(asset.pause_date, on_date - timedelta(days=1))
            asset.write({
                'state': 'open',
                'pause_date': False,
                'paused_months': asset.paused_months + paused_months,
                'depreciation_restart_date': on_date,
            })
            asset.compute_depreciation_board()
            asset.message_post(body=escape(_('Depreciation resumed on %(date)s. %(note)s')) % {
                'date': on_date, 'note': note or ''})

    def _depreciate_until(self, disposal_date):
        """ Stop the depreciation on `disposal_date`: the entries due up to that day are
        posted, the ones scheduled after it are replaced by a single entry for the value
        left to depreciate. """
        self.ensure_one()
        lines = self.depreciation_line_ids.sorted(lambda line: (line.depreciation_date, line.id))
        due = lines.filtered(lambda line: not line.move_check and line.depreciation_date <= disposal_date)
        if due:
            due.create_move(post_move=True)
        scheduled = lines.filtered(lambda line: not line.move_check)
        residual = self.value_residual
        if not scheduled and self.currency_id.is_zero(residual):
            return
        old_values = {'method_end': self.method_end, 'method_number': self.method_number}
        commands = [(2, line.id, False) for line in scheduled]
        sequence = len(self.depreciation_line_ids) - len(scheduled) + 1
        if not self.currency_id.is_zero(residual):
            commands.append((0, False, {
                'amount': residual,
                'asset_id': self.id,
                'sequence': sequence,
                'name': (self.code or '') + '/' + str(sequence),
                'remaining_value': 0.0,
                # the asset is completely depreciated
                'depreciated_value': self.value - self.salvage_value,
                'depreciation_date': disposal_date,
            }))
        self.write({'depreciation_line_ids': commands,
                    'method_end': disposal_date,
                    'method_number': sequence})
        tracked_fields = self.env['account.asset.asset'].fields_get(['method_number', 'method_end'])
        changes, tracking_value_ids = self._mail_track(tracked_fields, old_values)
        if changes:
            self.message_post(subject=_('Depreciation stopped on the disposal of the asset.'),
                              tracking_value_ids=tracking_value_ids)
        last = self.depreciation_line_ids.filtered(lambda line: not line.move_check)
        if last:
            last.create_move(post_move=True)

    def _disposal_balances(self, disposal_date, sale_lines):
        """ Balance per account of the entry removing the asset from the books, in company
        currency: the gross value leaves the asset account, the depreciation recorded so far
        is cancelled, the sale price leaves the income accounts of the invoices and the rest
        is a gain or a loss.

        :return: (list of (account, balance), book value, sale price)
        """
        self.ensure_one()
        category = self.category_id
        company = self.company_id
        currency = company.currency_id

        def in_company_currency(amount):
            return currency.round(self.currency_id._convert(amount, currency, company, disposal_date))

        gross_value = in_company_currency(self.value)
        # the depreciation at import is in the depreciation account too, booked with the opening balances
        accumulated = in_company_currency(
            sum(self.depreciation_line_ids.filtered('move_check').mapped('amount')) + self.opening_depreciation)
        sale_price_by_account = defaultdict(float)
        for line in sale_lines:
            sale_price_by_account[line.account_id] -= line.balance
        sale_price = currency.round(sum(sale_price_by_account.values()))
        book_value = currency.round(gross_value - accumulated)
        result = currency.round(sale_price - book_value)
        result_account = category.account_asset_gain_id if result > 0 else category.account_asset_loss_id
        if not currency.is_zero(result) and not result_account:
            raise UserError(_('Set the gain and loss accounts of the category "%s".', category.name))

        balances = [(category.account_asset_id, -gross_value),
                    (category.account_depreciation_id, accumulated)]
        balances += [(account, currency.round(amount))
                     for account, amount in sale_price_by_account.items()]
        balances.append((result_account, -result))
        return ([(account, balance) for account, balance in balances
                 if account and not currency.is_zero(balance)], book_value, sale_price)

    def dispose(self, disposal_date=None, sale_lines=None, note=None):
        """ Remove the asset from the books: the depreciation stops on `disposal_date` and a
        draft entry cancels the gross value against the depreciation recorded, booking the
        difference with the sale price as a gain or a loss.

        :param sale_lines: invoice lines recording the sale, none when the asset is scrapped
        :return: action opening the disposal entry
        """
        self.ensure_one()
        sale_lines = sale_lines or self.env['account.move.line']
        disposal_date = disposal_date or fields.Date.context_today(self)
        if not self._in_books():
            raise UserError(_('"%s" is no longer in the books: only an asset that is running '
                              'or fully depreciated can be sold or disposed of.', self.name))
        if disposal_date < self.date:
            raise UserError(_('"%s" cannot be disposed of before its acquisition.', self.name))
        self._check_lock_date(disposal_date)
        later_moves = self.depreciation_line_ids.filtered('move_check').mapped('move_id').filtered(
            lambda move: move.date > disposal_date)
        if later_moves:
            # they would stay in the books after the asset left them
            raise UserError(_(
                '"%(asset)s" has depreciation entries after %(date)s (%(entries)s): '
                'choose a date on or after the last one.',
                asset=self.name, date=disposal_date,
                entries=', '.join(str(d) for d in sorted(set(later_moves.mapped('date')))),
            ))

        if self.state in ('open', 'paused'):
            self._depreciate_until(disposal_date)
        balances, book_value, sale_price = self._disposal_balances(disposal_date, sale_lines)
        label = _('%s: Sale', self.name) if sale_lines else _('%s: Disposal', self.name)
        move = self.env['account.move'].create({
            'ref': label,
            'date': disposal_date,
            'journal_id': self.category_id.journal_id.id,
            'move_type': 'entry',
            'line_ids': [(0, 0, {
                'name': label,
                'account_id': account.id,
                'balance': balance,
                'analytic_distribution': self.analytic_distribution,
            }) for account, balance in balances],
        })
        result = sale_price - book_value
        self.write({
            'state': 'close',
            'pause_date': False,
            'disposal_date': disposal_date,
            'disposal_move_id': move.id,
            'disposal_result': result,
        })
        self.message_post(body=_(
            '%(what)s on %(date)s for %(result)s. %(note)s',
            what=_('Sold') if sale_lines else _('Disposed of'), date=disposal_date,
            result=formatLang(self.env, result, currency_obj=self.company_id.currency_id),
            note=note or ''))
        return self._return_disposal_view([move.id])

    def set_to_close(self):
        """ Dispose of the asset today, without a sale price. """
        for asset in self:
            asset.dispose()
        return self._return_disposal_view(self.disposal_move_id.ids) \
            if self.disposal_move_id else self.open_entries()

    def set_to_cancelled(self):
        """ Cancel the asset: its draft journal entries are deleted, the posted ones reversed, the depreciation
        lines without entry removed. """
        for asset in self:
            if asset.state == 'cancelled':
                continue
            if asset.state == 'draft':
                raise UserError(_('Delete the draft asset "%s" instead of cancelling it.', asset.name))
            line_moves = asset.depreciation_line_ids.move_id
            shared = line_moves.filtered(lambda move: move.asset_depreciation_ids.asset_id - asset)
            if shared:
                raise UserError(_(
                    '"%(asset)s" is depreciated in entries grouped with other assets (%(entries)s): they cannot be '
                    'reversed for this asset alone.', asset=asset.name, entries=', '.join(shared.mapped('name'))))
            moves = (line_moves | asset.disposal_move_id | asset.increase_move_ids).filtered(
                lambda move: move.state != 'cancel' and not move.reversed_entry_id and not move.reversal_move_id)
            drafts = moves.filtered(lambda move: move.state == 'draft')
            reversals = (moves - drafts)._reverse_moves(cancel=True)
            asset.depreciation_line_ids.filtered(lambda line: line.move_id in drafts).write({'move_id': False})
            drafts.unlink()
            asset.depreciation_line_ids.filtered(lambda line: not line.move_id).unlink()
            asset.write({
                'state': 'cancelled',
                'pause_date': False,
                'disposal_date': False,
                'disposal_move_id': False,
            })
            if reversals:
                asset.message_post(body=Markup('%s %s') % (
                    _('Cancelled, the posted entries are reversed by'),
                    Markup(' / ').join(move._get_html_link() for move in reversals)))
            else:
                asset.message_post(body=_('Cancelled, its entries are deleted.'))

    def set_to_draft(self):
        self.write({'state': 'draft', 'pause_date': False, 'paused_months': 0.0, 'depreciation_restart_date': False})

    def _get_depreciation_line_dates(self, planned=False):
        """ The depreciation lines of the asset that are in the books, with the date they count on: the date of
        their entry. With `planned`, the other lines too, on the date of their entry or else their own date.

        :return: list of (line, date)
        """
        self.ensure_one()
        if planned:
            return [(line, line.move_id.date or line.depreciation_date) for line in self.depreciation_line_ids]
        return [(line, line.move_id.date) for line in self.depreciation_line_ids if line.move_id.state == 'posted']

    def _get_depreciation_movements(self, date_from, date_to, convert=None, planned=False):
        """ Movements of the cost and of the accumulated depreciation of the asset between `date_from` and
        `date_to`, by MOVEMENT_KEYS, not rounded: the depreciation at import counts as depreciated before the asset
        date, a posted value increase adds to the cost on its date, a re-evaluation lowering the value is
        depreciation of its date, a sale or disposal removes what is left. The depreciation comes from the posted
        entries of the lines, and with `planned` from the other lines too.

        :param convert: function (amount, date) giving an amount of the asset in the currency of the report;
            none keeps the currency of the asset
        """
        self.ensure_one()
        if convert is None:
            def convert(amount, day):
                return amount

        acquired_before = self.date < date_from
        increases = self.increase_move_ids.filtered(lambda move: move.state == 'posted')
        # the asset as acquired, before its value increases
        cost = convert(self.value - sum(increases.mapped('asset_increase_amount')), self.date)
        movements = dict.fromkeys(MOVEMENT_KEYS, 0.0)
        movements['cost_opening' if acquired_before else 'cost_additions'] = cost
        movements['depreciation_opening' if acquired_before else 'depreciation_acquired'] = convert(
            self.opening_depreciation, self.date)
        for move in increases.filtered(lambda m: m.date <= date_to):
            amount = convert(move.asset_increase_amount, move.date)
            movements['cost_opening' if move.date < date_from else 'cost_additions'] += amount
        for line, day in self._get_depreciation_line_dates(planned):
            if day > date_to:
                continue
            movements['depreciation_opening' if day < date_from else 'depreciation_charge'] += convert(
                line.amount, day)
        if self.disposal_date and self.disposal_date <= date_to:
            # what is left of the asset leaves the books
            movements['cost_disposals'] += (
                movements['cost_opening'] + movements['cost_additions'] - movements['cost_disposals'])
            movements['depreciation_disposals'] += (
                movements['depreciation_opening'] + movements['depreciation_acquired']
                + movements['depreciation_charge'] - movements['depreciation_disposals'])
        movements['cost_closing'] = (
            movements['cost_opening'] + movements['cost_additions'] - movements['cost_disposals'])
        movements['depreciation_closing'] = (
            movements['depreciation_opening'] + movements['depreciation_acquired'] + movements['depreciation_charge']
            - movements['depreciation_disposals'])
        movements['nbv_opening'] = movements['cost_opening'] - movements['depreciation_opening']
        movements['nbv_closing'] = movements['cost_closing'] - movements['depreciation_closing']
        movements['salvage_value'] = convert(self.salvage_value, self.date)
        return movements

    @api.depends('value', 'salvage_value', 'opening_depreciation', 'depreciation_line_ids.move_check',
                 'depreciation_line_ids.amount')
    def _amount_residual(self):
        for rec in self:
            total_amount = 0.0
            for line in rec.depreciation_line_ids:
                if line.move_check:
                    total_amount += line.amount
            rec.value_residual = rec.value - total_amount - rec.salvage_value - rec.opening_depreciation

    @api.depends('value', 'opening_depreciation', 'disposal_date', 'depreciation_line_ids.move_check',
                 'depreciation_line_ids.amount')
    def _compute_book_value(self):
        for asset in self:
            if asset.disposal_date:
                # sold or disposed of: nothing of it is left in the books
                asset.book_value = 0.0
                continue
            recorded = sum(asset.depreciation_line_ids.filtered('move_check').mapped('amount'))
            asset.book_value = asset.value - recorded - asset.opening_depreciation

    @api.onchange('company_id')
    def onchange_company_id(self):
        self.currency_id = self.company_id.currency_id.id

    @api.onchange('date_first_depreciation')
    def onchange_date_first_depreciation(self):
        for record in self:
            if record.date_first_depreciation == 'manual':
                record.first_depreciation_manual_date = record.date

    @api.depends('depreciation_line_ids.move_id')
    def _entry_count(self):
        for asset in self:
            asset.entry_count = len(asset._get_entries())

    def _get_entries(self):
        """ Journal entries of the asset: depreciations, disposal and value increases. """
        return self.depreciation_line_ids.move_id | self.disposal_move_id | self.increase_move_ids

    @api.constrains('prorata', 'method_time')
    def _check_prorata(self):
        # constraints are called with the whole recordset: never touch a field on self
        for asset in self:
            if asset.prorata and asset.method_time not in ('number', 'rate'):
                raise ValidationError(_('Prorata temporis can be applied only for the "number of depreciations" time method.'))

    @api.constrains('method_time', 'method_rate')
    def _check_method_rate(self):
        for asset in self:
            if asset.method_time == 'rate' and float_compare(asset.method_rate, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('The depreciation rate of "%s" must be greater than 0.', asset.name))

    @api.constrains('method', 'method_period')
    def _check_method_period(self):
        for asset in self:
            if asset.method != 'none' and asset.method_period <= 0:
                raise ValidationError(_('The period length of "%s" must be at least one month.', asset.name))

    @api.onchange('category_id')
    def onchange_category_id(self):
        vals = self.onchange_category_id_values(self.category_id.id)
        # We cannot use 'write' on an object that doesn't exist yet
        if vals:
            for k, v in vals['value'].items():
                setattr(self, k, v)

    def onchange_category_id_values(self, category_id):
        if category_id:
            category = self.env['account.asset.category'].browse(category_id)
            return {
                'value': {
                    'method': category.method,
                    'method_number': category.method_number,
                    'method_time': category.method_time,
                    'method_rate': category.method_rate,
                    'method_period': category.method_period,
                    'method_progress_factor': category.method_progress_factor,
                    'degressive_year': category.degressive_year,
                    'method_end': category.method_end,
                    'prorata': category.prorata,
                    'prorata_computation_type': category.prorata_computation_type,
                    'date_first_depreciation': category.date_first_depreciation,
                    'account_analytic_id': category.account_analytic_id.id,
                    'analytic_distribution': category.analytic_distribution,
                    # 'analytic_tag_ids': [(6, 0, category.analytic_tag_ids.ids)],
                }
            }

    @api.onchange('category_id', 'value')
    def _onchange_salvage_value_pct(self):
        for asset in self:
            if asset.category_id.salvage_value_pct:
                asset.salvage_value = asset.category_id._get_salvage_value(asset.value)

    @api.onchange('method_time')
    def onchange_method_time(self):
        if self.method_time not in ('number', 'rate'):
            self.prorata = False

    def copy_data(self, default=None):
        if default is None:
            default = {}
        default['name'] = self.name + _(' (copy)')
        return super(AccountAssetAsset, self).copy_data(default)

    def _compute_entries(self, date, group_entries=False):
        depreciation_ids = self.env['account.asset.depreciation.line'].search([
            ('asset_id', 'in', self.ids), ('depreciation_date', '<=', date),
            ('move_check', '=', False)])
        if group_entries:
            return depreciation_ids.create_grouped_move()
        return depreciation_ids.create_move()

    @api.model_create_multi
    def create(self, vals_list):
        assets = super(AccountAssetAsset, self.with_context(mail_create_nolog=True)).create(vals_list)
        for asset in assets:
            asset.sudo().compute_depreciation_board()
        return assets

    def write(self, vals):
        res = super(AccountAssetAsset, self).write(vals)
        if 'depreciation_line_ids' not in vals and 'state' not in vals:
            for rec in self:
                rec.compute_depreciation_board()
        return res

    def open_entries(self):
        move_ids = self._get_entries().ids
        return {
            'name': _('Journal Entries'),
            'view_type': 'form',
            'view_mode': 'tree,form',
            'res_model': 'account.move',
            'view_id': False,
            'type': 'ir.actions.act_window',
            'domain': [('id', 'in', move_ids)],
        }


    def _open_assets_action(self, name):
        action = {
            'name': name,
            'type': 'ir.actions.act_window',
            'res_model': 'account.asset.asset',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.ids)],
        }
        if len(self) == 1:
            action.update({'view_mode': 'form', 'res_id': self.id})
        return action

    def open_refunded_asset(self):
        self.ensure_one()
        return self.refunded_asset_id._open_assets_action(self.refunded_asset_id.name)

    def open_refunds(self):
        self.ensure_one()
        return self.refund_ids._open_assets_action(_('Refunds of %s', self.name))

    def activate_depreciation(self, on_date, category, note=None):
        """ Start depreciating an asset kept at its value (no depreciation method), e.g. a building finished or land
        prepared for use, with the method of `category`. When the category books its assets on another account, the
        value is moved there by a journal entry. The life of the asset starts on `on_date`. """
        self.ensure_one()
        if self.method != 'none' or self.state != 'open':
            raise UserError(_('Only running assets without depreciation can have their depreciation activated.'))
        if category.method == 'none':
            raise UserError(_('Choose a category with a depreciation method.'))
        self._check_lock_date(on_date)
        old_account = self.category_id.account_asset_id
        values = self.onchange_category_id_values(category.id)['value']
        values.pop('account_analytic_id', None)
        values.pop('analytic_distribution', None)
        transfer = self.env['account.move']
        if category.account_asset_id != old_account:
            company_currency = self.company_id.currency_id
            balance = self.currency_id._convert(self.value, company_currency, self.company_id, on_date)
            line_vals = {
                'name': _('%s: Depreciation activated', self.name),
                'partner_id': self.partner_id.id,
                'analytic_distribution': self.analytic_distribution,
                'currency_id': self.currency_id.id,
            }
            transfer = self.env['account.move'].create({
                'ref': line_vals['name'],
                'date': on_date,
                'journal_id': category.journal_id.id,
                'move_type': 'entry',
                'partner_id': self.partner_id.id,
                'line_ids': [
                    Command.create({**line_vals, 'account_id': category.account_asset_id.id,
                                    'balance': balance, 'amount_currency': self.value}),
                    Command.create({**line_vals, 'account_id': old_account.id,
                                    'balance': -balance, 'amount_currency': -self.value}),
                ],
            })
            transfer._post(soft=False)
        # the depreciation starts on the day it is activated, in whole periods: the first entry closes the first
        # period; the asset keeps its purchase date
        self.write({
            **values,
            'category_id': category.id,
            'prorata': False,
            'date_first_depreciation': 'manual',
            'first_depreciation_manual_date': on_date + relativedelta(months=category.method_period, days=-1),
        })
        self.compute_depreciation_board()
        body = _('Depreciation activated on %(date)s with the category %(category)s. %(note)s',
                 date=on_date, category=category.name, note=note or '')
        if transfer:
            body = Markup('%s %s') % (body, _('The value is moved to the new account by %s',
                                              transfer._get_html_link()))
        self.message_post(body=body)
        return transfer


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
        groups = self.env['account.asset.asset']._read_group(
            [('group_id', 'in', self.ids)], ['group_id'], ['group_id'])
        counts = {group['group_id'][0]: group['group_id_count'] for group in groups}
        for group in self:
            group.asset_count = counts.get(group.id, 0)

    def action_view_assets(self):
        self.ensure_one()
        action = self.asset_ids._open_assets_action(_('Assets of %s', self.name))
        if len(self.asset_ids) != 1:
            action['domain'] = [('group_id', '=', self.id)]
        action['context'] = {'default_group_id': self.id}
        return action


class AccountAssetDepreciationLine(models.Model):
    _name = 'account.asset.depreciation.line'
    _description = 'Asset depreciation line'

    name = fields.Char(string='Depreciation Name', required=True, index=True)
    sequence = fields.Integer(required=True)
    asset_id = fields.Many2one('account.asset.asset', string='Asset',
                               required=True, ondelete='cascade')
    parent_state = fields.Selection(related='asset_id.state',
                                    string='State of Asset')
    amount = fields.Monetary(string='Current Depreciation',
                             required=True)
    remaining_value = fields.Monetary(string='Next Period Depreciation',
                                      required=True)
    depreciated_value = fields.Monetary(string='Cumulative Depreciation',
                                        required=True)
    depreciation_date = fields.Date('Depreciation Date', index=True)
    move_id = fields.Many2one('account.move', string='Depreciation Entry')
    move_check = fields.Boolean(compute='_get_move_check', string='Linked',
                                store=True)
    revaluation = fields.Boolean(
        string='Re-evaluation', readonly=True, copy=False,
        help="A change of the value left to depreciate on a date, not the depreciation of a period.")
    move_posted_check = fields.Boolean(compute='_get_move_posted_check',
                                       string='Posted', store=True)
    currency_id = fields.Many2one('res.currency', string='Currency',
                                  related='asset_id.currency_id',
                                  readonly=True)

    @api.depends('move_id')
    def _get_move_check(self):
        for line in self:
            line.move_check = bool(line.move_id)

    @api.depends('move_id.state')
    def _get_move_posted_check(self):
        for line in self:
            line.move_posted_check = True if line.move_id and line.move_id.state == 'posted' else False

    def create_move(self, post_move=True):
        created_moves = self.env['account.move']
        for line in self:
            if line.move_id:
                raise UserError(_('This depreciation is already linked to a journal entry. Please post or delete it.'))
            move_vals = self._prepare_move(line)
            move = self.env['account.move'].create(move_vals)
            line.write({'move_id': move.id, 'move_check': True})
            created_moves |= move

        if post_move and created_moves:
            created_moves.filtered(lambda m: any(m.asset_depreciation_ids.mapped('asset_id.category_id.open_asset'))).action_post()
        return [x.id for x in created_moves]

    def action_create_move(self):
        self.create_move()

    def _prepare_move(self, line):
        category_id = line.asset_id.category_id
        account_analytic_id = line.asset_id.account_analytic_id
        # analytic_tag_ids = line.asset_id.analytic_tag_ids
        analytic_distribution = line.asset_id.analytic_distribution
        depreciation_date = self.env.context.get('depreciation_date') or line.depreciation_date or fields.Date.context_today(self)
        company_currency = line.asset_id.company_id.currency_id
        current_currency = line.asset_id.currency_id
        prec = company_currency.decimal_places
        amount = current_currency._convert(
            line.amount, company_currency, line.asset_id.company_id, depreciation_date)
        asset_name = line.asset_id.name + ' (%s/%s)' % (line.sequence, len(line.asset_id.depreciation_line_ids))
        move_line_1 = {
            'name': asset_name,
            'account_id': category_id.account_depreciation_id.id,
            'debit': 0.0 if float_compare(amount, 0.0, precision_digits=prec) > 0 else -amount,
            'credit': amount if float_compare(amount, 0.0, precision_digits=prec) > 0 else 0.0,
            'partner_id': line.asset_id.partner_id.id,
            # 'analytic_account_id': account_analytic_id.id if category_id.type == 'sale' else False,
            # 'analytic_tag_ids': [(6, 0, analytic_tag_ids.ids)] if category_id.type == 'sale' else False,
            'analytic_distribution': analytic_distribution,
            'currency_id': company_currency != current_currency and current_currency.id or company_currency.id,
            'amount_currency': - 1.0 * line.amount
        }
        move_line_2 = {
            'name': asset_name,
            'account_id': category_id.account_depreciation_expense_id.id,
            'credit': 0.0 if float_compare(amount, 0.0, precision_digits=prec) > 0 else -amount,
            'debit': amount if float_compare(amount, 0.0, precision_digits=prec) > 0 else 0.0,
            'partner_id': line.asset_id.partner_id.id,
            # 'analytic_account_id': account_analytic_id.id if category_id.type == 'purchase' else False,
            # 'analytic_tag_ids': [(6, 0, analytic_tag_ids.ids)] if category_id.type == 'purchase' else False,
            'analytic_distribution': analytic_distribution,
            'currency_id': company_currency != current_currency and current_currency.id or company_currency.id,
            'amount_currency': line.amount,
        }
        move_vals = {
            'ref': line.asset_id.code,
            'date': depreciation_date or False,
            'journal_id': category_id.journal_id.id,
            'line_ids': [(0, 0, move_line_1), (0, 0, move_line_2)],
        }
        return move_vals

    def _prepare_move_grouped(self):
        asset_id = self[0].asset_id
        category_id = asset_id.category_id  # we can suppose that all lines have the same category
        account_analytic_id = asset_id.account_analytic_id
        # analytic_tag_ids = asset_id.analytic_tag_ids
        analytic_distribution = asset_id.analytic_distribution

        depreciation_date = self.env.context.get('depreciation_date') or fields.Date.context_today(self)
        amount = 0.0
        for line in self:
            # Sum amount of all depreciation lines
            company_currency = line.asset_id.company_id.currency_id
            current_currency = line.asset_id.currency_id
            company = line.asset_id.company_id
            amount += current_currency._convert(line.amount, company_currency, company, fields.Date.today())

        name = category_id.name + _(' (grouped)')
        move_line_1 = {
            'name': name,
            'account_id': category_id.account_depreciation_id.id,
            'debit': 0.0,
            'credit': amount,
            'journal_id': category_id.journal_id.id,
            'analytic_account_id': account_analytic_id.id if category_id.type == 'sale' else False,
            'analytic_distribution': analytic_distribution,
            # 'analytic_tag_ids': [(6, 0, analytic_tag_ids.ids)] if category_id.type == 'sale' else False,
        }
        move_line_2 = {
            'name': name,
            'account_id': category_id.account_depreciation_expense_id.id,
            'credit': 0.0,
            'debit': amount,
            'journal_id': category_id.journal_id.id,
            'analytic_account_id': account_analytic_id.id if category_id.type == 'purchase' else False,
            'analytic_distribution': analytic_distribution,
            # 'analytic_tag_ids': [(6, 0, analytic_tag_ids.ids)] if category_id.type == 'purchase' else False,
        }
        move_vals = {
            'ref': category_id.name,
            'date': depreciation_date or False,
            'journal_id': category_id.journal_id.id,
            'line_ids': [(0, 0, move_line_1), (0, 0, move_line_2)],
        }

        return move_vals

    def create_grouped_move(self, post_move=True):
        if not self.exists():
            return []

        created_moves = self.env['account.move']
        move = self.env['account.move'].create(self._prepare_move_grouped())
        self.write({'move_id': move.id, 'move_check': True})
        created_moves |= move

        if post_move and created_moves:
            created_moves.action_post()
        return [x.id for x in created_moves]

    def post_lines_and_close_asset(self):
        # we re-evaluate the assets to determine whether we can close them
        for line in self:
            line.log_message_when_posted()
            asset = line.asset_id
            if asset.currency_id.is_zero(asset.value_residual):
                asset.message_post(body=_("Document closed."))
                asset.write({'state': 'close'})

    def log_message_when_posted(self):
        def _format_message(message_description, tracked_values):
            message = ''
            if message_description:
                message = '<span>%s</span>' % message_description
            for name, values in tracked_values.items():
                message += '<div> &nbsp; &nbsp; &bull; <b>%s</b>: ' % name
                message += '%s</div>' % values
            return message

        for line in self:
            if line.move_id and line.move_id.state == 'draft':
                partner_name = line.asset_id.partner_id.name
                currency_name = line.asset_id.currency_id.name
                msg_values = {_('Currency'): currency_name, _('Amount'): line.amount}
                if partner_name:
                    msg_values[_('Partner')] = partner_name
                msg = _format_message(_('Depreciation line posted.'), msg_values)
                line.asset_id.message_post(body=msg)
    
    def unlink(self):
        for record in self:
            if record.move_check:
                if record.asset_id.category_id.type == 'purchase':
                    msg = _("You cannot delete posted depreciation lines.")
                else:
                    msg = _("You cannot delete posted installment lines.")
                raise UserError(msg)
        return super(AccountAssetDepreciationLine, self).unlink()
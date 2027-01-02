"""The tax depreciation of a tax year (Hungary), asset by asset, next to the book depreciation.

Rules applied (Act LXXXI of 1996 on corporate tax and dividend tax):

* annex 1, points 2 and 3: the rate of the class on the cost, from the day of commissioning to the day of disposal, in
  proportion to the days; the total never exceeds the cost;
* annex 1, point 5: for some assets the planned depreciation of the books is accepted;
* section 8 (1) b): the book depreciation of the year, and the book value of the assets disposed of, increase the profit
  before tax;
* section 7 (1) d): the tax depreciation of the year, and the calculated registered value of the assets disposed of (the
  cost less the tax depreciation taken), decrease it.

Extraordinary depreciation, the rules of business reorganisations and the development reserve are not worked out.
Nothing is booked in the ledger.
"""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


def depreciation_of_days(cost, rate, start, end, year_from, year_to):
    """The depreciation, not rounded, for the days between ``start`` and ``end`` (included) of the tax year."""
    first, last = max(start, year_from), min(end or year_to, year_to)
    days = max((last - first).days + 1, 0)
    return cost * rate / 100.0 * days / ((year_to - year_from).days + 1)


def depreciation_before(cost, rate, start, year_from, rounding):
    """The depreciation taken in the whole tax years between the commissioning and ``year_from``."""
    total = 0.0
    years = []
    while year_from > start:
        year_to, year_from = year_from - relativedelta(days=1), year_from - relativedelta(years=1)
        years.append((year_from, year_to))
    for first, last in reversed(years):
        total = min(cost, total + rounding(depreciation_of_days(cost, rate, start, None, first, last)))
    return total


class OmL10nHuTaxDepreciation(models.Model):
    _name = 'om.l10n.hu.tax.depreciation'
    _description = 'Hungarian Tax Depreciation Register'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Tax Year', required=True, default=lambda self: self._default_date_from(),
                            help="First day of the tax year (the fiscal year of the company).")
    date_to = fields.Date(string='To', compute='_compute_date_to', store=True)
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], string='Status', default='draft',
                             required=True,
                             tracking=True)
    computed_on = fields.Datetime(readonly=True, copy=False)
    line_ids = fields.One2many('om.l10n.hu.tax.depreciation.line', 'register_id', string='Assets', copy=False)
    total_book_increase = fields.Monetary(
        string='Increase of the Profit', compute='_compute_totals', store=True,
        help="Section 8 (1) b): book depreciation and book value of the assets disposed of.")
    total_tax_decrease = fields.Monetary(
        string='Decrease of the Profit', compute='_compute_totals', store=True,
        help="Section 7 (1) d): tax depreciation and calculated registered value of the assets disposed of.")
    total_difference = fields.Monetary(
        string='Net Effect on the Tax Base', compute='_compute_totals', store=True,
        help="Increase less decrease: positive when the tax base is higher than the profit of the books.")

    _company_year_uniq = models.Constraint('unique(company_id, date_from)',
                                           'There is already a register for this tax year.')

    @api.model
    def _default_date_from(self):
        dates = self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self))
        return dates['date_from'] - relativedelta(years=1)

    @api.depends('date_from')
    def _compute_date_to(self):
        for register in self:
            register.date_to = register.date_from + relativedelta(years=1, days=-1) if register.date_from else False

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for register in self:
            years = register.date_from and sorted({register.date_from.year, register.date_to.year})
            register.name = self.env._("Tax Depreciation %(year)s", year='/'.join(map(str, years or [])))

    @api.constrains('date_from', 'company_id')
    def _check_year(self):
        for register in self:
            if register.company_id.compute_fiscalyear_dates(register.date_from)['date_from'] != register.date_from:
                raise ValidationError(self.env._(
                    "A tax year starts on the first day of a fiscal year of %(company)s.",
                    company=register.company_id.name))

    @api.depends('line_ids.book_increase', 'line_ids.tax_decrease')
    def _compute_totals(self):
        for register in self:
            register.total_book_increase = sum(register.line_ids.mapped('book_increase'))
            register.total_tax_decrease = sum(register.line_ids.mapped('tax_decrease'))
            register.total_difference = register.total_book_increase - register.total_tax_decrease

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _hu_assets(self):
        """The assets with a class, commissioned by the end of the year and not disposed of before it."""
        self.ensure_one()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('om_hu_class_id', '!=', False),
            ('state', 'in', ('open', 'paused', 'close')),
        ])
        return assets.filtered(lambda asset: (asset.om_hu_use_date or asset.date) <= self.date_to and not (
            asset.disposal_date and asset.disposal_date < self.date_from))

    def _hu_to_company_currency(self, asset, amount, at_date):
        currency = self.company_id.currency_id
        return currency.round(asset.currency_id._convert(amount, currency, self.company_id, at_date))

    def _hu_book_depreciation(self, asset, date_from=None, date_to=None):
        moves = asset._get_board_moves().filtered(
            lambda move: move.state == 'posted' and move.asset_entry_type == 'depreciation'
            and (not date_from or move.date >= date_from) and (not date_to or move.date <= date_to))
        return sum(self._hu_to_company_currency(asset, move.asset_depreciation_amount, move.date) for move in moves)

    def _hu_previous_line(self, asset):
        """The line of the asset in the register of the year before."""
        return self.env['om.l10n.hu.tax.depreciation.line'].search([
            ('asset_id', '=', asset.id), ('register_id.company_id', '=', self.company_id.id),
            ('register_id.date_to', '=', self.date_from - relativedelta(days=1))], limit=1)

    def _hu_line_values(self, asset):
        self.ensure_one()
        currency = self.currency_id
        asset_class = asset.om_hu_class_id
        start = asset.om_hu_use_date or asset.date
        cost = self._hu_to_company_currency(asset, asset.value, asset.date)
        disposed = asset.disposal_date
        if disposed and not self.date_from <= disposed <= self.date_to:
            disposed = False
        book_before = self._hu_to_company_currency(asset, asset.opening_depreciation, asset.date) \
            + self._hu_book_depreciation(asset, date_to=self.date_from - relativedelta(days=1))
        book_year = self._hu_book_depreciation(asset, self.date_from, self.date_to)
        previous = self._hu_previous_line(asset)
        if previous:
            before = previous.accumulated_end
        elif asset.om_hu_prior_depreciation:
            before = self._hu_to_company_currency(asset, asset.om_hu_prior_depreciation, asset.date)
        elif asset_class.method == 'book':
            before = book_before
        else:
            before = depreciation_before(cost, asset_class.rate, start, self.date_from, currency.round)
        before = min(before, cost)
        year = book_year if asset_class.method == 'book' else currency.round(depreciation_of_days(
            cost, asset_class.rate, start, disposed, self.date_from, self.date_to))
        year = min(year, cost - before)
        return {
            'register_id': self.id, 'asset_id': asset.id, 'class_id': asset_class.id, 'use_date': start,
            'rate': 0.0 if asset_class.method == 'book' else asset_class.rate, 'cost': cost,
            'accumulated_start': before,
            'depreciation': year, 'accumulated_end': before + year, 'disposal_date': disposed,
            'tax_value_disposed': cost - before - year if disposed else 0.0,
            'book_depreciation': book_year,
            'book_value_disposed': max(cost - book_before - book_year, 0.0) if disposed else 0.0,
        }

    def action_compute(self):
        for register in self:
            if register.state != 'draft':
                raise UserError(self.env._("A locked register is not computed again."))
            register.line_ids.unlink()
            self.env['om.l10n.hu.tax.depreciation.line'].create(
                [register._hu_line_values(asset) for asset in register._hu_assets()])
            register.computed_on = fields.Datetime.now()
        return True

    def action_lock(self):
        if any(not register.computed_on for register in self):
            raise UserError(self.env._("Compute the register before locking it."))
        self.write({'state': 'locked'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if any(register.state == 'locked' for register in self):
            raise UserError(self.env._("A locked register cannot be deleted."))


class OmL10nHuTaxDepreciationLine(models.Model):
    _name = 'om.l10n.hu.tax.depreciation.line'
    _description = 'Hungarian Tax Depreciation Line'
    _order = 'register_id, class_id, asset_id'

    register_id = fields.Many2one('om.l10n.hu.tax.depreciation', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='register_id.company_id', store=True)
    currency_id = fields.Many2one(related='register_id.currency_id')
    asset_id = fields.Many2one('account.asset.asset', required=True, ondelete='cascade', index=True)
    class_id = fields.Many2one('om.l10n.hu.asset.class', required=True)
    use_date = fields.Date(string='Commissioned On')
    rate = fields.Float(string='Rate (%)', digits=(16, 2))
    cost = fields.Monetary()
    accumulated_start = fields.Monetary(string='Tax Depreciation Before')
    depreciation = fields.Monetary(string='Tax Depreciation')
    accumulated_end = fields.Monetary(string='Tax Depreciation to Date')
    disposal_date = fields.Date(string='Disposed On')
    tax_value_disposed = fields.Monetary(string='Registered Value Disposed')
    book_depreciation = fields.Monetary()
    book_value_disposed = fields.Monetary()
    book_increase = fields.Monetary(string='Increase', compute='_compute_effect', store=True)
    tax_decrease = fields.Monetary(string='Decrease', compute='_compute_effect', store=True)
    difference = fields.Monetary(string='Effect on the Tax Base', compute='_compute_effect', store=True)

    @api.depends('depreciation', 'tax_value_disposed', 'book_depreciation', 'book_value_disposed')
    def _compute_effect(self):
        for line in self:
            line.book_increase = line.book_depreciation + line.book_value_disposed
            line.tax_decrease = line.depreciation + line.tax_value_disposed
            line.difference = line.book_increase - line.tax_decrease

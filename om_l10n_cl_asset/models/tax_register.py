"""The tax depreciation of a commercial year (Chile), asset by asset, next to the book depreciation.

Rules applied (Ley sobre Impuesto a la Renta, article 31 N° 5, 5 bis and article 14 D; table of useful lives of the
SII, Resolución N° 43 of 2002):

* normal: the cost, less a residual value of one peso kept until the asset is disposed of, on a straight line over
  the normal useful life of the table;
* accelerated (article 31 N° 5): the same over the accelerated life of the table (one third of the normal life);
* accelerated one tenth (article 31 N° 5 bis, smaller companies, new assets): over one tenth of the normal life,
  counted in months, at least twelve months;
* instant (Pro Pyme regime, article 14 D): the whole cost, less the peso, in the year the asset starts to be used;
* the commercial year is the calendar year; in the year the asset starts to be used, the depreciation runs from the
  month of use (that month included), in proportion to the months;
* in the year of disposal, no depreciation: the tax value left (cost less the depreciation already taken) is shown
  as the tax value of the asset disposed of.

The proportion of the first year, the rule of the year of disposal and the one tenth in months are our reading
(UNCONFIRMED). The corrección monetaria of the cost (article 41, general regime) is not applied. Nothing is booked in
the ledger.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from .account_asset import METHODS

RESIDUAL = 1.0


def life_months(method, normal_life, accelerated_life):
    """The tax useful life in months of an asset, or 0 for the instant depreciation."""
    if method == 'instant':
        return 0
    if method == 'accelerated':
        return accelerated_life * 12
    if method == 'accelerated_tenth':
        return max(12, round(normal_life * 12 / 10))
    return normal_life * 12


def depreciation_of_year(cost, months, use_date, year, disposed=False, rounding=lambda value: round(value)):
    """The tax depreciation of one asset in the commercial year ``year``.

    :param cost: the cost of the asset
    :param months: its tax useful life in months, 0 for the instant depreciation
    :param use_date: the date it started to be used
    :return: {'months_before', 'months', 'accumulated_start', 'depreciation', 'accumulated_end', 'value_end',
              'value_disposed'}
    """
    base = max(cost - RESIDUAL, 0.0)
    months_before = max(0, (year - use_date.year) * 12 - (use_date.month - 1))
    months_year = 0 if use_date.year > year else (13 - use_date.month if use_date.year == year else 12)

    def accumulated(elapsed):
        if months == 0:
            return base if elapsed > 0 else 0.0
        return rounding(min(base, base * min(elapsed, months) / months))

    start = accumulated(months_before)
    end = start if disposed else accumulated(months_before + months_year)
    if months:
        months_year = max(0, min(months_year, months - months_before))
    elif months_before:
        months_year = 0
    return {
        'months_before': months_before,
        'months': 0 if disposed else months_year,
        'accumulated_start': start,
        'depreciation': end - start,
        'accumulated_end': end,
        'value_end': 0.0 if disposed else cost - end,
        'value_disposed': cost - start if disposed else 0.0,
    }


class OmL10nClTaxDepreciation(models.Model):
    _name = 'om.l10n.cl.tax.depreciation'
    _description = 'Chile Tax Depreciation Register'
    _inherit = ['mail.thread']
    _order = 'year desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(string='Commercial Year', required=True,
                          default=lambda self: fields.Date.context_today(self).year - 1)
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], default='draft', required=True,
                             tracking=True)
    computed_on = fields.Datetime(readonly=True, copy=False)
    line_ids = fields.One2many('om.l10n.cl.tax.depreciation.line', 'register_id', string='Assets', copy=False)
    total_depreciation = fields.Monetary(string='Tax Depreciation', compute='_compute_totals', store=True)
    total_value_disposed = fields.Monetary(string='Tax Value of Disposals', compute='_compute_totals', store=True)
    total_book_depreciation = fields.Monetary(string='Book Depreciation', compute='_compute_totals', store=True)
    total_difference = fields.Monetary(
        string='Difference', compute='_compute_totals', store=True,
        help="Tax depreciation less book depreciation: the adjustment of the taxable income.")

    _company_year_uniq = models.Constraint('unique(company_id, year)',
                                           'There is already a register for this commercial year.')
    _year_range = models.Constraint('CHECK(year > 1990 AND year < 2200)', 'The commercial year is not valid.')

    @api.depends('year')
    def _compute_name(self):
        for register in self:
            register.name = self.env._("Tax Depreciation %(year)s", year=register.year or '')

    @api.depends('line_ids.depreciation', 'line_ids.value_disposed', 'line_ids.book_depreciation')
    def _compute_totals(self):
        for register in self:
            lines = register.line_ids
            register.total_depreciation = sum(lines.mapped('depreciation'))
            register.total_value_disposed = sum(lines.mapped('value_disposed'))
            register.total_book_depreciation = sum(lines.mapped('book_depreciation'))
            register.total_difference = register.total_depreciation - register.total_book_depreciation

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _om_cl_dates(self):
        self.ensure_one()
        return fields.Date.to_date('%s-01-01' % self.year), fields.Date.to_date('%s-12-31' % self.year)

    def _om_cl_assets(self):
        """The assets with a useful life and a tax method, confirmed, used by the end of the year and not disposed
        of before it."""
        self.ensure_one()
        date_from, date_to = self._om_cl_dates()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('om_cl_class_id', '!=', False),
            ('om_cl_method', 'not in', (False, 'none')), ('state', 'in', ('open', 'paused', 'close')),
        ])
        return assets.filtered(lambda asset: (asset.om_cl_use_date or asset.date) <= date_to and not (
            asset.state == 'close' and asset.disposal_date and asset.disposal_date < date_from))

    def _om_cl_to_company_currency(self, asset, amount, at_date):
        company = self.company_id
        return company.currency_id.round(asset.currency_id._convert(amount, company.currency_id, company, at_date))

    def _om_cl_book_depreciation(self, asset):
        date_from, date_to = self._om_cl_dates()
        posted = asset._get_board_moves().filtered(
            lambda move: move.state == 'posted' and move.asset_entry_type == 'depreciation'
            and date_from <= move.date <= date_to)
        return sum(self._om_cl_to_company_currency(asset, move.asset_depreciation_amount, move.date)
                   for move in posted)

    def _om_cl_line_values(self, asset):
        self.ensure_one()
        date_from, date_to = self._om_cl_dates()
        asset_class = asset.om_cl_class_id
        use_date = asset.om_cl_use_date or asset.date
        cost = self._om_cl_to_company_currency(asset, asset.value, asset.date)
        disposed = bool(asset.state == 'close' and asset.disposal_date
                        and date_from <= asset.disposal_date <= date_to)
        months = life_months(asset.om_cl_method, asset_class.normal_life, asset_class.accelerated_life)
        values = depreciation_of_year(cost, months, use_date, self.year, disposed,
                                      rounding=self.company_id.currency_id.round)
        return {
            'register_id': self.id,
            'asset_id': asset.id,
            'class_id': asset_class.id,
            'method': asset.om_cl_method,
            'use_date': use_date,
            'cost': cost,
            'life_months': months,
            'disposal_date': asset.disposal_date if disposed else False,
            'book_depreciation': self._om_cl_book_depreciation(asset),
            **values,
        }

    def action_compute(self):
        for register in self:
            if register.state != 'draft':
                raise UserError(self.env._("A locked register is not computed again."))
            register.line_ids.unlink()
            self.env['om.l10n.cl.tax.depreciation.line'].create(
                [register._om_cl_line_values(asset) for asset in register._om_cl_assets()])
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


class OmL10nClTaxDepreciationLine(models.Model):
    _name = 'om.l10n.cl.tax.depreciation.line'
    _description = 'Chile Tax Depreciation Register Line'
    _order = 'register_id, class_id, asset_id'

    register_id = fields.Many2one('om.l10n.cl.tax.depreciation', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='register_id.company_id', store=True)
    currency_id = fields.Many2one(related='register_id.currency_id')
    asset_id = fields.Many2one('account.asset.asset', required=True, ondelete='cascade')
    class_id = fields.Many2one('om.l10n.cl.asset.class', string='SII Useful Life', required=True)
    method = fields.Selection(METHODS)
    use_date = fields.Date(string='Used Since')
    life_months = fields.Integer(string='Tax Life (Months)')
    months_before = fields.Integer()
    months = fields.Integer(string='Months This Year')
    cost = fields.Monetary()
    accumulated_start = fields.Monetary(string='Accumulated at Start')
    depreciation = fields.Monetary(string='Tax Depreciation')
    accumulated_end = fields.Monetary(string='Accumulated at End')
    value_end = fields.Monetary(string='Tax Value at End')
    disposal_date = fields.Date(string='Disposed On')
    value_disposed = fields.Monetary(string='Tax Value Disposed')
    book_depreciation = fields.Monetary()
    difference = fields.Monetary(compute='_compute_difference', store=True,
                                 help="Tax depreciation of the asset less its book depreciation.")

    @api.depends('depreciation', 'book_depreciation')
    def _compute_difference(self):
        for line in self:
            line.difference = line.depreciation - line.book_depreciation

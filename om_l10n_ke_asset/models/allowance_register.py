"""The capital allowances of a year of income (Kenya), asset by asset, next to the book depreciation.

Rules applied (Second Schedule to the Income Tax Act as replaced in 2020, straight line on the cost since 2022):

* each asset gets, for each year of income from the year it is first used, the rate of its class applied to its
  cost (the first year rate in the year of first use when the class has one), until the cost is fully allowed;
* the year of income is the fiscal year of the company; the allowance of a year is not reduced for an asset used
  part of the year;
* in the year an asset is disposed of, it gets no allowance: the residue (cost less the allowances already given)
  less the consideration is a balancing deduction when positive, a balancing charge when negative, the charge
  limited to the allowances given (a consideration above the cost is not a balancing charge).

The rules of the year of disposal are our reading of the schedule (UNCONFIRMED). Nothing is booked in the ledger.
"""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


def allowance_of_year(cost, rates, years_before, disposed=False, consideration=0.0):
    """ The capital allowance of one asset in one year of income.

    :param cost: the cost of the asset
    :param rates: function giving the rate (%) of a year of use (0: the year of first use)
    :param years_before: the years of income of use before this one
    :return: {'residue_start', 'allowance', 'balancing_deduction', 'balancing_charge', 'residue_end'}
    """
    residue = cost
    for index in range(years_before):
        residue -= min(residue, round(cost * rates(index) / 100.0, 2))
    residue = round(residue, 2)
    values = {'residue_start': residue, 'allowance': 0.0, 'balancing_deduction': 0.0, 'balancing_charge': 0.0}
    if disposed:
        difference = round(residue - consideration, 2)
        if difference > 0:
            values['balancing_deduction'] = difference
        else:
            values['balancing_charge'] = min(-difference, round(cost - residue, 2))
        values['residue_end'] = 0.0
        return values
    values['allowance'] = min(residue, round(cost * rates(years_before) / 100.0, 2))
    values['residue_end'] = round(residue - values['allowance'], 2)
    return values


class OmL10nKeAllowanceRegister(models.Model):
    _name = 'om.l10n.ke.allowance.register'
    _description = 'Capital Allowance Register (Kenya)'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Year of Income', required=True,
                            default=lambda self: self._default_date_from(),
                            help="First day of the year of income (the fiscal year of the company).")
    date_to = fields.Date(string='To', compute='_compute_date_to', store=True)
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], default='draft', required=True,
                             tracking=True)
    computed_on = fields.Datetime(readonly=True, copy=False)
    line_ids = fields.One2many('om.l10n.ke.allowance.line', 'register_id', string='Assets', copy=False)
    total_allowance = fields.Monetary(string='Capital Allowances', compute='_compute_totals', store=True)
    total_balancing_deduction = fields.Monetary(string='Balancing Deductions', compute='_compute_totals', store=True)
    total_balancing_charge = fields.Monetary(string='Balancing Charges', compute='_compute_totals', store=True)
    total_deduction = fields.Monetary(
        string='Net Tax Deduction', compute='_compute_totals', store=True,
        help="Capital allowances plus balancing deductions less balancing charges.")
    total_book_depreciation = fields.Monetary(string='Book Depreciation', compute='_compute_totals', store=True)
    total_difference = fields.Monetary(
        string='Difference', compute='_compute_totals', store=True,
        help="Net tax deduction less book depreciation: the adjustment of the tax computation.")

    _company_year_uniq = models.Constraint('unique(company_id, date_from)',
                                           'There is already a register for this year of income.')

    @api.model
    def _default_date_from(self):
        today = fields.Date.context_today(self)
        dates = self.env.company.compute_fiscalyear_dates(today)
        return dates['date_from'] - relativedelta(years=1)

    @api.depends('date_from')
    def _compute_date_to(self):
        for register in self:
            register.date_to = register.date_from + relativedelta(years=1, days=-1) if register.date_from else False

    @api.constrains('date_from', 'company_id')
    def _check_year(self):
        for register in self:
            if register.company_id.compute_fiscalyear_dates(register.date_from)['date_from'] != register.date_from:
                raise ValidationError(self.env._(
                    "A year of income starts on the first day of a fiscal year of %(company)s.",
                    company=register.company_id.name))

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for register in self:
            if not register.date_from:
                register.name = self.env._("Capital Allowances")
            elif register.date_from.year == register.date_to.year:
                register.name = self.env._("Capital Allowances %(year)s", year=register.date_from.year)
            else:
                register.name = self.env._("Capital Allowances %(start)s/%(end)s",
                                           start=register.date_from.year, end=register.date_to.year)

    @api.depends('line_ids.allowance', 'line_ids.balancing_deduction', 'line_ids.balancing_charge',
                 'line_ids.book_depreciation')
    def _compute_totals(self):
        for register in self:
            lines = register.line_ids
            register.total_allowance = sum(lines.mapped('allowance'))
            register.total_balancing_deduction = sum(lines.mapped('balancing_deduction'))
            register.total_balancing_charge = sum(lines.mapped('balancing_charge'))
            register.total_deduction = (register.total_allowance + register.total_balancing_deduction
                                        - register.total_balancing_charge)
            register.total_book_depreciation = sum(lines.mapped('book_depreciation'))
            register.total_difference = register.total_deduction - register.total_book_depreciation

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _om_ke_assets(self):
        """ The assets with a class, confirmed, first used by the end of the year and not disposed of before it. """
        self.ensure_one()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('om_ke_class_id', '!=', False),
            ('state', 'in', ('open', 'paused', 'close')),
        ])
        return assets.filtered(lambda asset: (asset.om_ke_first_use_date or asset.date) <= self.date_to and not (
            asset.state == 'close' and asset.disposal_date and asset.disposal_date < self.date_from))

    def _om_ke_years_before(self, first_use):
        """ The years of income between the year of first use and this one. """
        start = self.company_id.compute_fiscalyear_dates(first_use)['date_from']
        delta = relativedelta(self.date_from, start)
        return max(0, delta.years + (1 if delta.months >= 6 else 0))

    def _om_ke_to_company_currency(self, asset, amount, at_date):
        company = self.company_id
        return company.currency_id.round(asset.currency_id._convert(amount, company.currency_id, company, at_date))

    def _om_ke_consideration(self, asset):
        """ The consideration of a disposal: the sale price the sale entry takes out of the income accounts of the
        customer invoice, in company currency (nothing for a disposal without a sale). """
        move = asset.disposal_move_id
        if not move or move.state == 'cancel':
            return 0.0
        company = asset.company_id
        excluded = (asset.category_id.account_asset_id | asset.category_id.account_depreciation_id
                    | company.asset_gain_account_id | company.asset_loss_account_id)
        return company.currency_id.round(sum(
            move.line_ids.filtered(lambda line: line.account_id not in excluded).mapped('balance')))

    def _om_ke_book_depreciation(self, asset):
        posted = asset._get_board_moves().filtered(
            lambda move: move.state == 'posted' and move.asset_entry_type == 'depreciation'
            and self.date_from <= move.date <= self.date_to)
        return sum(self._om_ke_to_company_currency(asset, move.asset_depreciation_amount, move.date)
                   for move in posted)

    def _om_ke_line_values(self, asset):
        self.ensure_one()
        asset_class = asset.om_ke_class_id
        first_use = asset.om_ke_first_use_date or asset.date
        cost = self._om_ke_to_company_currency(asset, asset.value, asset.date)
        disposed = bool(asset.state == 'close' and asset.disposal_date
                        and self.date_from <= asset.disposal_date <= self.date_to)
        consideration = self._om_ke_consideration(asset) if disposed else 0.0
        years_before = self._om_ke_years_before(first_use)
        values = allowance_of_year(cost, asset_class._om_ke_rate, years_before, disposed, consideration)
        return {
            'register_id': self.id,
            'asset_id': asset.id,
            'class_id': asset_class.id,
            'first_use_date': first_use,
            'cost': cost,
            'year_of_use': years_before + 1,
            'rate': 0.0 if disposed else asset_class._om_ke_rate(years_before),
            'disposal_date': asset.disposal_date if disposed else False,
            'consideration': consideration,
            'book_depreciation': self._om_ke_book_depreciation(asset),
            **values,
        }

    def action_compute(self):
        for register in self:
            if register.state != 'draft':
                raise UserError(self.env._("A locked register is not computed again."))
            register.line_ids.unlink()
            self.env['om.l10n.ke.allowance.line'].create(
                [register._om_ke_line_values(asset) for asset in register._om_ke_assets()])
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


class OmL10nKeAllowanceLine(models.Model):
    _name = 'om.l10n.ke.allowance.line'
    _description = 'Capital Allowance Register Line (Kenya)'
    _order = 'register_id, class_id, asset_id'

    register_id = fields.Many2one('om.l10n.ke.allowance.register', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='register_id.company_id', store=True)
    currency_id = fields.Many2one(related='register_id.currency_id')
    asset_id = fields.Many2one('account.asset.asset', required=True, ondelete='cascade')
    class_id = fields.Many2one('om.l10n.ke.allowance.class', required=True)
    first_use_date = fields.Date(string='First Used On')
    year_of_use = fields.Integer(string='Year of Use')
    rate = fields.Float(string='Rate (%)', digits=(16, 2))
    cost = fields.Monetary()
    residue_start = fields.Monetary(string='Residue at Start')
    allowance = fields.Monetary(string='Capital Allowance')
    disposal_date = fields.Date(string='Disposed On')
    consideration = fields.Monetary()
    balancing_deduction = fields.Monetary()
    balancing_charge = fields.Monetary()
    residue_end = fields.Monetary(string='Residue at End')
    book_depreciation = fields.Monetary()
    difference = fields.Monetary(compute='_compute_difference', store=True,
                                 help="Tax deduction of the asset less its book depreciation.")

    @api.depends('allowance', 'balancing_deduction', 'balancing_charge', 'book_depreciation')
    def _compute_difference(self):
        for line in self:
            line.difference = (line.allowance + line.balancing_deduction - line.balancing_charge
                               - line.book_depreciation)

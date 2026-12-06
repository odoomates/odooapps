import calendar
from collections import defaultdict
from datetime import date, timedelta

from odoo import api, fields, models, Command
from odoo.exceptions import UserError, ValidationError

from .depreciation import compute_asset, tax_consideration
from .res_company import MONTHS

# fields of a locked register that may still change
UNLOCKED_FIELDS = {'state', 'deferred_tax_move_id', 'message_main_attachment_id'}
METHODS = [
    ('wdv', 'Written Down Value'),
    ('intangible', 'Intangible'),
    ('precommencement', 'Pre-commencement'),
]
ALLOWANCES = [('none', 'None'), ('initial', 'Initial Allowance'), ('first_year', 'First Year Allowance')]


def tax_year_dates(year, end_month):
    """ First and last day of a tax year: the twelve months ending on the last day of `end_month`, named after the
    normal tax year (July to June) in which that day falls (section 74). """
    end_year = year if end_month <= 6 else year - 1
    date_to = date(end_year, end_month, calendar.monthrange(end_year, end_month)[1])
    start_month = end_month % 12 + 1
    start_year = end_year if start_month <= end_month else end_year - 1
    return date(start_year, start_month, 1), date_to


class OmL10nPkAssetYear(models.Model):
    _name = 'om.l10n.pk.asset.year'
    _description = 'Tax Depreciation Register (Pakistan)'
    _inherit = ['mail.thread']
    _order = 'company_id, year desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True, string='Tax Year')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(
        string='Year', required=True, default=lambda self: self._default_year(), tracking=True,
        help="Tax year as denoted by the Income Tax Ordinance: the calendar year in which the normal tax year ends "
             "(2027 for 1 July 2026 to 30 June 2027).")
    end_month = fields.Selection(
        MONTHS, string='Ends In', required=True, tracking=True,
        default=lambda self: self.env.company.fiscalyear_last_month or '6',
        help="Month in which the tax year ends: June for the normal tax year, another month for a special tax "
             "year. Taken from the fiscal year of the company.")
    date_from = fields.Date(compute='_compute_dates', store=True, string='From')
    date_to = fields.Date(compute='_compute_dates', store=True, string='To')
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], default='draft', required=True,
                             tracking=True, copy=False)
    is_first_year = fields.Boolean(
        compute='_compute_is_first_year',
        help="No register before this one: the opening written down values are entered by hand.")
    previous_year_id = fields.Many2one('om.l10n.pk.asset.year', compute='_compute_is_first_year')
    initial_allowance_rate = fields.Float(
        string='Initial Allowance (%)', digits=(16, 2), tracking=True,
        default=lambda self: self.env.company.om_pk_initial_allowance_rate)
    first_year_allowance_rate = fields.Float(
        string='First Year Allowance (%)', digits=(16, 2), tracking=True,
        default=lambda self: self.env.company.om_pk_first_year_allowance_rate)
    deferred_tax_rate = fields.Float(
        string='Deferred Tax Rate (%)', digits=(16, 3), tracking=True,
        default=lambda self: self.env.company.om_pk_deferred_tax_rate)
    line_ids = fields.One2many('om.l10n.pk.asset.year.line', 'year_id', string='Assets')
    computed_on = fields.Datetime(readonly=True, copy=False)

    opening_wdv = fields.Monetary(compute='_compute_totals', string='Opening WDV')
    additions = fields.Monetary(compute='_compute_totals', help="Cost for tax of the assets put to use in the year.")
    initial_allowance = fields.Monetary(compute='_compute_totals', string='Initial and First Year Allowance')
    depreciation = fields.Monetary(compute='_compute_totals', string='Depreciation and Amortisation',
                                   help="Deduction of the year (business part), allowances excluded.")
    consideration = fields.Monetary(compute='_compute_totals', string='Disposals (Consideration)')
    gain = fields.Monetary(compute='_compute_totals', string='Gain on Disposal',
                           help="Consideration above the written down value: income from business (section 22(8)).")
    loss = fields.Monetary(compute='_compute_totals', string='Loss on Disposal',
                           help="Consideration below the written down value: deduction (section 22(8)).")
    closing_wdv = fields.Monetary(compute='_compute_totals', string='Closing WDV')
    total_deduction = fields.Monetary(compute='_compute_totals', string='Total Tax Deduction',
                                      help="Allowances, depreciation and amortisation, plus the loss minus the gain "
                                           "on disposals.")
    book_depreciation = fields.Monetary(compute='_compute_totals', string='Book Depreciation')
    book_value = fields.Monetary(compute='_compute_totals', string='Book Value')
    timing_difference = fields.Monetary(
        compute='_compute_totals', string='Timing Difference of the Year',
        help="Tax allowances and depreciation minus book depreciation of the year.")
    cumulative_difference = fields.Monetary(
        compute='_compute_totals', string='Cumulative Difference',
        help="Book value minus tax written down value at the end of the year.")

    opening_deferred_tax = fields.Monetary(
        string='Opening Deferred Tax', compute='_compute_opening_deferred_tax', store=True, readonly=False,
        help="Deferred tax at the start of the year: liability positive, asset negative. Taken from the previous "
             "register; entered by hand for the first one.")
    closing_deferred_tax = fields.Monetary(
        string='Closing Deferred Tax', compute='_compute_deferred_tax',
        help="Cumulative difference times the deferred tax rate: liability positive, asset negative.")
    deferred_tax_movement = fields.Monetary(
        string='Deferred Tax of the Year', compute='_compute_deferred_tax',
        help="Charge (positive) or credit (negative) to the profit and loss of the year.")
    deferred_tax_move_id = fields.Many2one('account.move', string='Deferred Tax Entry', readonly=True, copy=False,
                                           check_company=True)
    opening_outdated = fields.Boolean(compute='_compute_opening_outdated')
    partial_disposal_count = fields.Integer(compute='_compute_partial_disposal_count')

    _year_company_uniq = models.Constraint('UNIQUE(company_id, year)',
                                           'There is already a register for this tax year.')

    @api.model
    def _default_year(self):
        today = fields.Date.context_today(self)
        end_month = int(self.env.company.fiscalyear_last_month or 6)
        for year in (today.year, today.year + 1):
            date_from, date_to = tax_year_dates(year, end_month)
            if date_from <= today <= date_to:
                return year
        return today.year

    @api.depends('year', 'end_month')
    def _compute_dates(self):
        for register in self:
            if register.year and register.end_month:
                register.date_from, register.date_to = tax_year_dates(register.year, int(register.end_month))
            else:
                register.date_from = register.date_to = False

    @api.depends('year')
    def _compute_name(self):
        for register in self:
            register.name = self.env._('Tax Year %s', register.year) if register.year else False

    @api.depends('year', 'company_id')
    def _compute_is_first_year(self):
        for register in self:
            earlier = self.search([('company_id', '=', register.company_id.id), ('year', '<', register.year),
                                   ('id', '!=', register._origin.id or 0)], order='year desc', limit=1)
            register.is_first_year = not earlier
            register.previous_year_id = earlier.filtered(lambda r: r.year == register.year - 1)

    @api.depends('line_ids.opening_wdv', 'line_ids.tax_cost', 'line_ids.new_in_year', 'line_ids.initial_allowance',
                 'line_ids.depreciation', 'line_ids.consideration', 'line_ids.gain', 'line_ids.loss',
                 'line_ids.closing_wdv', 'line_ids.book_depreciation', 'line_ids.book_value')
    def _compute_totals(self):
        for register in self:
            lines = register.line_ids
            register.opening_wdv = sum(lines.filtered(lambda line: not line.new_in_year).mapped('opening_wdv'))
            register.additions = sum(lines.filtered('new_in_year').mapped('tax_cost'))
            register.initial_allowance = sum(lines.mapped('initial_allowance'))
            register.depreciation = sum(lines.mapped('depreciation'))
            register.consideration = sum(lines.mapped('consideration'))
            register.gain = sum(lines.mapped('gain'))
            register.loss = sum(lines.mapped('loss'))
            register.closing_wdv = sum(lines.mapped('closing_wdv'))
            register.total_deduction = register.initial_allowance + register.depreciation + register.loss \
                - register.gain
            register.book_depreciation = sum(lines.mapped('book_depreciation'))
            register.book_value = sum(lines.mapped('book_value'))
            register.timing_difference = register.initial_allowance + register.depreciation \
                - register.book_depreciation
            register.cumulative_difference = register.book_value - register.closing_wdv

    @api.depends('year', 'company_id')
    def _compute_opening_deferred_tax(self):
        for register in self:
            previous = register.previous_year_id
            if previous:
                register.opening_deferred_tax = previous.closing_deferred_tax

    @api.depends('cumulative_difference', 'deferred_tax_rate', 'opening_deferred_tax')
    def _compute_deferred_tax(self):
        for register in self:
            closing = register.currency_id.round(register.cumulative_difference * register.deferred_tax_rate / 100.0)
            register.closing_deferred_tax = closing
            register.deferred_tax_movement = closing - register.opening_deferred_tax

    @api.depends('line_ids.opening_wdv', 'line_ids.disallowed_in', 'opening_deferred_tax')
    def _compute_opening_outdated(self):
        for register in self:
            previous = register.previous_year_id
            outdated = False
            if previous and register.state == 'draft' and register.line_ids:
                currency = register.currency_id
                for line in register.line_ids.filtered('previous_line_id'):
                    before = line.previous_line_id
                    if currency.compare_amounts(line.opening_wdv, before.closing_wdv) \
                            or currency.compare_amounts(line.disallowed_in, before.disallowed_out):
                        outdated = True
                if currency.compare_amounts(register.opening_deferred_tax, previous.closing_deferred_tax):
                    outdated = True
            register.opening_outdated = outdated

    @api.depends('line_ids.has_partial_disposal')
    def _compute_partial_disposal_count(self):
        for register in self:
            register.partial_disposal_count = len(register.line_ids.filtered('has_partial_disposal'))

    @api.constrains('year')
    def _check_year(self):
        for register in self:
            if not 1990 <= register.year <= 2200:
                raise ValidationError(self.env._('Enter the tax year as a calendar year, e.g. 2027.'))

    def write(self, vals):
        if any(register.state == 'locked' for register in self) and set(vals) - UNLOCKED_FIELDS \
                and not self.env.context.get('om_pk_asset_year_unlock'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if any(register.state == 'locked' for register in self):
            raise UserError(self.env._('A locked tax year cannot be deleted.'))

    # -------------------------------------------------------------------------
    # COMPUTATION
    # -------------------------------------------------------------------------

    def _check_draft(self):
        for register in self:
            if register.state == 'locked':
                raise UserError(self.env._('%s is locked: reset it to draft first.', register.name))

    def action_compute(self):
        for register in self:
            register._check_draft()
            if register.deferred_tax_move_id and register.deferred_tax_move_id.state != 'cancel':
                raise UserError(self.env._(
                    'Delete or cancel the deferred tax entry %(entry)s before computing %(register)s again: its amount '
                    'comes from the figures of the year.',
                    entry=register.deferred_tax_move_id.display_name, register=register.name))
            register._compute_register()
        return True

    def _get_assets(self):
        """ Assets of the company in the tax register of the year: confirmed, with a class, not excluded, put to
        use by the end of the year and not disposed of before it. """
        self.ensure_one()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id),
            ('om_pk_class_id', '!=', False),
            ('om_pk_excluded', '=', False),
            ('state', 'in', ('open', 'paused', 'close')),
        ])
        return assets.filtered(lambda asset: (asset.om_pk_put_to_use_date or asset.date) <= self.date_to and not (
            asset.state == 'close' and asset.disposal_date and asset.disposal_date < self.date_from))

    def _to_company_currency(self, asset, amount, at_date):
        company = self.company_id
        return company.currency_id.round(asset.currency_id._convert(amount, company.currency_id, company, at_date))

    @api.model
    def _get_consideration(self, move, asset):
        """ Consideration received for an asset disposed of with `move` (disposal or sale entry), in company
        currency: the sale price taken out of the income accounts of the customer invoice. """
        company = asset.company_id
        excluded = (asset.category_id.account_asset_id | asset.category_id.account_depreciation_id
                    | company.asset_gain_account_id | company.asset_loss_account_id)
        return company.currency_id.round(sum(
            move.line_ids.filtered(lambda line: line.account_id not in excluded).mapped('balance')))

    def _get_book_figures(self, asset):
        """ Book figures of an asset: (depreciation of the year, book value at year end), from the posted entries of
        its depreciation board, in company currency. """
        self.ensure_one()
        posted = asset._get_board_moves().filtered(lambda m: m.state == 'posted')
        depreciation = sum(
            self._to_company_currency(asset, move.asset_depreciation_amount, move.date)
            for move in posted.filtered(lambda m: m.asset_entry_type == 'depreciation'
                                        and self.date_from <= m.date <= self.date_to))
        if asset.date > self.date_to or (
                asset.state == 'close' and asset.disposal_date and asset.disposal_date <= self.date_to):
            return depreciation, 0.0
        partials = asset.depreciation_move_ids.filtered(
            lambda m: m.asset_entry_type == 'partial_disposal' and m.state != 'cancel')
        value = asset.value + sum(partials.mapped('asset_disposed_value'))
        cumulative = asset.opening_depreciation + sum(partials.mapped('asset_disposed_opening'))
        cumulative_company = self._to_company_currency(asset, cumulative, asset.date)
        for move in posted.filtered(lambda m: m.date <= self.date_to):
            cumulative_company += self._to_company_currency(asset, move.asset_depreciation_amount, move.date)
            if move.asset_entry_type == 'partial_disposal':
                value -= move.asset_disposed_value
                cumulative_company -= self._to_company_currency(asset, move.asset_disposed_opening, asset.date)
        return depreciation, self._to_company_currency(asset, value, asset.date) - cumulative_company

    def _get_asset_line_values(self, asset):
        """ Values of the register line of an asset, read from the asset. """
        self.ensure_one()
        asset_class = asset.om_pk_class_id
        partials = asset.depreciation_move_ids.filtered(
            lambda m: m.asset_entry_type == 'partial_disposal' and m.state != 'cancel')
        cost = asset.value + sum(partials.mapped('asset_disposed_value'))
        disposed = bool(asset.state == 'close' and asset.disposal_date
                        and self.date_from <= asset.disposal_date <= self.date_to)
        consideration = 0.0
        if disposed and asset.disposal_move_id and asset.disposal_move_id.state != 'cancel':
            consideration = self._get_consideration(asset.disposal_move_id, asset)
        book_depreciation, book_value = self._get_book_figures(asset)
        return {
            'asset_id': asset.id,
            'name': asset.name,
            'class_id': asset_class.id,
            'method': asset_class.method,
            'rate': asset_class.rate,
            'cost_cap': asset_class.cost_cap,
            'immovable': asset_class.immovable,
            'put_to_use_date': asset.om_pk_put_to_use_date or asset.date,
            'actual_cost': self._to_company_currency(asset, cost, asset.date),
            'allowance_type': asset.om_pk_allowance_type or 'none',
            'business_use': asset.om_pk_business_use,
            'useful_life': asset.om_pk_useful_life,
            'disposed': disposed,
            'disposal_date': asset.disposal_date if disposed else False,
            'actual_consideration': consideration,
            'has_partial_disposal': bool(partials.filtered(
                lambda m: m.state == 'posted' and self.date_from <= m.date <= self.date_to)),
            'book_depreciation': book_depreciation,
            'book_value': book_value,
            'is_manual': False,
        }

    def _compute_register(self):
        self.ensure_one()
        previous = self.previous_year_id
        if not self.is_first_year and not previous:
            raise UserError(self.env._('Create the register of the tax year before %s first.', self.name))
        if previous and not previous.computed_on:
            raise UserError(self.env._('Compute %(previous)s first: its closing values open %(register)s.',
                                       previous=previous.name, register=self.name))
        Line = self.env['om.l10n.pk.asset.year.line']
        assets = self._get_assets()
        # lines of assets no longer in the register of the year
        self.line_ids.filtered(lambda line: not line.is_manual and line.asset_id not in assets).unlink()
        existing = {line.asset_id: line for line in self.line_ids if line.asset_id}
        previous_lines = previous.line_ids if previous else Line
        previous_by_asset = {line.asset_id: line for line in previous_lines if line.asset_id}

        to_create = []
        for asset in assets:
            values = self._get_asset_line_values(asset)
            before = previous_by_asset.get(asset)
            if before:
                values.update(opening_wdv=before.closing_wdv, disallowed_in=before.disallowed_out,
                              previous_line_id=before.id)
            else:
                values.update(previous_line_id=False)
            if asset in existing:
                existing[asset].write(values)
            else:
                to_create.append({**values, 'year_id': self.id})

        # manual lines (assets outside the asset register) carried from the previous year
        carried = self.line_ids.previous_line_id
        for before in previous_lines.filtered(lambda line: line.is_manual and not line.disposed
                                              and line not in carried and not line._is_closed()):
            to_create.append({**before._get_carry_values(), 'year_id': self.id})
        for line in self.line_ids.filtered(lambda line: line.is_manual and line.previous_line_id):
            line.write({'opening_wdv': line.previous_line_id.closing_wdv,
                        'disallowed_in': line.previous_line_id.disallowed_out})
        if to_create:
            Line.create(to_create)
        # rates of the classes as they are now
        for line in self.line_ids.filtered('is_manual'):
            line.write({'method': line.class_id.method, 'rate': line.class_id.rate,
                        'cost_cap': line.class_id.cost_cap, 'immovable': line.class_id.immovable})
        if previous:
            self.opening_deferred_tax = previous.closing_deferred_tax
        self.computed_on = fields.Datetime.now()
        self.message_post(body=self.env._('Register computed from the assets.'))

    def action_open_schedule(self):
        """ Lines of the year grouped by class. """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Schedule by Class, %s', self.name),
            'res_model': 'om.l10n.pk.asset.year.line',
            'view_mode': 'list,pivot',
            'views': [(self.env.ref('om_l10n_pk_asset.view_om_l10n_pk_asset_year_line_list').id, 'list'),
                      (False, 'pivot')],
            'domain': [('year_id', '=', self.id)],
            'context': {'group_by': ['class_id']},
        }

    def action_open_partial_disposals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Assets Partly Disposed Of'),
            'res_model': 'account.asset.asset',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.line_ids.filtered('has_partial_disposal').asset_id.ids)],
        }

    # -------------------------------------------------------------------------
    # LOCK
    # -------------------------------------------------------------------------

    def action_lock(self):
        for register in self:
            register._check_draft()
            if not register.computed_on:
                raise UserError(self.env._('Compute %s before locking it.', register.name))
            previous = register.previous_year_id
            if previous and previous.state != 'locked':
                raise UserError(self.env._('Lock %s first.', previous.name))
            if register.opening_outdated:
                raise UserError(self.env._(
                    'The opening values of %(register)s no longer match the closing values of %(previous)s: compute '
                    'it again before locking it.', register=register.name, previous=previous.name))
            register.state = 'locked'
        return True

    def action_reset_to_draft(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._('Only an accounting administrator can reset a locked tax year.'))
        for register in self:
            later = self.search([('company_id', '=', register.company_id.id), ('year', '>', register.year),
                                 ('state', '=', 'locked')], limit=1)
            if later:
                raise UserError(self.env._('Reset %s to draft first.', later.name))
            register.state = 'draft'
        return True

    # -------------------------------------------------------------------------
    # DEFERRED TAX
    # -------------------------------------------------------------------------

    def _get_deferred_tax_line_values(self):
        """ Lines of the deferred tax entry: the opening position is reversed on its account, the closing
        position is booked on its account, and the profit and loss account takes the movement. """
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        liability_account = company.om_pk_deferred_tax_liability_account_id
        asset_account = company.om_pk_deferred_tax_asset_account_id or liability_account
        expense_account = company.om_pk_deferred_tax_expense_account_id
        if not (liability_account and expense_account):
            raise UserError(self.env._(
                'Set the deferred tax liability and expense accounts in the Accounting settings.'))
        balances = defaultdict(float)

        def position(amount, sign):
            # liability positive (credit), asset negative (debit)
            if amount > 0:
                balances[liability_account] -= sign * amount
            elif amount < 0:
                balances[asset_account] -= sign * amount

        position(self.opening_deferred_tax, -1)
        position(self.closing_deferred_tax, 1)
        balances[expense_account] += self.deferred_tax_movement
        label = self.env._('Deferred tax on depreciation, %s', self.name)
        return [{'name': label, 'account_id': account.id, 'balance': currency.round(balance)}
                for account, balance in balances.items() if not currency.is_zero(balance)]

    def action_create_deferred_tax_entry(self):
        self.ensure_one()
        if self.deferred_tax_move_id and self.deferred_tax_move_id.state != 'cancel':
            raise UserError(self.env._('%s already has a deferred tax entry.', self.name))
        if not self.computed_on:
            raise UserError(self.env._('Compute %s first.', self.name))
        if self.currency_id.is_zero(self.deferred_tax_movement):
            raise UserError(self.env._('There is no deferred tax movement to book for %s.', self.name))
        journal = self.company_id.om_pk_deferred_tax_journal_id or self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id), ('type', '=', 'general')], limit=1)
        if not journal:
            raise UserError(self.env._('Set the deferred tax journal in the Accounting settings.'))
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'company_id': self.company_id.id,
            'date': self.date_to,
            'ref': self.env._('Deferred tax %s', self.name),
            'line_ids': [Command.create(values) for values in self._get_deferred_tax_line_values()],
        })
        self.with_context(om_pk_asset_year_unlock=True).deferred_tax_move_id = move
        self.message_post(body=self.env._('Deferred tax entry %s created.', move._get_html_link()))
        return self.action_open_deferred_tax_entry()

    def action_open_deferred_tax_entry(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': self.deferred_tax_move_id.id,
        }


class OmL10nPkAssetYearLine(models.Model):
    _name = 'om.l10n.pk.asset.year.line'
    _description = 'Tax Depreciation of an Asset (Pakistan)'
    _order = 'year_id, class_sequence, put_to_use_date, id'

    year_id = fields.Many2one('om.l10n.pk.asset.year', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='year_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='year_id.currency_id')
    state = fields.Selection(related='year_id.state')
    asset_id = fields.Many2one('account.asset.asset', string='Asset', ondelete='cascade', readonly=True, index=True)
    is_manual = fields.Boolean(string='Manual', default=True, readonly=True,
                               help="Added by hand (an asset outside the asset register): kept when the register is "
                                    "computed again and carried to the next tax year.")
    previous_line_id = fields.Many2one('om.l10n.pk.asset.year.line', string='Previous Year', ondelete='set null',
                                       readonly=True, copy=False, index='btree_not_null')
    name = fields.Char(string='Description', required=True)
    class_id = fields.Many2one('om.l10n.pk.asset.class', string='Class', required=True, ondelete='restrict')
    class_sequence = fields.Integer(related='class_id.sequence', store=True)
    method = fields.Selection(METHODS, compute='_compute_class_values', store=True, readonly=False, precompute=True)
    rate = fields.Float(string='Rate (%)', digits=(16, 2), compute='_compute_class_values', store=True,
                        readonly=False, precompute=True,
                        help="Rate of the class for this year, copied from the class when computed.")
    cost_cap = fields.Float(digits=(16, 2), compute='_compute_class_values', store=True, readonly=False,
                            precompute=True)
    immovable = fields.Boolean(compute='_compute_class_values', store=True, readonly=False, precompute=True)
    put_to_use_date = fields.Date(string='Put to Use On', required=True)
    actual_cost = fields.Monetary(string='Cost', help="Actual cost of the asset (land excluded).")
    allowance_type = fields.Selection(ALLOWANCES, string='Allowance', required=True, default='none')
    business_use = fields.Float(string='Business Use (%)', digits=(16, 2), default=100.0)
    useful_life = fields.Integer(string='Useful Life (Years)',
                                 help="Intangibles: normal useful life in whole years.")
    opening_wdv = fields.Monetary(
        string='Opening WDV',
        help="Written down value at the start of the year: the closing value of the previous register, entered by "
             "hand otherwise (first register, assets acquired before the first register). Not used for an asset "
             "put to use in the year.")
    disallowed_in = fields.Monetary(
        string='Disallowed Brought Forward',
        help="Depreciation not allowed in earlier years because of the business use; added to the written down "
             "value on disposal (section 22(9)).")
    disposed = fields.Boolean(string='Disposed Of')
    disposal_date = fields.Date()
    actual_consideration = fields.Monetary(string='Consideration Received')
    has_partial_disposal = fields.Boolean(
        readonly=True, help="Part of the asset was disposed of in the year: not taken into the tax register "
                            "automatically, adjust by hand.")
    book_depreciation = fields.Monetary(string='Book Depreciation',
                                        help="Depreciation of the year in the books (posted depreciation entries).")
    book_value = fields.Monetary(string='Book Value', help="Book value of the asset at year end.")

    new_in_year = fields.Boolean(compute='_compute_depreciation', store=True, string='Acquired in the Year')
    tax_cost = fields.Monetary(compute='_compute_depreciation', store=True, string='Cost for Tax',
                               help="Cost after the cost cap of the class.")
    allowance_rate = fields.Float(compute='_compute_depreciation', store=True, digits=(16, 2),
                                  string='Allowance Rate (%)')
    days_used = fields.Integer(compute='_compute_depreciation', store=True,
                               help="Intangibles: days used in the tax year.")
    consideration = fields.Monetary(compute='_compute_depreciation', store=True, string='Consideration for Tax',
                                    help="Consideration after sections 22(10) and 22(13)(d).")
    initial_allowance = fields.Monetary(compute='_compute_depreciation', store=True, string='Allowance Amount')
    start_wdv = fields.Monetary(compute='_compute_depreciation', store=True, string='WDV for the Year',
                                help="Written down value the rate applies to: the opening value, or the cost less "
                                     "the allowance for an asset acquired in the year.")
    depreciation_full = fields.Monetary(compute='_compute_depreciation', store=True,
                                        string='Depreciation (Whole Use)')
    depreciation = fields.Monetary(compute='_compute_depreciation', store=True, string='Depreciation Allowed')
    disallowed = fields.Monetary(compute='_compute_depreciation', store=True, string='Not Allowed (Private Use)')
    disallowed_out = fields.Monetary(compute='_compute_depreciation', store=True,
                                     string='Disallowed Carried Forward')
    disposal_wdv = fields.Monetary(compute='_compute_depreciation', store=True, string='WDV at Disposal')
    gain = fields.Monetary(compute='_compute_depreciation', store=True, string='Gain on Disposal')
    loss = fields.Monetary(compute='_compute_depreciation', store=True, string='Loss on Disposal')
    closing_wdv = fields.Monetary(compute='_compute_depreciation', store=True, string='Closing WDV')
    total_deduction = fields.Monetary(compute='_compute_depreciation', store=True, string='Tax Deduction',
                                      help="Allowance plus depreciation allowed, plus the loss minus the gain.")

    difference = fields.Monetary(compute='_compute_difference', string='Book minus Tax',
                                 help="Book value minus tax written down value at year end.")
    timing_difference = fields.Monetary(compute='_compute_difference', string='Timing Difference',
                                        help="Tax allowance and depreciation minus book depreciation of the year.")
    deferred_tax = fields.Monetary(compute='_compute_difference', string='Deferred Tax',
                                   help="Difference times the deferred tax rate: liability positive, asset negative.")

    _asset_uniq = models.Constraint('UNIQUE(year_id, asset_id)', 'An asset appears once in a tax year.')
    _business_use_range = models.Constraint('CHECK(business_use >= 0 AND business_use <= 100)',
                                            'The business use must be between 0 and 100%.')

    @api.depends('class_id')
    def _compute_class_values(self):
        for line in self:
            line.method = line.class_id.method
            line.rate = line.class_id.rate
            line.cost_cap = line.class_id.cost_cap
            line.immovable = line.class_id.immovable

    @api.depends('method', 'rate', 'cost_cap', 'immovable', 'put_to_use_date', 'actual_cost', 'allowance_type',
                 'business_use', 'useful_life', 'opening_wdv', 'disallowed_in', 'disposed', 'actual_consideration',
                 'year_id.date_from', 'year_id.date_to', 'year_id.initial_allowance_rate',
                 'year_id.first_year_allowance_rate')
    def _compute_depreciation(self):
        for line in self:
            register = line.year_id
            currency = line.currency_id or register.company_id.currency_id
            date_from, date_to = register.date_from, register.date_to
            new_in_year = bool(line.put_to_use_date and date_from and date_from <= line.put_to_use_date <= date_to)
            tax_cost = min(line.actual_cost, line.cost_cap) if line.cost_cap else line.actual_cost
            allowance_rate = {
                'initial': register.initial_allowance_rate,
                'first_year': register.first_year_allowance_rate,
            }.get(line.allowance_type, 0.0) if line.method == 'wdv' else 0.0
            days_in_year = (date_to - date_from).days + 1 if date_from and date_to else 0
            days_used = days_in_year
            if new_in_year:
                days_used = (date_to - line.put_to_use_date).days + 1
            consideration = currency.round(tax_consideration(
                line.actual_consideration, line.actual_cost, line.cost_cap, line.immovable)) if line.disposed else 0.0
            result = compute_asset(
                line.method or 'wdv', line.rate, tax_cost, line.opening_wdv, new_in_year,
                allowance_rate=allowance_rate,
                business_use=line.business_use,
                days_used=days_used,
                days_in_year=days_in_year,
                useful_life=line.useful_life,
                disposed=line.disposed,
                consideration=consideration,
                disallowed_in=line.disallowed_in,
                rounding=currency.round,
            )
            line.update({
                'new_in_year': new_in_year,
                'tax_cost': tax_cost,
                'allowance_rate': allowance_rate if new_in_year else 0.0,
                'days_used': days_used if line.method == 'intangible' else 0,
                'consideration': consideration,
                'initial_allowance': result['initial_allowance'],
                'start_wdv': result['start_wdv'],
                'depreciation_full': result['depreciation_full'],
                'depreciation': result['depreciation'],
                'disallowed': result['disallowed'],
                'disallowed_out': result['disallowed_out'],
                'disposal_wdv': result['disposal_wdv'],
                'gain': result['gain'],
                'loss': result['loss'],
                'closing_wdv': result['closing_wdv'],
                'total_deduction': currency.round(
                    result['initial_allowance'] + result['depreciation'] + result['loss'] - result['gain']),
            })

    @api.depends('book_value', 'closing_wdv', 'book_depreciation', 'initial_allowance', 'depreciation',
                 'year_id.deferred_tax_rate')
    def _compute_difference(self):
        for line in self:
            line.difference = line.book_value - line.closing_wdv
            line.timing_difference = line.initial_allowance + line.depreciation - line.book_depreciation
            line.deferred_tax = line.currency_id.round(line.difference * line.year_id.deferred_tax_rate / 100.0)

    @api.constrains('disposal_date', 'disposed', 'put_to_use_date', 'year_id')
    def _check_dates(self):
        for line in self:
            register = line.year_id
            if line.put_to_use_date > register.date_to:
                raise ValidationError(self.env._('"%(line)s" is put to use after the end of %(year)s.',
                                                 line=line.name, year=register.name))
            if line.disposed and line.disposal_date \
                    and not register.date_from <= line.disposal_date <= register.date_to:
                raise ValidationError(self.env._('The disposal date of "%(line)s" must be in %(year)s.',
                                                 line=line.name, year=register.name))

    def _is_closed(self):
        """ Nothing left to deduct and nothing to carry. """
        self.ensure_one()
        currency = self.currency_id
        return currency.is_zero(self.closing_wdv) and currency.is_zero(self.disallowed_out)

    def _get_carry_values(self):
        """ Values of the line opening the next tax year for a manual line. """
        self.ensure_one()
        return {
            'is_manual': True,
            'previous_line_id': self.id,
            'name': self.name,
            'class_id': self.class_id.id,
            'put_to_use_date': self.put_to_use_date,
            'actual_cost': self.actual_cost,
            'allowance_type': self.allowance_type,
            'business_use': self.business_use,
            'useful_life': self.useful_life,
            'opening_wdv': self.closing_wdv,
            'disallowed_in': self.disallowed_out,
        }

    def write(self, vals):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if lines.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))
        return lines

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))

from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.om_account_asset.models.account_asset import _add_month_fraction, _month_fraction

from .account_asset_category import FISCAL_METHOD_HELP, FISCAL_METHODS, _check_fiscal_plan, _degressive_coefficient

# fields changing the fiscal plan of an asset
FISCAL_FIELDS = {
    'derogatory', 'fiscal_method', 'fiscal_duration', 'fiscal_coefficient', 'fiscal_start_date', 'fiscal_value',
    'derogatory_opening_balance',
}


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    derogatory = fields.Boolean(
        string='Derogatory Depreciation', tracking=True, copy=True,
        help="Compare the accounting depreciation with a fiscal plan every fiscal year and book the fiscal "
             "depreciation above it as derogatory depreciation (amortissement dérogatoire).")
    fiscal_method = fields.Selection(
        FISCAL_METHODS, default='linear', tracking=True, help=FISCAL_METHOD_HELP)
    fiscal_duration = fields.Integer(default=5, tracking=True,
                                     help="Duration of the fiscal depreciation, in years.")
    fiscal_coefficient = fields.Float(
        string='Degressive Coefficient', digits=(16, 2), tracking=True,
        compute='_compute_fiscal_coefficient', store=True, readonly=False,
        help="1.25 for 3 or 4 years, 1.75 for 5 or 6 years, 2.25 above 6 years (French tax code, art. 39 A).")
    fiscal_rate = fields.Float(string='Fiscal Rate (%)', digits=(16, 2), compute='_compute_fiscal_rate')
    fiscal_start_date = fields.Date(
        tracking=True,
        compute='_compute_fiscal_start_date', store=True, readonly=False,
        help="Start date of the fiscal plan: the service date for linear depreciation, normally the acquisition or "
             "completion date for degressive depreciation, which starts on the first day of that month.")
    fiscal_value = fields.Monetary(
        string='Fiscal Base', tracking=True,
        compute='_compute_fiscal_value', store=True, readonly=False,
        help="Value depreciated by the fiscal plan, the gross value by default.")
    derogatory_opening_balance = fields.Monetary(
        string='Derogatory Balance at Import', tracking=True,
        help="Derogatory depreciation already booked before the asset was recorded in Odoo, e.g. in a previous "
             "software: no journal entry is created for it and the fiscal years before the first depreciation entry "
             "in Odoo are left out.")
    derogatory_account_id = fields.Many2one(related='category_id.derogatory_account_id')
    derogatory_expense_account_id = fields.Many2one(related='category_id.derogatory_expense_account_id')
    derogatory_income_account_id = fields.Many2one(related='category_id.derogatory_income_account_id')
    derogatory_line_ids = fields.One2many(
        'account.asset.derogatory.line', 'asset_id', string='Fiscal Plan', readonly=True)
    derogatory_move_ids = fields.One2many(
        'account.move', 'derogatory_asset_id', string='Derogatory Entries', readonly=True)
    derogatory_balance = fields.Monetary(
        compute='_compute_derogatory_balance',
        help="Derogatory depreciation in the books for this asset: the balance at import plus the posted entries.")
    derogatory_entry_count = fields.Integer(compute='_compute_derogatory_balance')
    tax_ceiling = fields.Monetary(
        string='Tax Deduction Ceiling', tracking=True, copy=True,
        help="Part of the gross value whose depreciation is deductible for tax, e.g. the ceiling of a passenger "
             "vehicle (CGI art. 39-4). Each year the depreciation of the share above it, depreciation x (1 - "
             "ceiling / gross value), is added back to the taxable result (Non-Deductible Depreciation report). "
             "Nothing is booked. 0 for no ceiling.")

    @api.depends('fiscal_method', 'fiscal_duration')
    def _compute_fiscal_coefficient(self):
        for asset in self:
            asset.fiscal_coefficient = _degressive_coefficient(asset.fiscal_duration) \
                if asset.fiscal_method == 'degressive' else 0.0

    @api.depends('fiscal_method', 'fiscal_duration', 'fiscal_coefficient')
    def _compute_fiscal_rate(self):
        for asset in self:
            rate = 100.0 / asset.fiscal_duration if asset.fiscal_duration > 0 else 0.0
            asset.fiscal_rate = rate * asset.fiscal_coefficient if asset.fiscal_method == 'degressive' else rate

    @api.depends('date')
    def _compute_fiscal_start_date(self):
        for asset in self:
            asset.fiscal_start_date = asset.date

    @api.depends('value')
    def _compute_fiscal_value(self):
        for asset in self:
            asset.fiscal_value = asset.value

    @api.depends('derogatory_opening_balance', 'derogatory_move_ids.state', 'derogatory_move_ids.derogatory_amount')
    def _compute_derogatory_balance(self):
        for asset in self:
            posted = asset.derogatory_move_ids.filtered(lambda m: m.state == 'posted')
            asset.derogatory_balance = asset.derogatory_opening_balance + sum(posted.mapped('derogatory_amount'))
            asset.derogatory_entry_count = len(asset.derogatory_move_ids.filtered(lambda m: m.state != 'cancel'))

    @api.constrains('derogatory', 'method', 'category_id', 'currency_id', 'company_id',
                    'value', 'fiscal_value', 'fiscal_method', 'fiscal_duration',
                    'fiscal_coefficient', 'fiscal_start_date')
    def _check_derogatory(self):
        for asset in self.filtered('derogatory'):
            if asset.method == 'none':
                raise ValidationError(self.env._(
                    'Non-depreciable assets cannot have derogatory depreciation.'))
            if asset.type != 'purchase':
                raise ValidationError(self.env._(
                    'Only assets can have a derogatory depreciation, not deferred revenues.'))
            if asset.currency_id != asset.company_id.currency_id:
                raise ValidationError(self.env._(
                    'The derogatory depreciation of "%s" is booked in the currency of the company: give the asset '
                    'the currency of the company or untick Derogatory Depreciation.', asset.name))
            currency = asset.currency_id
            if currency.compare_amounts(asset.value, 0.0) <= 0 \
                    or currency.compare_amounts(asset.fiscal_value, 0.0) <= 0:
                raise ValidationError(self.env._('The gross value and the fiscal base of "%s" must be positive for a '
                                        'derogatory depreciation.', asset.name))
            if not asset.fiscal_start_date:
                raise ValidationError(self.env._('Set the fiscal start date of "%s".', asset.name))
            _check_fiscal_plan(asset, asset.name)

    @api.constrains('tax_ceiling', 'value', 'currency_id', 'company_id')
    def _check_tax_ceiling(self):
        for asset in self.filtered('tax_ceiling'):
            if asset.currency_id.compare_amounts(asset.tax_ceiling, 0.0) < 0:
                raise ValidationError(self.env._('The tax deduction ceiling of "%s" cannot be negative.', asset.name))
            if asset.currency_id != asset.company_id.currency_id:
                raise ValidationError(self.env._(
                    'The tax deduction ceiling of "%s" is in the currency of the company: give the asset the '
                    'currency of the company or remove the ceiling.', asset.name))

    def _get_tax_addback_rows(self, date_from, date_to):
        """ The depreciation above the tax deduction ceiling, fiscal year by fiscal year from the one containing
        `date_from` to the one containing `date_to`: the posted depreciation entries of each year, split in
        proportion to the ceiling over the gross value.

        :return: list of dicts: asset_id, date_from, date_to (the fiscal year), depreciation, deductible, addback
        """
        rows = []
        for asset in self.filtered(lambda a: a.tax_ceiling and a.type == 'purchase'):
            currency = asset.company_id.currency_id
            if currency.compare_amounts(asset.value, 0.0) <= 0:
                continue
            share = min(asset.tax_ceiling, asset.value) / asset.value
            moves = asset.depreciation_move_ids.filtered(
                lambda m: m.state == 'posted' and m.asset_entry_type == 'depreciation')
            for year_start, year_end in asset._get_fiscal_years(date_from, date_to):
                depreciation = currency.round(sum(
                    moves.filtered(lambda m, start=year_start, end=year_end: start <= m.date <= end)
                    .mapped('asset_depreciation_amount')))
                if currency.is_zero(depreciation):
                    continue
                deductible = currency.round(depreciation * share)
                rows.append({
                    'asset_id': asset.id,
                    'date_from': year_start,
                    'date_to': year_end,
                    'depreciation': depreciation,
                    'deductible': deductible,
                    'addback': currency.round(depreciation - deductible),
                })
        return rows

    @api.constrains('derogatory')
    def _check_derogatory_untick(self):
        for asset in self.filtered(lambda a: not a.derogatory):
            if asset.derogatory_move_ids.filtered(lambda m: m.state == 'posted'):
                raise ValidationError(self.env._(
                    '"%s" has posted derogatory depreciation entries: Derogatory Depreciation cannot be unticked.',
                    asset.name))

    # -------------------------------------------------------------------------
    # FISCAL PLAN
    # -------------------------------------------------------------------------

    def _get_fiscal_years(self, date_from, date_to):
        """ :return: list of (first day, last day) of the fiscal years of the company from the one containing
        `date_from` to the one containing `date_to` """
        self.ensure_one()
        years = []
        day = date_from
        while len(years) < 1000:
            dates = self.company_id.compute_fiscalyear_dates(day)
            years.append((dates['date_from'], dates['date_to']))
            if dates['date_to'] >= date_to:
                break
            day = dates['date_to'] + timedelta(days=1)
        return years

    def _get_fiscal_plan(self):
        """ The fiscal depreciation per fiscal year, in the currency of the company.

        :return: list of (first day, last day, depreciation) of the fiscal years, until the fiscal base is
                 depreciated
        """
        self.ensure_one()
        currency = self.company_id.currency_id
        base = self.fiscal_value
        years = self.fiscal_duration
        start = self.fiscal_start_date
        if not self.derogatory or years < 1 or not start or currency.compare_amounts(base, 0.0) <= 0:
            return []
        plan = []
        if self.fiscal_method == 'linear':
            # prorata temporis from the service date, each month weighing the same, as the accounting board
            life_start = start - timedelta(days=1)
            total_months = years * 12
            life_end = _add_month_fraction(life_start, total_months)
            booked = 0.0
            for year_start, year_end in self._get_fiscal_years(start, life_end):
                elapsed = min(max(_month_fraction(life_start, min(year_end, life_end)), 0.0), total_months)
                cumulative = currency.round(base * elapsed / total_months) if year_end < life_end else base
                plan.append((year_start, year_end, currency.round(cumulative - booked)))
                booked = cumulative
            return plan
        # degressive (CGI art. 39 A): from the first day of the month of the start, the linear rate times the
        # coefficient applies to the value left at the start of each fiscal year; the first year depreciates for its
        # months only and counts as a year; linear on the value left once that gives more
        rate = self.fiscal_coefficient / years
        month_start = start.replace(day=1)
        value_left = base
        index = 0
        day = month_start
        while not currency.is_zero(value_left) and index < 1000:
            year_start, year_end = self._get_fiscal_years(day, day)[0]
            months = max(_month_fraction(max(month_start, year_start) - timedelta(days=1), year_end), 0.0)
            remaining_years = years - index
            if remaining_years <= 1:
                amount = value_left
            else:
                degressive = value_left * rate * months / 12.0
                linear = value_left / remaining_years * min(months / 12.0, 1.0)
                amount = min(max(degressive, linear), value_left)
            amount = currency.round(amount)
            plan.append((year_start, year_end, amount))
            value_left = currency.round(value_left - amount)
            index += 1
            day = year_end + timedelta(days=1)
        return plan

    def _get_accounting_schedule(self):
        """ The accounting depreciation of the board: list of (date, amount), from the entries of the board, or
        computed as the board would be for a draft asset without one. """
        self.ensure_one()
        moves = self._get_board_moves().filtered(lambda m: m.state != 'cancel')
        if moves or self.state != 'draft':
            return sorted((self._get_board_move_period_end(move), move.asset_depreciation_amount) for move in moves)
        residual = self.value - self.salvage_value
        values = self._compute_board_values(residual, self._get_board_cursor(moves), self.opening_depreciation)
        return [(period_end, amount) for dummy, period_end, amount in values]

    def _get_board_move_period_end(self, move):
        """ Last day depreciated by an entry of the board: its date, or the end of its period when posting moved
        it after a lock date. """
        if not move.asset_period_start or move.asset_entry_type != 'depreciation' or move.reversed_entry_id:
            return move.date
        return min(move.date, self._get_period_end_after(move.asset_period_start))

    def _is_fiscal_plan_accounting_plan(self):
        """ A linear fiscal plan over the accounting duration of a linear asset, from the same day and on the same
        base, is the accounting plan itself: there is no derogatory depreciation, whatever the rounding. """
        self.ensure_one()
        currency = self.company_id.currency_id
        return (self.fiscal_method == 'linear' and self.method == 'linear' and self.prorata
                and not self.paused_months and not self.opening_depreciation
                and self.fiscal_start_date == self._get_lifetime_start() + timedelta(days=1)
                and currency.compare_amounts(self.fiscal_value, self.value - self.salvage_value) == 0
                and abs(self._get_lifetime_months() - self.fiscal_duration * 12) < 1e-6)

    def _compute_derogatory_rows(self, running, after=None):
        """ The fiscal plan by fiscal year compared with the accounting depreciation.

        Every fiscal year, the derogatory depreciation in the books is brought to the fiscal depreciation minus the
        accounting depreciation since the start, or to zero once the accounting depreciation is the larger.

        :param running: derogatory depreciation in the books before the first year returned
        :param after: leave out the years ending on or before this date (already booked)
        :return: list of values of account.asset.derogatory.line
        """
        self.ensure_one()
        currency = self.company_id.currency_id
        plan = self._get_fiscal_plan()
        schedule = self._get_accounting_schedule()
        same_plan = self._is_fiscal_plan_accounting_plan()
        imported = self.opening_depreciation or self.derogatory_opening_balance
        if imported:
            # the years before the first depreciation in Odoo were booked in the previous software
            first_day = schedule[0][0] if schedule else fields.Date.context_today(self)
        else:
            first_day = min(self.fiscal_start_date, schedule[0][0]) if schedule else self.fiscal_start_date
        last_day = max([first_day] + ([plan[-1][1]] if plan else []) + ([schedule[-1][0]] if schedule else []))
        rows = []
        fiscal_before, accounting_before = 0.0, self.opening_depreciation
        years = self._get_fiscal_years(first_day, last_day)
        if imported:
            fiscal_before = currency.round(sum(
                amount for dummy, day, amount in plan if day < years[0][0]))
        for year_start, year_end in years:
            accounting = currency.round(self.opening_depreciation + sum(
                amount for day, amount in schedule if day <= year_end))
            fiscal = accounting if same_plan else currency.round(sum(
                amount for dummy, day, amount in plan if day <= year_end))
            target = max(currency.round(fiscal - accounting), 0.0)
            if not after or year_end > after:
                amount = currency.round(target - running)
                running = target
                rows.append({
                    'asset_id': self.id,
                    'date_from': year_start,
                    'date': year_end,
                    'fiscal_amount': currency.round(fiscal - fiscal_before),
                    'fiscal_cumulative': fiscal,
                    'accounting_amount': currency.round(accounting - accounting_before),
                    'accounting_cumulative': accounting,
                    'derogatory_balance': target,
                    'amount': amount,
                })
            fiscal_before, accounting_before = fiscal, accounting
        return rows

    def _prepare_derogatory_move_vals(self, amount, move_date, label=None):
        """ Entry bringing the derogatory depreciation up (allowance, `amount` > 0) or down (reversal). """
        self.ensure_one()
        category = self.category_id
        currency = self.company_id.currency_id
        if not (category.derogatory_account_id and category.derogatory_expense_account_id
                and category.derogatory_income_account_id):
            raise UserError(self.env._(
                'Set the derogatory depreciation accounts of the depreciation model "%s".', category.name))
        if amount > 0:
            label = label or self.env._('%s: Derogatory Depreciation', self.name)
            debit, credit = category.derogatory_expense_account_id, category.derogatory_account_id
        else:
            label = label or self.env._('%s: Derogatory Depreciation Reversal', self.name)
            debit, credit = category.derogatory_account_id, category.derogatory_income_account_id
        amount = currency.round(abs(amount))
        return {
            'ref': label,
            'date': move_date,
            'journal_id': self.journal_id.id,
            'move_type': 'entry',
            'derogatory_asset_id': self.id,
            'derogatory_amount': amount if debit == category.derogatory_expense_account_id else -amount,
            'line_ids': [
                Command.create({'name': label, 'account_id': debit.id, 'balance': amount}),
                Command.create({'name': label, 'account_id': credit.id, 'balance': -amount}),
            ],
        }

    def _get_derogatory_drafts(self):
        return self.derogatory_move_ids.filtered(lambda m: m.state == 'draft' and m != self.disposal_move_id)

    def _sync_derogatory(self):
        """ Compute again the fiscal plan of the years not booked yet and replace the draft derogatory entries.
        The entries of past years are posted now, the others on their date. """
        moves = self.env['account.move']
        if self.env.context.get('om_l10n_fr_defer_derogatory_sync'):
            return moves
        for asset in self:
            if asset.state == 'cancelled' or asset.disposal_date:
                continue
            lines = asset.derogatory_line_ids
            booked_lines = lines.filtered(lambda line: line.move_id.state == 'posted')
            after = max(booked_lines.mapped('date')) if booked_lines else None
            if after:
                booked_lines |= lines.filtered(lambda line: not line.move_id and line.date <= after)
            drafts = asset._get_derogatory_drafts()
            (lines - booked_lines).sudo().unlink()
            drafts.with_context(om_asset_board_update=True).unlink()
            if not asset.derogatory:
                continue
            rows = asset._compute_derogatory_rows(asset.derogatory_balance, after=after)
            # computed lines: whoever may confirm the asset may refresh its fiscal plan
            new_lines = self.env['account.asset.derogatory.line'].sudo().create(rows).sudo(False)
            if asset.state == 'draft':
                continue
            for line in new_lines.filtered(lambda rec: not asset.company_id.currency_id.is_zero(rec.amount)):
                move = self.env['account.move'].create(asset._prepare_derogatory_move_vals(line.amount, line.date))
                line.sudo().move_id = move
                moves |= move
        moves._post(soft=True)
        return moves

    def action_compute_fiscal_plan(self):
        self._sync_derogatory()
        return True

    def action_view_derogatory_entries(self):
        self.ensure_one()
        return {
            'name': self.env._('Derogatory Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')],
            'domain': [('id', 'in', self.derogatory_move_ids.ids)],
            'context': {'create': False},
        }

    # -------------------------------------------------------------------------
    # HOOKS IN THE LIFE OF THE ASSET
    # -------------------------------------------------------------------------

    def onchange_category_id_values(self, category_id):
        res = super().onchange_category_id_values(category_id)
        if res and category_id:
            category = self.env['account.asset.category'].browse(category_id)
            res['value'].update({
                'derogatory': category.derogatory and category.type == 'purchase',
                'fiscal_method': category.fiscal_method,
                'fiscal_duration': category.fiscal_duration,
                'fiscal_coefficient': category.fiscal_coefficient,
            })
        return res

    def validate(self):
        res = super().validate()
        self.filtered('derogatory')._sync_derogatory()
        return res

    def _recompute_board(self, keep_until=None):
        moves = super()._recompute_board(keep_until=keep_until)
        if self.derogatory:
            self._sync_derogatory()
        return moves

    def _depreciate_until(self, operation_date):
        res = super()._depreciate_until(operation_date)
        if self.derogatory:
            self._sync_derogatory()
        return res

    def _reschedule_reversed_depreciation(self, reversed_move):
        res = super()._reschedule_reversed_depreciation(reversed_move)
        if self.derogatory:
            self._sync_derogatory()
        return res

    def activate_depreciation(self, on_date, category, note=None):
        self.ensure_one()
        increases = self.children_ids.filtered(
            lambda a: a.state == 'open' and a.method == 'none')
        assets = self | increases

        # Defer fiscal synchronization until all accounting boards
        # and fiscal start dates have been initialized.
        deferred = self.with_context(
            om_l10n_fr_defer_derogatory_sync=True)
        transfer = super(AccountAssetAsset, deferred).activate_depreciation(
            on_date, category, note=note)

        for asset in assets.filtered('derogatory'):
            asset.with_context(
                om_l10n_fr_defer_derogatory_sync=True
            ).fiscal_start_date = (
                on_date if asset == self else max(on_date, asset.date)
            )

        assets._sync_derogatory()
        return transfer

    def _get_derogatory_booked_at(self, at_date):
        """ Derogatory depreciation in the books once the entries dated on or before `at_date` are posted. """
        self.ensure_one()
        moves = self.derogatory_move_ids.filtered(
            lambda m: m.state == 'posted' or (m.state == 'draft' and m.date <= at_date and m != self.disposal_move_id))
        return self.derogatory_opening_balance + sum(moves.mapped('derogatory_amount'))

    def _get_fiscal_cumulative_at(self, day):
        """ Fiscal depreciation from the start up to the end of `day`, the fiscal year containing it prorated as the
        fiscal plan prorates its first year (linear: from the service date; degressive: by month fraction of the
        year from the first day of the month of service). """
        self.ensure_one()
        currency = self.company_id.currency_id
        plan = self._get_fiscal_plan()
        if not plan or day < plan[0][0]:
            return 0.0
        if self.fiscal_method == 'linear':
            life_start = self.fiscal_start_date - timedelta(days=1)
            total_months = self.fiscal_duration * 12
            elapsed = min(max(_month_fraction(life_start, day), 0.0), total_months)
            return self.fiscal_value if elapsed >= total_months else currency.round(
                self.fiscal_value * elapsed / total_months)
        month_start = self.fiscal_start_date.replace(day=1)
        cumulative = 0.0
        for year_start, year_end, amount in plan:
            if year_end <= day:
                cumulative += amount
                continue
            if year_start <= day:
                first = max(month_start, year_start) - timedelta(days=1)
                months = _month_fraction(first, year_end)
                if months > 0:
                    cumulative += amount * min(max(_month_fraction(first, day), 0.0), months) / months
            break
        return currency.round(cumulative)

    def _get_accounting_cumulative_at(self, day):
        """ Accounting depreciation of the board from the start up to `day`. """
        self.ensure_one()
        return self.company_id.currency_id.round(self.opening_depreciation + sum(
            amount for period_end, amount in self._get_accounting_schedule() if period_end <= day))

    def _get_disposal_derogatory(self, disposal_date):
        """ The derogatory depreciation of the fiscal year of the disposal up to the disposal date, and what is then
        left to reverse.

        :return: dict with booked (in the books before), partial (allowance > 0 or reversal < 0 of the part of the
                 year), left (balance reversed by the disposal) and the values of the part of the year
        """
        self.ensure_one()
        currency = self.company_id.currency_id
        booked = currency.round(self._get_derogatory_booked_at(disposal_date))
        year_start = self._get_fiscal_years(disposal_date, disposal_date)[0][0]
        before = year_start - timedelta(days=1)
        fiscal = self._get_fiscal_cumulative_at(disposal_date)
        accounting = self._get_accounting_cumulative_at(disposal_date)
        if self._is_fiscal_plan_accounting_plan():
            left = 0.0
        else:
            left = max(currency.round(fiscal - accounting), 0.0)
        # the fiscal year of the disposal is booked only when it is not booked yet (disposal before its last day)
        dated_lines = self.derogatory_line_ids.filtered(
            lambda line: line.line_type == 'year' and line.date == disposal_date and line.move_id)
        if dated_lines:
            left = booked
        return {
            'booked': booked,
            'partial': currency.round(left - booked),
            'left': left,
            'date_from': year_start,
            'fiscal_cumulative': fiscal,
            'fiscal_amount': currency.round(fiscal - self._get_fiscal_cumulative_at(before)),
            'accounting_cumulative': accounting,
            'accounting_amount': currency.round(accounting - self._get_accounting_cumulative_at(before)),
        }

    def _get_disposal_balances(self, disposal_date, sale_lines, disposed=None):
        balances, book_value, sale_price = super()._get_disposal_balances(disposal_date, sale_lines, disposed=disposed)
        if self.derogatory and not disposed:
            # the part of the fiscal year up to the disposal is booked first (allowance or reversal), then the
            # derogatory depreciation left is reversed as the asset leaves the books
            currency = self.company_id.currency_id
            values = self._get_disposal_derogatory(disposal_date)
            partial, left = values['partial'], values['left']
            if currency.compare_amounts(partial, 0.0) > 0:
                balances += [(self.derogatory_expense_account_id, partial), (self.derogatory_account_id, -partial)]
            elif currency.compare_amounts(partial, 0.0) < 0:
                balances += [(self.derogatory_account_id, -partial), (self.derogatory_income_account_id, partial)]
            if not currency.is_zero(left):
                balances += [(self.derogatory_account_id, left), (self.derogatory_income_account_id, -left)]
        return balances, book_value, sale_price

    def _dispose(self, disposal_date, sale_lines, note=None):
        if not self.derogatory:
            return super()._dispose(disposal_date, sale_lines, note=note)
        currency = self.company_id.currency_id
        disposal_move = super()._dispose(disposal_date, sale_lines, note=note)
        values = self._get_disposal_derogatory(disposal_date)
        # the years after the disposal are not booked
        later_lines = self.derogatory_line_ids.filtered(
            lambda line: line.date > disposal_date and line.move_id.state != 'posted')
        later_moves = self._get_derogatory_drafts().filtered(lambda m: m.date > disposal_date)
        later_lines.sudo().unlink()
        later_moves.with_context(om_asset_board_update=True).unlink()
        if not disposal_move or (currency.is_zero(values['partial']) and currency.is_zero(values['left'])):
            return disposal_move
        disposal_move.write({'derogatory_asset_id': self.id, 'derogatory_amount': -values['booked']})
        Line = self.env['account.asset.derogatory.line'].sudo()
        if not currency.is_zero(values['partial']):
            Line.create({
                'asset_id': self.id,
                'line_type': 'year',
                'date_from': values['date_from'],
                'date': disposal_date,
                'fiscal_amount': values['fiscal_amount'],
                'fiscal_cumulative': values['fiscal_cumulative'],
                'accounting_amount': values['accounting_amount'],
                'accounting_cumulative': values['accounting_cumulative'],
                'derogatory_balance': values['left'],
                'amount': values['partial'],
                'move_id': disposal_move.id,
            })
        if not currency.is_zero(values['left']):
            Line.create({
                'asset_id': self.id,
                'line_type': 'disposal',
                'date_from': disposal_date,
                'date': disposal_date,
                'derogatory_balance': 0.0,
                'amount': -values['left'],
                'move_id': disposal_move.id,
            })
        return disposal_move

    def _dispose_partially(self, disposal_date, share, sale_lines=None, note=None):
        if self.derogatory:
            raise UserError(self.env._(
                '"%s" has a derogatory depreciation: a partial sale or disposal is not supported for it yet, sell or '
                'dispose of the whole asset.', self.name))
        return super()._dispose_partially(disposal_date, share, sale_lines=sale_lines, note=note)

    def set_to_cancelled(self):
        assets = self | self.children_ids.filtered(lambda a: a.state not in ('draft', 'cancelled'))
        res = super().set_to_cancelled()
        for asset in assets.filtered(lambda a: a.state == 'cancelled'):
            moves = asset.derogatory_move_ids.filtered(
                lambda m: m.state != 'cancel' and not m.reversed_entry_id and not m.reversal_move_ids)
            moves.with_context(om_asset_board_update=True)._unlink_or_reverse()
            asset.derogatory_line_ids.filtered(
                lambda line: not line.move_id or line.move_id.state != 'posted').sudo().unlink()
        return res

    def set_to_draft(self):
        for asset in self:
            if asset.derogatory_move_ids.filtered(lambda m: m.state == 'posted'):
                raise UserError(self.env._(
                    '"%s" has posted derogatory depreciation entries, cancel it instead.', asset.name))
        self.derogatory_move_ids.with_context(om_asset_board_update=True).unlink()
        self.derogatory_line_ids.sudo().unlink()
        return super().set_to_draft()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted_derogatory(self):
        for asset in self:
            if asset.derogatory_move_ids.filtered(lambda m: m.state == 'posted'):
                raise UserError(self.env._('You cannot delete a document that contains posted entries.'))

    def unlink(self):
        self.derogatory_move_ids.with_context(om_asset_board_update=True).unlink()
        return super().unlink()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # a value increase is depreciated by its parent's plan; a refund has no derogatory depreciation
            if vals.get('parent_id') or (vals.get('value') or 0.0) < 0:
                vals['derogatory'] = False
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if FISCAL_FIELDS & set(vals):
            for asset in self:
                if asset.state in ('open', 'paused') or (asset.state == 'draft' and asset.derogatory_line_ids):
                    asset._sync_derogatory()
        return res

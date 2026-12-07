from collections import defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, Command
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from .fiscal_depreciation import compute_schedule, year_figures

# fields of a locked register that may still change
UNLOCKED_FIELDS = {'state', 'deferred_tax_move_id', 'message_main_attachment_id'}


class OmL10nIdAssetYear(models.Model):
    _name = 'om.l10n.id.asset.year'
    _description = 'Indonesian Fiscal Depreciation Register'
    _inherit = ['mail.thread']
    _order = 'company_id, year desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True, string='Tax Year')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(
        required=True, default=lambda self: self._default_year(), tracking=True,
        help="Calendar year in which the tax year (the fiscal year of the company) ends.")
    date_from = fields.Date(compute='_compute_dates', store=True, string='From')
    date_to = fields.Date(compute='_compute_dates', store=True, string='To')
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], default='draft', required=True,
                             tracking=True, copy=False)
    previous_year_id = fields.Many2one('om.l10n.id.asset.year', compute='_compute_previous_year_id')
    deferred_tax_rate = fields.Float(
        string='Deferred Tax Rate (%)', digits=(16, 3), tracking=True,
        default=lambda self: self.env.company.om_id_deferred_tax_rate)
    line_ids = fields.One2many('om.l10n.id.asset.year.line', 'year_id', string='Assets')
    computed_on = fields.Datetime(readonly=True, copy=False)

    cost = fields.Monetary(compute='_compute_totals', string='Fiscal Cost')
    opening_value = fields.Monetary(compute='_compute_totals', string='Fiscal Value at Start')
    depreciation = fields.Monetary(compute='_compute_totals', string='Fiscal Depreciation')
    closing_value = fields.Monetary(compute='_compute_totals', string='Fiscal Value at End')
    fiscal_result = fields.Monetary(compute='_compute_totals', string='Fiscal Gain/Loss on Disposals')
    book_depreciation = fields.Monetary(compute='_compute_totals', string='Book Depreciation')
    book_value = fields.Monetary(compute='_compute_totals', string='Book Value at End')
    book_result = fields.Monetary(compute='_compute_totals', string='Book Gain/Loss on Disposals')
    correction = fields.Monetary(
        compute='_compute_totals', string='Fiscal Correction',
        help="Koreksi fiskal of the year: book depreciation minus fiscal depreciation, plus fiscal gain minus "
             "book gain on disposals. Positive: adds to the taxable income.")
    cumulative_difference = fields.Monetary(
        compute='_compute_totals', string='Cumulative Difference',
        help="Book value minus fiscal value at the end of the year.")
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

    _year_company_uniq = models.Constraint('UNIQUE(company_id, year)',
                                           'There is already a register for this tax year.')

    @api.model
    def _default_year(self):
        today = fields.Date.context_today(self)
        company = self.env.company
        last_month = int(company.fiscalyear_last_month or 12)
        return today.year if today.month <= last_month else today.year + 1

    @api.depends('year', 'company_id.fiscalyear_last_month', 'company_id.fiscalyear_last_day')
    def _compute_dates(self):
        for register in self:
            if not register.year:
                register.date_from = register.date_to = False
                continue
            last_month = int(register.company_id.fiscalyear_last_month or 12)
            last_day = register.company_id.fiscalyear_last_day or 31
            end_of_month = date(register.year, last_month, 1) + relativedelta(day=31)
            register.date_to = end_of_month.replace(day=min(last_day, end_of_month.day))
            register.date_from = register.date_to - relativedelta(years=1) + relativedelta(days=1)

    @api.depends('year', 'company_id.fiscalyear_last_month')
    def _compute_name(self):
        for register in self:
            if not register.year:
                register.name = False
            elif int(register.company_id.fiscalyear_last_month or 12) == 12:
                register.name = self.env._('Tax Year %s', register.year)
            else:
                register.name = self.env._('Tax Year %(start)s/%(end)s', start=register.year - 1, end=register.year)

    @api.depends('year', 'company_id')
    def _compute_previous_year_id(self):
        for register in self:
            register.previous_year_id = self.search([
                ('company_id', '=', register.company_id.id), ('year', '=', register.year - 1),
                ('id', '!=', register._origin.id or 0)], limit=1)

    @api.depends('line_ids.cost', 'line_ids.opening_value', 'line_ids.depreciation', 'line_ids.closing_value',
                 'line_ids.fiscal_result', 'line_ids.book_depreciation', 'line_ids.book_value',
                 'line_ids.book_result')
    def _compute_totals(self):
        for register in self:
            lines = register.line_ids
            for name in ('cost', 'opening_value', 'depreciation', 'closing_value', 'fiscal_result',
                         'book_depreciation', 'book_value', 'book_result'):
                register[name] = sum(lines.mapped(name))
            register.correction = (register.book_depreciation - register.depreciation
                                   + register.fiscal_result - register.book_result)
            register.cumulative_difference = register.book_value - register.closing_value

    @api.depends('year', 'company_id')
    def _compute_opening_deferred_tax(self):
        for register in self:
            if register.previous_year_id:
                register.opening_deferred_tax = register.previous_year_id.closing_deferred_tax

    @api.depends('cumulative_difference', 'deferred_tax_rate', 'opening_deferred_tax')
    def _compute_deferred_tax(self):
        for register in self:
            closing = register._om_round(register.cumulative_difference * register.deferred_tax_rate / 100.0)
            register.closing_deferred_tax = closing
            register.deferred_tax_movement = closing - register.opening_deferred_tax

    @api.constrains('year')
    def _check_year(self):
        for register in self:
            if not 1990 <= register.year <= 2200:
                raise ValidationError(self.env._('Enter the calendar year in which the tax year ends, e.g. 2025.'))

    def write(self, vals):
        if any(register.state == 'locked' for register in self) and set(vals) - UNLOCKED_FIELDS \
                and not self.env.context.get('om_id_asset_year_unlock'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if any(register.state == 'locked' for register in self):
            raise UserError(self.env._('A locked tax year cannot be deleted.'))

    # -------------------------------------------------------------------------
    # COMPUTATION
    # -------------------------------------------------------------------------

    def _om_round(self, amount):
        """ Whole rupiah for a rupiah company (amounts of the tax return), the currency rounding otherwise. """
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        if currency.name == 'IDR':
            return float_round(amount, precision_digits=0, rounding_method='HALF-UP')
        return currency.round(amount)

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
        """ Assets of the company in the fiscal register: confirmed, with a fiscal group, acquired by the end of
        the year and not disposed of before it. """
        self.ensure_one()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id),
            ('om_id_group_id', '!=', False),
            ('state', 'in', ('open', 'paused', 'close')),
            ('om_id_acquisition_date', '<=', self.date_to),
        ])
        return assets.filtered(lambda a: not (a.state == 'close' and a.disposal_date
                                              and a.disposal_date < self.date_from))

    def _to_company_currency(self, asset, amount, at_date):
        company = self.company_id
        return company.currency_id.round(asset.currency_id._convert(amount, company.currency_id, company, at_date))

    @api.model
    def _get_sale_price(self, move, asset):
        """ Proceeds of an asset sold with ``move`` in company currency: the sale price taken out of the income
        accounts of the customer invoice. """
        company = asset.company_id
        excluded = (asset.category_id.account_asset_id | asset.category_id.account_depreciation_id
                    | company.asset_gain_account_id | company.asset_loss_account_id)
        return company.currency_id.round(sum(
            move.line_ids.filtered(lambda line: line.account_id not in excluded).mapped('balance')))

    def _get_book_figures(self, asset):
        """ Book figures of ``asset`` in company currency: (depreciation of the year, book value at the end of the
        year, gain or loss on disposal in the year), from the posted entries of its depreciation board. """
        self.ensure_one()
        posted = asset._get_board_moves().filtered(lambda m: m.state == 'posted')
        depreciation = sum(
            self._to_company_currency(asset, move.asset_depreciation_amount, move.date)
            for move in posted.filtered(lambda m: m.asset_entry_type == 'depreciation'
                                        and self.date_from <= m.date <= self.date_to))
        disposed = asset.state == 'close' and asset.disposal_date and asset.disposal_date <= self.date_to
        result = asset.disposal_result if disposed and asset.disposal_date >= self.date_from else 0.0
        if disposed:
            return depreciation, 0.0, result
        partials = asset.depreciation_move_ids.filtered(
            lambda m: m.asset_entry_type == 'partial_disposal' and m.state != 'cancel')
        value = asset.value + sum(partials.mapped('asset_disposed_value'))
        cumulative = self._to_company_currency(
            asset, asset.opening_depreciation + sum(partials.mapped('asset_disposed_opening')), asset.date)
        for move in posted.filtered(lambda m: m.date <= self.date_to):
            cumulative += self._to_company_currency(asset, move.asset_depreciation_amount, move.date)
            if move.asset_entry_type == 'partial_disposal':
                value -= move.asset_disposed_value
                cumulative -= self._to_company_currency(asset, move.asset_disposed_opening, asset.date)
        return depreciation, self._to_company_currency(asset, value, asset.date) - cumulative, result

    def _get_line_values(self, asset):
        """ Values of the register line of ``asset``, or None when it has nothing to show this year. """
        self.ensure_one()
        acquisition = asset.om_id_acquisition_date or asset.date
        cost = self._to_company_currency(asset, asset.om_id_cost, acquisition)
        disposal = asset.disposal_date if asset.state == 'close' and asset.disposal_date else None
        opening = None
        if asset.om_id_opening_date:
            opening = (asset.om_id_opening_date,
                       self._to_company_currency(asset, asset.om_id_opening_accumulated, acquisition))
        schedule = compute_schedule(
            cost, acquisition, asset.om_id_useful_life or asset.om_id_group_id.useful_life, asset.om_id_method,
            asset._om_id_rate(), int(self.company_id.fiscalyear_last_month or 12), self.year,
            disposal=disposal, opening=opening, rounding=self._om_round)
        row = year_figures(schedule, self.year)
        book_depreciation, book_value, book_result = self._get_book_figures(asset)
        if row is None:
            if opening and acquisition <= self.date_to:
                # taken over after this year: nothing computed yet
                return None
            row = {'opening': 0.0, 'depreciation': 0.0, 'closing': 0.0, 'disposed': False}
            if not (book_depreciation or book_value or book_result):
                return None
        proceeds = fiscal_result = 0.0
        disposal_in_year = disposal and self.date_from <= disposal <= self.date_to
        if disposal_in_year:
            move = asset.disposal_move_id
            proceeds = self._get_sale_price(move, asset) if move and move.state != 'cancel' else 0.0
            fiscal_result = proceeds - row['closing']
        partial = asset.depreciation_move_ids.filtered(
            lambda m: m.asset_entry_type == 'partial_disposal' and m.state == 'posted' and m.date <= self.date_to)
        return {
            'asset_id': asset.id,
            'group_id': asset.om_id_group_id.id,
            'code_id': asset.om_id_code_id.id,
            'method': asset.om_id_method,
            'acquisition_date': acquisition,
            'cost': cost,
            'rate': asset._om_id_rate(),
            'opening_value': row['opening'],
            'depreciation': row['depreciation'],
            'closing_value': 0.0 if disposal_in_year else row['closing'],
            'disposal_date': disposal if disposal_in_year else False,
            'proceeds': proceeds,
            'fiscal_result': fiscal_result,
            'book_depreciation': book_depreciation,
            'book_value': book_value,
            'book_result': book_result,
            'partial_disposal': bool(partial),
        }

    def _compute_register(self):
        self.ensure_one()
        values = []
        for asset in self._get_assets():
            line_values = self._get_line_values(asset)
            if line_values:
                values.append(line_values)
        notes = {line.asset_id.id: line.note for line in self.line_ids if line.note}
        self.line_ids.unlink()
        self.env['om.l10n.id.asset.year.line'].create([
            {**line_values, 'year_id': self.id, 'note': notes.get(line_values['asset_id'])}
            for line_values in values])
        if self.previous_year_id:
            self.opening_deferred_tax = self.previous_year_id.closing_deferred_tax
        self.computed_on = fields.Datetime.now()
        self.message_post(body=self.env._('Register computed from the assets.'))

    # -------------------------------------------------------------------------
    # LOCK
    # -------------------------------------------------------------------------

    def action_lock(self):
        for register in self:
            register._check_draft()
            if not register.computed_on:
                raise UserError(self.env._('Compute %s before locking it.', register.name))
            register.state = 'locked'
        return True

    def action_reset_to_draft(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._('Only an accounting administrator can reset a locked tax year.'))
        self.state = 'draft'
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
        asset_account = company.om_id_deferred_tax_asset_account_id
        liability_account = company.om_id_deferred_tax_liability_account_id
        expense_account = company.om_id_deferred_tax_expense_account_id
        if not (asset_account and liability_account and expense_account):
            raise UserError(self.env._(
                'Set the deferred tax asset, liability and expense accounts (Indonesia) in the Accounting settings.'))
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
        label = self.env._('Deferred tax on fiscal depreciation, %s', self.name)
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
        journal = self.company_id.om_id_deferred_tax_journal_id or self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id), ('type', '=', 'general')], limit=1)
        if not journal:
            raise UserError(self.env._('Set the deferred tax journal (Indonesia) in the Accounting settings.'))
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'company_id': self.company_id.id,
            'date': self.date_to,
            'ref': self.env._('Deferred tax %s', self.name),
            'line_ids': [Command.create(values) for values in self._get_deferred_tax_line_values()],
        })
        self.with_context(om_id_asset_year_unlock=True).deferred_tax_move_id = move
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


class OmL10nIdAssetYearLine(models.Model):
    _name = 'om.l10n.id.asset.year.line'
    _description = 'Indonesian Fiscal Depreciation by Asset'
    _order = 'year_id, group_sequence, acquisition_date, id'

    year_id = fields.Many2one('om.l10n.id.asset.year', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='year_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='year_id.currency_id')
    state = fields.Selection(related='year_id.state')
    asset_id = fields.Many2one('account.asset.asset', string='Asset', required=True, ondelete='cascade',
                               readonly=True)
    group_id = fields.Many2one('om.l10n.id.asset.group', string='Fiscal Group', readonly=True, ondelete='restrict')
    group_sequence = fields.Integer(related='group_id.sequence', store=True)
    code_id = fields.Many2one('om.l10n.id.asset.code', string='Asset Code', readonly=True)
    method = fields.Selection([('sl', 'Straight Line'), ('db', 'Declining Balance')], string='Fiscal Method',
                              readonly=True)
    acquisition_date = fields.Date(readonly=True)
    cost = fields.Monetary(string='Fiscal Cost', readonly=True)
    rate = fields.Float(string='Rate (%)', digits=(16, 4), readonly=True)
    opening_value = fields.Monetary(string='Fiscal Value at Start', readonly=True)
    depreciation = fields.Monetary(string='Fiscal Depreciation', readonly=True)
    closing_value = fields.Monetary(string='Fiscal Value at End', readonly=True)
    disposal_date = fields.Date(readonly=True)
    proceeds = fields.Monetary(readonly=True)
    fiscal_result = fields.Monetary(string='Fiscal Gain/Loss', readonly=True,
                                    help="Proceeds minus the fiscal value left at the disposal.")
    book_depreciation = fields.Monetary(readonly=True)
    book_value = fields.Monetary(string='Book Value at End', readonly=True)
    book_result = fields.Monetary(string='Book Gain/Loss', readonly=True)
    partial_disposal = fields.Boolean(
        readonly=True, help="Part of the asset was disposed of: check its fiscal cost, the register uses the fiscal "
                            "cost of the asset as entered.")
    correction = fields.Monetary(
        compute='_compute_difference', string='Fiscal Correction',
        help="Book depreciation minus fiscal depreciation plus fiscal gain minus book gain.")
    difference = fields.Monetary(compute='_compute_difference', string='Book minus Fiscal',
                                 help="Book value minus fiscal value at the end of the year.")
    deferred_tax = fields.Monetary(compute='_compute_difference', string='Deferred Tax')
    note = fields.Char(help="Printed in the Notes column of Lampiran 9.")

    _asset_uniq = models.Constraint('UNIQUE(year_id, asset_id)', 'An asset appears once in a tax year.')

    @api.depends('book_value', 'closing_value', 'book_depreciation', 'depreciation', 'fiscal_result',
                 'book_result', 'year_id.deferred_tax_rate')
    def _compute_difference(self):
        for line in self:
            line.correction = line.book_depreciation - line.depreciation + line.fiscal_result - line.book_result
            line.difference = line.book_value - line.closing_value
            line.deferred_tax = line.currency_id.round(line.difference * line.year_id.deferred_tax_rate / 100.0)

    def write(self, vals):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The tax year is locked: reset it to draft first.'))

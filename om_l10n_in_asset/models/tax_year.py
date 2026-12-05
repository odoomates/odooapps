from collections import defaultdict
from datetime import date

from odoo import api, fields, models, Command
from odoo.exceptions import UserError, ValidationError

from .depreciation import compute_block

HALF_RATE_DAYS = 180
# fields of a locked register that may still change
UNLOCKED_FIELDS = {'state', 'deferred_tax_move_id', 'message_main_attachment_id'}


class OmL10nInAssetYear(models.Model):
    _name = 'om.l10n.in.asset.year'
    _description = 'Income-tax Depreciation Register'
    _inherit = ['mail.thread']
    _order = 'company_id, year desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True, string='Financial Year')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(
        string='Starting Year', required=True, default=lambda self: self._default_year(), tracking=True,
        help="Calendar year in which the financial year starts: 2025 for the financial year 2025-26 (1 April 2025 "
             "to 31 March 2026), assessment year 2026-27.")
    date_from = fields.Date(compute='_compute_dates', store=True, string='From')
    date_to = fields.Date(compute='_compute_dates', store=True, string='To')
    assessment_year = fields.Char(compute='_compute_name', store=True)
    state = fields.Selection([('draft', 'Draft'), ('locked', 'Locked')], default='draft', required=True,
                             tracking=True, copy=False)
    is_first_year = fields.Boolean(
        compute='_compute_is_first_year',
        help="No register before this one: the opening written down values are entered by hand.")
    previous_year_id = fields.Many2one('om.l10n.in.asset.year', compute='_compute_is_first_year')
    additional_depreciation = fields.Boolean(
        string='Additional Depreciation', default=lambda self: self.env.company.om_in_additional_depreciation,
        tracking=True, help="Claim the additional depreciation of section 32(1)(iia) this year.")
    additional_rate = fields.Float(
        string='Additional Rate (%)', digits=(16, 2), tracking=True,
        default=lambda self: self.env.company.om_in_additional_rate)
    deferred_tax_rate = fields.Float(
        string='Deferred Tax Rate (%)', digits=(16, 3), tracking=True,
        default=lambda self: self.env.company.om_in_deferred_tax_rate)
    line_ids = fields.One2many('om.l10n.in.asset.year.line', 'year_id', string='Blocks')
    detail_ids = fields.One2many('om.l10n.in.asset.year.detail', 'year_id', string='Additions and Deductions')
    computed_on = fields.Datetime(readonly=True, copy=False)

    opening_wdv = fields.Monetary(compute='_compute_totals', string='Opening WDV')
    additions = fields.Monetary(compute='_compute_totals')
    deductions = fields.Monetary(compute='_compute_totals')
    depreciation = fields.Monetary(compute='_compute_totals', string='Tax Depreciation')
    closing_wdv = fields.Monetary(compute='_compute_totals', string='Closing WDV')
    capital_gain = fields.Monetary(compute='_compute_totals', string='Short-term Capital Gain')
    capital_loss = fields.Monetary(compute='_compute_totals', string='Short-term Capital Loss')
    book_depreciation = fields.Monetary(compute='_compute_totals', string='Book Depreciation')
    book_value = fields.Monetary(compute='_compute_totals', string='Book Value')
    timing_difference = fields.Monetary(
        compute='_compute_totals', string='Timing Difference of the Year',
        help="Tax depreciation minus book (Companies Act) depreciation of the year.")
    cumulative_difference = fields.Monetary(
        compute='_compute_totals', string='Cumulative Difference',
        help="Book value minus written down value for tax at the end of the year.")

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

    _year_company_uniq = models.Constraint('UNIQUE(company_id, year)',
                                           'There is already a register for this financial year.')

    @api.model
    def _default_year(self):
        today = fields.Date.context_today(self)
        return today.year - 1 if today.month < 4 else today.year

    @api.depends('year')
    def _compute_dates(self):
        for register in self:
            register.date_from = date(register.year, 4, 1) if register.year else False
            register.date_to = date(register.year + 1, 3, 31) if register.year else False

    @api.depends('year')
    def _compute_name(self):
        for register in self:
            register.name = self.env._('FY %(start)s-%(end)s', start=register.year,
                                       end=str(register.year + 1)[-2:]) if register.year else False
            register.assessment_year = '%s-%s' % (register.year + 1, str(register.year + 2)[-2:]) \
                if register.year else False

    @api.depends('year', 'company_id')
    def _compute_is_first_year(self):
        for register in self:
            earlier = self.search([('company_id', '=', register.company_id.id), ('year', '<', register.year),
                                   ('id', '!=', register._origin.id or 0)], order='year desc', limit=1)
            register.is_first_year = not earlier
            register.previous_year_id = earlier.filtered(lambda r: r.year == register.year - 1)

    @api.depends('line_ids.opening_wdv', 'line_ids.additions_full', 'line_ids.additions_half', 'line_ids.deductions',
                 'line_ids.depreciation', 'line_ids.closing_wdv', 'line_ids.capital_gain', 'line_ids.capital_loss',
                 'line_ids.book_depreciation', 'line_ids.book_value')
    def _compute_totals(self):
        for register in self:
            lines = register.line_ids
            register.opening_wdv = sum(lines.mapped('opening_wdv'))
            register.additions = sum(lines.mapped('additions_full')) + sum(lines.mapped('additions_half'))
            register.deductions = sum(lines.mapped('deductions'))
            register.depreciation = sum(lines.mapped('depreciation'))
            register.closing_wdv = sum(lines.mapped('closing_wdv'))
            register.capital_gain = sum(lines.mapped('capital_gain'))
            register.capital_loss = sum(lines.mapped('capital_loss'))
            register.book_depreciation = sum(lines.mapped('book_depreciation'))
            register.book_value = sum(lines.mapped('book_value'))
            register.timing_difference = register.depreciation - register.book_depreciation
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

    @api.depends('line_ids.opening_wdv', 'line_ids.additional_carry_in', 'opening_deferred_tax')
    def _compute_opening_outdated(self):
        for register in self:
            previous = register.previous_year_id
            outdated = False
            if previous and register.state == 'draft' and register.line_ids:
                closing = {line.block_id: line for line in previous.line_ids}
                currency = register.currency_id
                for line in register.line_ids:
                    before = closing.get(line.block_id)
                    if currency.compare_amounts(line.opening_wdv, before.closing_wdv if before else 0.0) \
                            or currency.compare_amounts(line.additional_carry_in,
                                                        before.additional_carry_out if before else 0.0):
                        outdated = True
                if currency.compare_amounts(register.opening_deferred_tax, previous.closing_deferred_tax):
                    outdated = True
            register.opening_outdated = outdated

    @api.constrains('year')
    def _check_year(self):
        for register in self:
            if not 1990 <= register.year <= 2200:
                raise ValidationError(self.env._('Enter the calendar year the financial year starts in, e.g. 2025.'))

    def write(self, vals):
        if any(register.state == 'locked' for register in self) and set(vals) - UNLOCKED_FIELDS \
                and not self.env.context.get('om_in_asset_year_unlock'):
            raise UserError(self.env._('The financial year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if any(register.state == 'locked' for register in self):
            raise UserError(self.env._('A locked financial year cannot be deleted.'))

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
        """ Assets of the company in the income-tax register: confirmed, with a block. """
        return self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id),
            ('om_in_block_id', '!=', False),
            ('state', 'in', ('open', 'paused', 'close')),
        ])

    def _to_company_currency(self, asset, amount, at_date):
        company = self.company_id
        return company.currency_id.round(asset.currency_id._convert(amount, company.currency_id, company, at_date))

    @api.model
    def _get_sale_price(self, move, asset):
        """ Moneys payable for an asset sold with `move` (disposal, sale or partial disposal entry), in company
        currency: the sale price taken out of the income accounts of the customer invoice. """
        company = asset.company_id
        excluded = (asset.category_id.account_asset_id | asset.category_id.account_depreciation_id
                    | company.asset_gain_account_id | company.asset_loss_account_id)
        return company.currency_id.round(sum(
            move.line_ids.filtered(lambda line: line.account_id not in excluded).mapped('balance')))

    def _get_asset_details(self):
        """ :return: list of dict values of the detail lines coming from the assets """
        self.ensure_one()
        details = []
        for asset in self._get_assets():
            partials = asset._get_board_moves().filtered(
                lambda m: m.asset_entry_type == 'partial_disposal' and m.state == 'posted')
            put_to_use = asset.om_in_put_to_use_date or asset.date
            if self.date_from <= put_to_use <= self.date_to:
                cost = asset.value + sum(asset.depreciation_move_ids.filtered(
                    lambda m: m.asset_entry_type == 'partial_disposal' and m.state != 'cancel'
                ).mapped('asset_disposed_value'))
                details.append({
                    'block_id': asset.om_in_block_id.id,
                    'asset_id': asset.id,
                    'kind': 'addition',
                    'date': put_to_use,
                    'amount': self._to_company_currency(asset, cost, asset.date),
                    'additional': asset.om_in_additional,
                })
            for move in partials.filtered(lambda m: self.date_from <= m.date <= self.date_to):
                details.append({
                    'block_id': asset.om_in_block_id.id,
                    'asset_id': asset.id,
                    'kind': 'deduction',
                    'date': move.date,
                    'amount': self._get_sale_price(move, asset),
                    'move_id': move.id,
                })
            if asset.state == 'close' and asset.disposal_date \
                    and self.date_from <= asset.disposal_date <= self.date_to:
                move = asset.disposal_move_id
                details.append({
                    'block_id': asset.om_in_block_id.id,
                    'asset_id': asset.id,
                    'kind': 'deduction',
                    'date': asset.disposal_date,
                    'amount': self._get_sale_price(move, asset) if move and move.state != 'cancel' else 0.0,
                    'move_id': move.id if move and move.state != 'cancel' else False,
                    'leaves_block': True,
                })
        return details

    def _get_book_figures(self):
        """ Companies Act figures of the assets per block: (depreciation of the year, book value at year end),
        from the posted entries of the depreciation boards, in company currency. """
        self.ensure_one()
        depreciation = defaultdict(float)
        book_value = defaultdict(float)
        remaining = defaultdict(int)
        for asset in self._get_assets():
            block = asset.om_in_block_id
            posted = asset._get_board_moves().filtered(lambda m: m.state == 'posted')
            for move in posted.filtered(lambda m: m.asset_entry_type == 'depreciation'
                                        and self.date_from <= m.date <= self.date_to):
                depreciation[block] += self._to_company_currency(asset, move.asset_depreciation_amount, move.date)
            put_to_use = asset.om_in_put_to_use_date or asset.date
            if min(asset.date, put_to_use) > self.date_to:
                continue
            if asset.state == 'close' and asset.disposal_date and asset.disposal_date <= self.date_to:
                continue
            remaining[block] += 1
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
            book_value[block] += self._to_company_currency(asset, value, asset.date) - cumulative_company
        return depreciation, book_value, remaining

    def _compute_register(self):
        self.ensure_one()
        previous = self.previous_year_id
        if not self.is_first_year and not previous:
            raise UserError(self.env._('Create the register of the financial year before %s first.', self.name))
        if previous and not previous.computed_on:
            raise UserError(self.env._('Compute %(previous)s first: its closing values open %(register)s.',
                                       previous=previous.name, register=self.name))

        self.detail_ids.filtered(lambda detail: not detail.is_manual).unlink()
        details = self._get_asset_details()
        self.env['om.l10n.in.asset.year.detail'].create([
            {**values, 'year_id': self.id, 'is_manual': False} for values in details])

        depreciation, book_value, remaining = self._get_book_figures()
        lines = {line.block_id: line for line in self.line_ids}
        blocks = self.detail_ids.block_id | self.env['om.l10n.in.asset.block'].browse(
            [block.id for block in depreciation] + [block.id for block in book_value])
        if previous:
            blocks |= previous.line_ids.filtered(
                lambda line: line.closing_wdv or line.additional_carry_out).block_id
        new_lines = []
        for block in blocks:
            if block not in lines:
                new_lines.append({'year_id': self.id, 'block_id': block.id})
        if new_lines:
            for line in self.env['om.l10n.in.asset.year.line'].create(new_lines):
                lines[line.block_id] = line

        previous_lines = {line.block_id: line for line in previous.line_ids} if previous else {}
        for block, line in lines.items():
            values = {
                'rate': block.rate,
                'additional_allowed': block.additional_allowed,
                'book_depreciation': depreciation.get(block, 0.0),
                'book_value': book_value.get(block, 0.0),
                'assets_left': remaining.get(block, 0),
            }
            if previous:
                before = previous_lines.get(block)
                values.update(opening_wdv=before.closing_wdv if before else 0.0,
                              additional_carry_in=before.additional_carry_out if before else 0.0)
            line.write(values)
        # drop the lines left empty
        self.line_ids.filtered(lambda line: line.block_id not in blocks and line._is_empty()).unlink()
        if previous:
            self.opening_deferred_tax = previous.closing_deferred_tax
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
            raise UserError(self.env._('Only an accounting administrator can reset a locked financial year.'))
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
        asset_account = company.om_in_deferred_tax_asset_account_id
        liability_account = company.om_in_deferred_tax_liability_account_id
        expense_account = company.om_in_deferred_tax_expense_account_id
        if not (asset_account and liability_account and expense_account):
            raise UserError(self.env._(
                'Set the deferred tax asset, liability and expense accounts in the Accounting settings.'))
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
        journal = self.company_id.om_in_deferred_tax_journal_id or self.env['account.journal'].search([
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
        self.with_context(om_in_asset_year_unlock=True).deferred_tax_move_id = move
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


class OmL10nInAssetYearLine(models.Model):
    _name = 'om.l10n.in.asset.year.line'
    _description = 'Income-tax Depreciation by Block'
    _order = 'year_id, sequence, id'

    year_id = fields.Many2one('om.l10n.in.asset.year', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='year_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='year_id.currency_id')
    state = fields.Selection(related='year_id.state')
    block_id = fields.Many2one('om.l10n.in.asset.block', required=True, string='Block', ondelete='restrict')
    sequence = fields.Integer(related='block_id.sequence', store=True)
    asset_type = fields.Selection(related='block_id.asset_type')
    rate = fields.Float(string='Rate (%)', digits=(16, 2),
                        help="Rate of the block for this year, copied from the block when computed.")
    additional_allowed = fields.Boolean()
    opening_wdv = fields.Monetary(
        string='Opening WDV',
        help="Written down value at the start of the year: the closing value of the previous register, entered "
             "by hand in the first register (assets put to use before it are part of this value).")
    additional_carry_in = fields.Monetary(
        string='Additional Brought Forward',
        help="Balance of additional depreciation of the previous year (assets used less than 180 days), allowed "
             "this year.")
    cease_mode = fields.Selection(
        [('auto', 'Automatic'), ('ceased', 'Ceased'), ('exists', 'Still Exists')], string='Block Ceased',
        default='auto', required=True,
        help="Automatic: the block ceases when assets of the block were sold or discarded in the year and no asset "
             "of the block is left in the asset register at the end of the year. Choose Still Exists when the "
             "opening value covers assets not recorded as assets.")
    assets_left = fields.Integer(help="Assets of the block in the asset register at the end of the year.")
    detail_ids = fields.One2many('om.l10n.in.asset.year.detail', compute='_compute_detail_ids', string='Details')

    additions_full = fields.Monetary(string='Additions 180 Days+', compute='_compute_depreciation', store=True)
    additions_half = fields.Monetary(string='Additions < 180 Days', compute='_compute_depreciation', store=True)
    deductions = fields.Monetary(string='Moneys Payable', compute='_compute_depreciation', store=True,
                                 help="Moneys payable on the assets of the block sold, discarded or destroyed.")
    ceased = fields.Boolean(compute='_compute_depreciation', store=True)
    status = fields.Selection([('normal', 'Normal'), ('negative', 'Block Negative'), ('ceased', 'Block Ceased')],
                              compute='_compute_depreciation', store=True)
    full_base = fields.Monetary(string='Full Rate Base', compute='_compute_depreciation', store=True)
    half_base = fields.Monetary(string='Half Rate Base', compute='_compute_depreciation', store=True)
    normal_depreciation = fields.Monetary(string='Normal Depreciation', compute='_compute_depreciation', store=True)
    additional_depreciation = fields.Monetary(string='Additional Depreciation', compute='_compute_depreciation',
                                              store=True)
    additional_carry_used = fields.Monetary(string='Additional Brought Forward Allowed',
                                            compute='_compute_depreciation', store=True)
    additional_carry_out = fields.Monetary(string='Additional Carried Forward', compute='_compute_depreciation',
                                           store=True)
    additional_carry_lapsed = fields.Monetary(
        string='Additional Not Allowed', compute='_compute_depreciation', store=True,
        help="Additional depreciation brought forward that cannot be allowed because the block is nil or ceased.")
    depreciation = fields.Monetary(string='Depreciation Allowable', compute='_compute_depreciation', store=True)
    closing_wdv = fields.Monetary(string='Closing WDV', compute='_compute_depreciation', store=True)
    capital_gain = fields.Monetary(string='Short-term Capital Gain', compute='_compute_depreciation', store=True,
                                   help="Section 50(1): moneys payable above the block.")
    capital_loss = fields.Monetary(string='Short-term Capital Loss', compute='_compute_depreciation', store=True,
                                   help="Section 50(2): value left when the block ceases to exist.")

    book_depreciation = fields.Monetary(string='Book Depreciation',
                                        help="Companies Act depreciation of the year of the assets of the block.")
    book_value = fields.Monetary(string='Book Value', help="Book value of the assets of the block at year end.")
    difference = fields.Monetary(compute='_compute_difference', string='Book minus Tax',
                                 help="Book value minus written down value for tax at year end.")
    timing_difference = fields.Monetary(compute='_compute_difference', string='Timing Difference',
                                        help="Tax depreciation minus book depreciation of the year.")
    deferred_tax = fields.Monetary(compute='_compute_difference', string='Deferred Tax',
                                   help="Difference times the deferred tax rate: liability positive, asset negative.")

    _block_uniq = models.Constraint('UNIQUE(year_id, block_id)', 'A block appears once in a financial year.')

    @api.depends('year_id.detail_ids.block_id')
    def _compute_detail_ids(self):
        for line in self:
            line.detail_ids = line.year_id.detail_ids.filtered(lambda detail: detail.block_id == line.block_id)

    @api.depends('rate', 'opening_wdv', 'additional_carry_in', 'cease_mode', 'assets_left', 'additional_allowed',
                 'year_id.additional_depreciation', 'year_id.additional_rate', 'year_id.date_to',
                 'year_id.detail_ids.amount', 'year_id.detail_ids.kind', 'year_id.detail_ids.block_id',
                 'year_id.detail_ids.half_rate', 'year_id.detail_ids.additional',
                 'year_id.detail_ids.leaves_block')
    def _compute_depreciation(self):
        for line in self:
            details = line.year_id.detail_ids.filtered(lambda detail: detail.block_id == line.block_id)
            additions = details.filtered(lambda detail: detail.kind == 'addition')
            deductions = details.filtered(lambda detail: detail.kind == 'deduction')
            if line.cease_mode == 'auto':
                ceased = bool(deductions.filtered('leaves_block')) and not line.assets_left \
                    and not additions.filtered('is_manual')
            else:
                ceased = line.cease_mode == 'ceased'
            claim_additional = line.year_id.additional_depreciation and line.additional_allowed
            currency = line.currency_id or line.year_id.company_id.currency_id
            result = compute_block(
                line.rate,
                line.opening_wdv,
                [(detail.amount, detail.half_rate, detail.additional and claim_additional) for detail in additions],
                sum(deductions.mapped('amount')),
                ceased=ceased,
                additional_rate=line.year_id.additional_rate if claim_additional else 0.0,
                carry_in=line.additional_carry_in,
                rounding=currency.round,
            )
            line.update({
                'additions_full': result['additions_full'],
                'additions_half': result['additions_half'],
                'deductions': currency.round(sum(deductions.mapped('amount'))),
                'ceased': ceased,
                'status': result['status'],
                'full_base': result['full_base'],
                'half_base': result['half_base'],
                'normal_depreciation': result['normal_depreciation'],
                'additional_depreciation': result['additional_depreciation'],
                'additional_carry_used': result['additional_carry_used'],
                'additional_carry_out': result['additional_carry_out'],
                'additional_carry_lapsed': result['additional_carry_lapsed'],
                'depreciation': result['depreciation'],
                'closing_wdv': result['closing'],
                'capital_gain': result['capital_gain'],
                'capital_loss': result['capital_loss'],
            })

    @api.depends('book_value', 'closing_wdv', 'book_depreciation', 'depreciation', 'year_id.deferred_tax_rate')
    def _compute_difference(self):
        for line in self:
            line.difference = line.book_value - line.closing_wdv
            line.timing_difference = line.depreciation - line.book_depreciation
            line.deferred_tax = line.currency_id.round(line.difference * line.year_id.deferred_tax_rate / 100.0)

    def _is_empty(self):
        self.ensure_one()
        currency = self.currency_id
        return all(currency.is_zero(amount) for amount in (
            self.opening_wdv, self.additional_carry_in, self.book_value, self.book_depreciation))

    def write(self, vals):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The financial year is locked: reset it to draft first.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if self.filtered(lambda line: line.year_id.state == 'locked'):
            raise UserError(self.env._('The financial year is locked: reset it to draft first.'))


class OmL10nInAssetYearDetail(models.Model):
    _name = 'om.l10n.in.asset.year.detail'
    _description = 'Income-tax Depreciation Addition or Deduction'
    _order = 'year_id, block_id, kind, date, id'

    year_id = fields.Many2one('om.l10n.in.asset.year', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='year_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='year_id.currency_id')
    state = fields.Selection(related='year_id.state')
    block_id = fields.Many2one('om.l10n.in.asset.block', required=True, string='Block', ondelete='restrict')
    asset_id = fields.Many2one('account.asset.asset', string='Asset', ondelete='set null', readonly=True)
    move_id = fields.Many2one('account.move', string='Entry', ondelete='set null', readonly=True)
    kind = fields.Selection([('addition', 'Addition'), ('deduction', 'Deduction')], required=True,
                            default='addition', string='Type')
    date = fields.Date(required=True, help="Date put to use for an addition; date of the sale or transfer for a "
                                           "deduction.")
    name = fields.Char(string='Description')
    amount = fields.Monetary(
        help="Actual cost for an addition; moneys payable (sale price, insurance or scrap value) for a deduction.")
    days_used = fields.Integer(compute='_compute_half_rate', store=True, string='Days Used')
    half_rate = fields.Boolean(compute='_compute_half_rate', store=True, string='Half Rate',
                               help="Put to use for less than 180 days in the year.")
    additional = fields.Boolean(string='Additional Depreciation',
                                help="Eligible to the additional depreciation of section 32(1)(iia).")
    leaves_block = fields.Boolean(string='Leaves the Block',
                                  help="The whole asset left the block (sale or discard of the whole asset).")
    is_manual = fields.Boolean(string='Manual', default=True, readonly=True,
                               help="Added by hand: kept when the register is computed again.")

    @api.depends('kind', 'date', 'year_id.date_to')
    def _compute_half_rate(self):
        for detail in self:
            if detail.kind == 'addition' and detail.date and detail.year_id.date_to:
                detail.days_used = (detail.year_id.date_to - detail.date).days + 1
                detail.half_rate = detail.days_used < HALF_RATE_DAYS
            else:
                detail.days_used = 0
                detail.half_rate = False

    @api.model_create_multi
    def create(self, vals_list):
        details = super().create(vals_list)
        details._check_editable()
        return details

    def write(self, vals):
        self._check_editable()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        self._check_editable()

    def _check_editable(self):
        if self.filtered(lambda detail: detail.year_id.state == 'locked'):
            raise UserError(self.env._('The financial year is locked: reset it to draft first.'))

    @api.constrains('date', 'year_id')
    def _check_date(self):
        for detail in self:
            if not detail.year_id.date_from <= detail.date <= detail.year_id.date_to:
                raise ValidationError(self.env._('The date of "%(line)s" must be in %(year)s.',
                                                 line=detail.name or detail.asset_id.name or detail.block_id.name,
                                                 year=detail.year_id.name))

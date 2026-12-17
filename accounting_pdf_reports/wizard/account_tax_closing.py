from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Date, Domain
from odoo.tools import float_round, format_list
from odoo.tools.misc import format_date


class AccountTaxClosingWizard(models.TransientModel):
    """ Close a tax period: the tax due on the period leaves the tax accounts for the account of the tax owed
    or to be refunded, in a draft entry to review and post. """
    _name = 'account.tax.closing.wizard'
    _description = 'Tax Period Closing'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date(string='Start Date', required=True)
    date_to = fields.Date(string='End Date', required=True)
    journal_id = fields.Many2one(
        'account.journal', string='Journal', required=True, check_company=True, domain=[('type', '=', 'general')],
        default=lambda self: self.env.company.om_tax_closing_journal_id)
    payable_account_id = fields.Many2one(
        'account.account', string='Tax Payable Account', required=True, check_company=True,
        default=lambda self: self.env.company.om_tax_payable_account_id,
        help="Receives the tax owed for the period.")
    receivable_account_id = fields.Many2one(
        'account.account', string='Tax Receivable Account', required=True, check_company=True,
        default=lambda self: self.env.company.om_tax_receivable_account_id,
        help="Receives the tax to be refunded for the period.")
    lock_warning = fields.Char(compute='_compute_lock_warning')
    step = fields.Selection([
        ('close', 'Create the closing entry and lock the period'),
        ('entry', 'Create the closing entry only'),
        ('lock', 'Lock the period'),
    ], required=True, default='close',
        help="Create the closing entry only: a draft entry to review, the period stays open. Lock the period: "
             "once its closing entry is created, the taxes of the period cannot change any more.")
    carry_credit = fields.Boolean(
        string='Carry Forward the Tax Credit', default=lambda self: self.env.company.om_tax_carry_credit,
        help="Brings in the credit left on the Tax Receivable Account by the previous closings (the posted items "
             "of the account up to the end of the period that are not tax lines). A refund asked for is moved "
             "off that account and is not carried.")
    rounding = fields.Float(
        string='Round the Tax Due To', digits=(16, 4),
        default=lambda self: self.env.company.om_tax_closing_rounding,
        help="The tax owed or to be refunded is rounded to this unit (1.0 for whole units), the difference going "
             "to the rounding accounts. 0 for no rounding.")
    fiscal_rounding = fields.Boolean(compute='_compute_fiscal_rounding')

    @api.depends('company_id.account_fiscal_country_id')
    def _compute_fiscal_rounding(self):
        for wizard in self:
            wizard.fiscal_rounding = wizard._om_uses_fiscal_rounding()

    def _om_uses_fiscal_rounding(self):
        self.ensure_one()
        return False

    def _om_should_round_tax_balance(self):
        self.ensure_one()
        return self._om_uses_fiscal_rounding() or self.rounding > 0

    rounding_gain_account_id = fields.Many2one(
        'account.account', check_company=True,
        default=lambda self: self.env.company.om_tax_rounding_gain_account_id)
    rounding_loss_account_id = fields.Many2one(
        'account.account', check_company=True,
        default=lambda self: self.env.company.om_tax_rounding_loss_account_id)

    @api.model
    def default_get(self, fields):
        res = super().default_get(fields)
        # the closing entry of the period is posted, the period still open: what is left is to lock it
        if 'step' in fields and 'default_step' not in self.env.context and res.get('date_to'):
            company = self.env['res.company'].browse(res.get('company_id')) or self.env.company
            date_to = Date.to_date(res['date_to'])
            lock_date = company.with_context(ignore_exceptions=True).user_tax_lock_date
            if (not lock_date or lock_date < date_to) and self.env['account.move'].search_count([
                    ('company_id', '=', company.id), ('om_tax_closing_date', '=', date_to),
                    ('state', '=', 'posted')], limit=1):
                res['step'] = 'lock'
        return res

    def _tax_lock_date(self):
        """ The tax lock date of the company, the one of its parent companies included, as Odoo applies it """
        self.ensure_one()
        lock_date = self.company_id.with_context(ignore_exceptions=True).user_tax_lock_date
        return lock_date if lock_date and lock_date > date.min else False

    @api.depends('company_id', 'date_from')
    def _compute_lock_warning(self):
        for wizard in self:
            lock_date = wizard.company_id and wizard._tax_lock_date()
            wizard.lock_warning = _(
                'Taxes are closed up to %(lock_date)s and this period starts on %(date_from)s: the days between '
                'are left out of every closing.',
                lock_date=format_date(self.env, lock_date), date_from=format_date(self.env, wizard.date_from),
            ) if lock_date and wizard.date_from and wizard.date_from > lock_date + timedelta(days=1) else False

    def _is_closing_lock(self, lock_date):
        """ Whether `lock_date` was set by a tax closing: an entry of the closing journal on that day, on the
        tax payable or receivable account of the closings """
        company = self.company_id
        accounts = company.om_tax_payable_account_id | company.om_tax_receivable_account_id
        return bool(company.om_tax_closing_journal_id and accounts and self.env['account.move.line'].search_count([
            ('company_id', 'child_of', company.root_id.id), ('date', '=', lock_date),
            ('journal_id', '=', company.om_tax_closing_journal_id.id), ('account_id', 'in', accounts.ids),
            ('parent_state', '!=', 'cancel'),
        ], limit=1))

    def _branches_with_open_taxes(self):
        """ The branches of the company with taxes on the period that they have not closed yet """
        self.ensure_one()
        branches = self.env['res.company'].sudo().search([
            ('id', 'child_of', self.company_id.id), ('id', '!=', self.company_id.id)])
        MoveLine = self.env['account.move.line'].sudo()
        return branches.filtered(lambda branch: (
            (not branch.tax_lock_date or branch.tax_lock_date < self.date_to)
            and MoveLine.search_count(self._get_closing_domain(branch), limit=1)
        ))

    def _closing_ref(self):
        self.ensure_one()
        return _('Tax closing %(date_from)s - %(date_to)s',
                 date_from=format_date(self.env, self.date_from), date_to=format_date(self.env, self.date_to))

    def _get_closing_domain(self, company=None):
        """ The tax lines due on the period: posted, the cash basis taxes on their payment, without the
        withholding taxes, which are owed apart, and without non-deductible tax amounts allocated to
        the base line account.

        :param company: the company whose tax lines are read, the one of the closing by default """
        self.ensure_one()
        MoveLine = self.env['account.move.line']
        domain = [
            ('company_id', '=', (company or self.company_id).id),
            ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('tax_line_id', '!=', False),
            ('tax_repartition_line_id.account_id', '!=', False),
        ]
        if 'is_withholding_tax' in self.env['account.tax']._fields:
            domain.append(('tax_line_id.is_withholding_tax', '=', False))
        return Domain(domain) & MoveLine._get_tax_exigible_domain()

    def _carried_credit(self):
        """ The credit to carry forward: the debit balance of the Tax Receivable Account at the end of the
        period, without its tax lines, that is what the previous closings left on it less what was refunded or
        asked for """
        self.ensure_one()
        balance = sum(self.env['account.move.line']._read_group([
            ('company_id', '=', self.company_id.id), ('account_id', '=', self.receivable_account_id.id),
            ('parent_state', '=', 'posted'), ('date', '<=', self.date_to), ('tax_line_id', '=', False),
        ], [], ['balance:sum'])[0])
        return max(balance, 0.0)

    def _closing_moves(self):
        """ The closing entries of the period created by the wizard, not cancelled """
        self.ensure_one()
        return self.env['account.move'].search([
            ('company_id', '=', self.company_id.id), ('om_tax_closing_date', '=', self.date_to),
            ('state', '!=', 'cancel'),
        ])

    def _om_rounded_tax_balance(self, net, carried):
        self.ensure_one()
        return self.company_id.currency_id.round(float_round(net, precision_rounding=self.rounding))

    def _om_tax_destination_lines(self, net, carried):
        self.ensure_one()
        if self._om_should_round_tax_balance():
            net = self._om_rounded_tax_balance(net, carried)
        if self.company_id.currency_id.is_zero(net):
            return []
        account = self.receivable_account_id if net > 0 else self.payable_account_id
        return [{'name': self._closing_ref(), 'account_id': account.id, 'balance': net}]

    def _prepare_move_lines(self):
        self.ensure_one()
        currency = self.company_id.currency_id
        label = self._closing_ref()
        groups = self.env['account.move.line']._read_group(
            self._get_closing_domain(), ['account_id'], ['balance:sum'])
        lines, net = [], 0.0
        for account, balance in groups:
            if currency.is_zero(balance):
                continue
            net += balance
            lines.append({'name': label, 'account_id': account.id, 'balance': -balance})
        if not lines:
            raise UserError(_('No tax is due on the period: there is nothing to close.'))
        carried = 0.0
        if self.carry_credit:
            carried = currency.round(self._carried_credit())
            if not currency.is_zero(carried):
                net += carried
                lines.append({'name': self.env._('Tax credit carried forward'),
                              'account_id': self.receivable_account_id.id, 'balance': -carried})
        if self._om_uses_fiscal_rounding():
            destinations = self._om_tax_destination_lines(net, carried)
            rounded = currency.round(sum(line['balance'] for line in destinations))
            difference = currency.round(net - rounded)
            if not currency.is_zero(difference):
                account = self.rounding_loss_account_id if difference > 0 else self.rounding_gain_account_id
                if not account:
                    raise UserError(self.env._('Choose the rounding gain and loss accounts to round the tax due.'))
                lines.append({'name': self.env._('Rounding of the tax due'), 'account_id': account.id,
                              'balance': difference})
            lines.extend(destinations)
        else:
            if self.rounding > 0:
                rounded = currency.round(float_round(net, precision_rounding=self.rounding))
                difference = currency.round(net - rounded)
                if not currency.is_zero(difference):
                    # a debit left is a loss: less tax refunded or more tax owed
                    account = self.rounding_loss_account_id if difference > 0 else self.rounding_gain_account_id
                    if not account:
                        raise UserError(self.env._('Choose the rounding gain and loss accounts to round the tax due.'))
                    lines.append({'name': self.env._('Rounding of the tax due'), 'account_id': account.id,
                                  'balance': difference})
                    net = rounded
            if not currency.is_zero(net):
                # a debit left (net > 0) is tax to be refunded, a credit (net < 0) tax owed
                account = self.receivable_account_id if net > 0 else self.payable_account_id
                lines.append({'name': label, 'account_id': account.id, 'balance': net})
        return lines

    def action_close(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('The start date of the period is after its end date.'))
        lock_date = self._tax_lock_date()
        if lock_date and self.date_from <= lock_date:
            message = _('Taxes are closed up to %s.', format_date(self.env, lock_date))
            if not self._is_closing_lock(lock_date):
                message += ' ' + _('To close an earlier period, move the tax lock date back.')
            raise UserError(message)
        if self.step != 'entry':
            # each company closes its own taxes, the branches first: the lock date of a company covers its branches
            open_branches = self._branches_with_open_taxes()
            if open_branches:
                raise UserError(self.env._('Close the taxes of %s for this period first.',
                                           format_list(self.env, open_branches.mapped('name'))))
        if self.step == 'lock':
            closings = self._closing_moves()
            if not closings:
                raise UserError(self.env._('Create the closing entry of the period first.'))
            if closings.filtered(lambda move: move.state != 'posted'):
                raise UserError(self.env._('Post the closing entry of the period first: the period is locked once its '
                                           'closing is booked.'))
            self.company_id.sudo().tax_lock_date = self.date_to
            return {'type': 'ir.actions.act_window_close'}
        if self._closing_moves():
            raise UserError(self.env._('The closing entry of the period is already created: review it, then lock the '
                                       'period.'))
        if self.carry_credit and self.env['account.move'].search_count([
                ('company_id', '=', self.company_id.id), ('state', '=', 'draft'),
                ('om_tax_closing_date', '<', self.date_from)], limit=1):
            raise UserError(self.env._('Post or delete the closing entry of the previous period first: the credit it '
                                       'carries forward would be counted twice.'))
        ref = self._closing_ref()
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': self.journal_id.id,
            'company_id': self.company_id.id,
            'date': self.date_to,
            'ref': ref,
            'om_tax_closing_date': self.date_to,
            'line_ids': [fields.Command.create(vals) for vals in self._prepare_move_lines()],
        })
        # proposed again on the next closing; the taxes of the period cannot change any more
        values = {
            'om_tax_closing_journal_id': self.journal_id.id,
            'om_tax_payable_account_id': self.payable_account_id.id,
            'om_tax_receivable_account_id': self.receivable_account_id.id,
            'om_tax_carry_credit': self.carry_credit,
            'om_tax_closing_rounding': self.rounding,
            'om_tax_rounding_gain_account_id': self.rounding_gain_account_id.id,
            'om_tax_rounding_loss_account_id': self.rounding_loss_account_id.id,
        }
        if self.step == 'close':
            values['tax_lock_date'] = self.date_to
        self.company_id.sudo().write(values)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tax Closing'),
            'res_model': 'account.move',
            'res_id': move.id,
            'view_mode': 'form',
        }

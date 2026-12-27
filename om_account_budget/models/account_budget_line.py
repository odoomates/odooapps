from collections import defaultdict

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.misc import formatLang

from .account_budget_position import BUDGET_TYPES

COMPUTED_AMOUNT_FIELDS = {'practical_amount', 'theoretical_amount', 'achievement', 'budget_achievement'}


class AccountBudgetLine(models.Model):
    _name = 'account.budget.line'
    _description = 'Budget Line'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(compute='_compute_line_name')
    sequence = fields.Integer(default=10)
    budget_id = fields.Many2one('account.budget', 'Budget', ondelete='cascade', index=True, required=True)
    analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account', check_company=True)
    analytic_plan_id = fields.Many2one(related='analytic_account_id.plan_id')
    position_id = fields.Many2one('account.budget.position', 'Budgetary Position', check_company=True)
    budget_type = fields.Selection(
        BUDGET_TYPES, string='Type', required=True,
        compute='_compute_budget_type', store=True, readonly=False, precompute=True,
        help="Expense lines plan costs, revenue lines plan incomes. Planned amounts are always positive.",
    )
    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    distribution = fields.Selection(
        [('spread', 'Spread Evenly'), ('at_date', 'At a Date')],
        string='Expected', required=True, default='spread',
        help="Spread Evenly: the amount is expected little by little over the period.\n"
             "At a Date: the whole amount is expected on the planned date, e.g. a yearly fee.",
    )
    planned_date = fields.Date('Planned Date')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    planned_amount = fields.Monetary(
        'Planned Amount', required=True,
        help="Amount you plan to spend (expense lines) or to earn (revenue lines).")
    practical_amount = fields.Monetary(
        compute='_compute_practical_amount', string='Actual Amount',
        help="Amount really spent or earned, from the posted journal entries.")
    theoretical_amount = fields.Monetary(
        compute='_compute_theoretical_amount', string='Theoretical Amount',
        help="Amount you are supposed to have spent or earned at this date.")
    achievement = fields.Float(
        compute='_compute_achievement', string='Achievement',
        help="Actual amount compared with the theoretical amount, what the budget allows at this date.")
    budget_achievement = fields.Float(
        compute='_compute_achievement', string='Achievement of Budget',
        help="Actual amount compared with the planned amount of the whole budget period.")
    company_id = fields.Many2one(related='budget_id.company_id', comodel_name='res.company',
                                 string='Company', store=True, readonly=True)
    is_above_budget = fields.Boolean(compute='_compute_is_above_budget')
    is_over_budget = fields.Boolean(
        'Over Budget', compute='_compute_is_above_budget', search='_search_is_over_budget',
        help="Expense line which spent more than its theoretical amount.")
    budget_state = fields.Selection(related='budget_id.state', string='Budget State', store=True, readonly=True)
    warning_level = fields.Selection(
        [('none', 'None'), ('threshold', 'Threshold Reached'), ('exceeded', 'Exceeded')],
        default='none', copy=False, readonly=True,
        help="Technical field: last warning sent to the responsible of the budget.")

    # -------------------------------------------------------------------------
    # COMPUTE
    # -------------------------------------------------------------------------

    @api.depends('position_id')
    def _compute_budget_type(self):
        for line in self:
            if line.position_id:
                line.budget_type = line.position_id.budget_type
            elif not line.budget_type:
                line.budget_type = 'expense'

    def _compute_line_name(self):
        for line in self:
            names = [line.budget_id.name, line.position_id.name, line.analytic_account_id.name]
            line.name = ' - '.join(name for name in names if name)

    def _get_practical_amount_key(self):
        """ Lines with the same key are computed by a single query. """
        self.ensure_one()
        accounts = tuple(sorted(self.position_id.account_ids.ids))
        period = (self.date_from, self.date_to, self.company_id.id)
        if self.analytic_account_id:
            # since the analytic plans, each root plan stores its accounts in its own column; without accounts of
            # a budgetary position, a line counts the items of its side only
            side = False if accounts else self.budget_type
            return ('analytic', self.analytic_account_id.plan_id._column_name(), accounts, side, *period)
        return ('journal', accounts, *period)

    @api.model
    def _get_ledger_domain(self):
        """ The items of the statutory ledger: those of the journals without a ledger. Empty when no journal has
        one. """
        journals = self.env['account.journal'].sudo().with_context(active_test=False).search(
            [('journal_group_id', '!=', False)])
        return [('journal_id', 'not in', journals.ids)] if journals else []

    @api.model
    def _get_practical_amount_domain(self, key):
        """ The items the actual amounts of the lines with this key are counted from; the analytic accounts of the
        lines are left to the caller.

        :param key: see `_get_practical_amount_key`
        :return: (model, domain)
        """
        if key[0] == 'analytic':
            dummy, column, accounts, side, date_from, date_to, company_id = key
            domain = [
                ('date', '>=', date_from),
                ('date', '<=', date_to),
                ('company_id', 'in', [company_id, False]),
                *self._get_ledger_domain(),
            ]
            if accounts:
                domain.append(('general_account_id', 'in', list(accounts)))
            elif side == 'revenue':
                domain.append(('general_account_id.internal_group', '=', 'income'))
            elif side == 'expense':
                # what is spent: the costs and the purchases of assets, and the analytic items without journal
                # item (e.g. timesheets); not the balance sheet items of the other side, e.g. a deferred income
                domain += ['|', ('general_account_id', '=', False),
                           ('general_account_id.internal_group', 'in', ('expense', 'asset'))]
            return 'account.analytic.line', domain
        dummy, accounts, date_from, date_to, company_id = key
        return 'account.move.line', [
            ('account_id', 'in', list(accounts)),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('company_id', '=', company_id),
            ('parent_state', '=', 'posted'),
            *self._get_ledger_domain(),
        ]

    def _get_practical_items(self):
        """ The items the actual amount of the line adds up, for the reports that detail it.

        :return: (model, domain)
        """
        self.ensure_one()
        key = self._get_practical_amount_key()
        model, domain = self._get_practical_amount_domain(key)
        if key[0] == 'analytic':
            domain = [(key[1], '=', self.analytic_account_id.id), *domain]
        return model, domain

    def _compute_practical_amount(self):
        lines_by_key = defaultdict(lambda: self.browse())
        balances = {}
        for line in self:
            balances[line] = 0.0
            if line.date_from and line.date_to and (line.analytic_account_id or line.position_id):
                lines_by_key[line._get_practical_amount_key()] |= line

        for key, lines in lines_by_key.items():
            model, domain = self._get_practical_amount_domain(key)
            if key[0] == 'analytic':
                column = key[1]
                amounts = dict(self.env[model]._read_group(
                    [(column, 'in', lines.analytic_account_id.ids), *domain],
                    groupby=[column], aggregates=['amount:sum']))
                for line in lines:
                    balances[line] = amounts.get(line.analytic_account_id, 0.0)
            else:
                accounts = key[1]
                if not accounts:
                    continue
                [(balance,)] = self.env[model]._read_group(domain, aggregates=['balance:sum'])
                for line in lines:
                    balances[line] = -(balance or 0.0)

        for line, income in balances.items():
            # incomes are positive in the books, costs are counted positive on expense lines
            line.practical_amount = -income if line.budget_type == 'expense' else income

    def _compute_theoretical_amount(self):
        today = fields.Date.context_today(self)
        for line in self:
            amount = 0.0
            if line.distribution == 'at_date':
                if line.planned_date and today >= line.planned_date:
                    amount = line.planned_amount
            elif line.date_from and line.date_to and today >= line.date_from:
                # both dates of the period are included
                period_days = (line.date_to - line.date_from).days + 1
                elapsed_days = (min(today, line.date_to) - line.date_from).days + 1
                amount = line.planned_amount * elapsed_days / period_days
            line.theoretical_amount = amount

    def _compute_achievement(self):
        for line in self:
            line.achievement = line.practical_amount / line.theoretical_amount if line.theoretical_amount else 0.0
            line.budget_achievement = line.practical_amount / line.planned_amount if line.planned_amount else 0.0

    def _compute_is_above_budget(self):
        for line in self:
            line.is_above_budget = line.currency_id.compare_amounts(line.practical_amount, line.theoretical_amount) > 0
            line.is_over_budget = line.budget_type == 'expense' and line.is_above_budget

    def _search_is_over_budget(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Operation not supported.'))
        expense_lines = self.search([('budget_type', '=', 'expense')])
        over_budget_ids = expense_lines.filtered('is_over_budget').ids
        in_operator = 'in' if (operator == '=') == value else 'not in'
        return [('id', in_operator, over_budget_ids)]

    # -------------------------------------------------------------------------
    # GROUPED AMOUNTS
    # -------------------------------------------------------------------------

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(allfields=allfields, attributes=attributes)
        # These amounts are computed and not stored, so the ORM does not advertise a
        # real aggregator for them. The pivot and graph views refuse a measure whose
        # aggregator is undefined, and they are only tolerated today because the ORM
        # happens to answer False rather than nothing. They are aggregated by hand in
        # formatted_read_group below, so state explicitly that they can be summed.
        if attributes is None or 'aggregator' in attributes:
            for fname in COMPUTED_AMOUNT_FIELDS:
                if fname in res:
                    res[fname]['aggregator'] = 'sum'
        return res

    def _split_computed_aggregates(self, aggregates):
        """ Split the aggregates on the non-stored computed amount fields, which
        cannot be aggregated in SQL, from the other ones.

        :return: (sql aggregates, {aggregate spec: field name})
        """
        computed_specs = {spec: spec.split(':', 1)[0] for spec in aggregates
                          if spec.split(':', 1)[0] in COMPUTED_AMOUNT_FIELDS}
        return [spec for spec in aggregates if spec not in computed_specs], computed_specs

    def _fill_computed_aggregates(self, domain, groups, computed_specs):
        """ Compute the non-stored amount fields manually for each group. """
        lines_by_group = [
            self.search(Domain(domain or []) & Domain(group.get('__extra_domain') or []))
            for group in groups
        ]
        # compute the amounts of all the lines at once, then sum them per group
        all_lines = self.browse().union(*lines_by_group)
        all_lines.mapped('practical_amount')
        all_lines.mapped('theoretical_amount')
        for group_line, lines in zip(groups, lines_by_group):
            practical_amount = sum(lines.mapped('practical_amount'))
            theoretical_amount = sum(lines.mapped('theoretical_amount'))
            planned_amount = sum(lines.mapped('planned_amount'))
            values = {
                'practical_amount': practical_amount,
                'theoretical_amount': theoretical_amount,
                # same ratios as on the lines, weighted by the theoretical and the planned amounts
                'achievement': practical_amount / theoretical_amount if theoretical_amount else 0.0,
                'budget_achievement': practical_amount / planned_amount if planned_amount else 0.0,
            }
            for spec, field_name in computed_specs.items():
                group_line[spec] = values[field_name]

    @api.model
    def formatted_read_group(self, domain, groupby=(), aggregates=(), having=(), offset=0, limit=None, order=None):
        # overrides the default formatted_read_group in order to compute the computed fields manually for the group
        aggregates, computed_specs = self._split_computed_aggregates(aggregates)
        result = super().formatted_read_group(domain, groupby, aggregates, having=having,
                                              offset=offset, limit=limit, order=order)
        if computed_specs:
            self._fill_computed_aggregates(domain, result, computed_specs)
        return result

    @api.model
    def formatted_read_grouping_sets(self, domain, grouping_sets, aggregates=(), *, order=None):
        # same as formatted_read_group, used by the pivot view
        aggregates, computed_specs = self._split_computed_aggregates(aggregates)
        result = super().formatted_read_grouping_sets(domain, grouping_sets, aggregates, order=order)
        if computed_specs:
            for groups in result:
                self._fill_computed_aggregates(domain, groups, computed_specs)
        return result

    # -------------------------------------------------------------------------
    # CONTROL OF THE EXPENSES
    # -------------------------------------------------------------------------

    def _get_committed_amount(self):
        """ Expenses already decided but not recorded in the accounting yet (e.g. confirmed purchases). """
        self.ensure_one()
        return 0.0

    def _get_item_amount(self, item):
        """ Part of an expense counted by this budget line.

        :param item: dictionary with date, account (account.account), analytic_distribution (dict), amount
                     (company currency, positive for a cost)
        """
        self.ensure_one()
        if not (self.date_from <= item['date'] <= self.date_to):
            return 0.0
        if self.position_id and item['account'] not in self.position_id.account_ids:
            return 0.0
        if self.analytic_account_id:
            analytic_id = str(self.analytic_account_id.id)
            percent = sum(
                float(share) for key, share in (item.get('analytic_distribution') or {}).items()
                if analytic_id in str(key).split(',')
            )
            return item['amount'] * percent / 100.0
        return item['amount']

    @api.model
    def _get_budget_overruns(self, company, items):
        """ Expense lines of the confirmed and validated budgets that `items` would push over their planned amount.

        :param items: list of dictionaries, see `_get_item_amount`
        :return: list of dictionaries with line, planned, actual, committed, new, over
        """
        items = [item for item in items if item.get('amount')]
        if not items:
            return []
        dates = [item['date'] for item in items]
        lines = self.search([
            ('company_id', '=', company.id),
            ('budget_state', 'in', ('confirm', 'validate')),
            ('budget_type', '=', 'expense'),
            ('date_from', '<=', max(dates)),
            ('date_to', '>=', min(dates)),
        ])
        overruns = []
        for line in lines:
            new = line.currency_id.round(sum(line._get_item_amount(item) for item in items))
            if line.currency_id.compare_amounts(new, 0.0) <= 0:
                continue
            committed = line._get_committed_amount()
            total = line.practical_amount + committed + new
            if line.currency_id.compare_amounts(total, line.planned_amount) > 0:
                overruns.append({
                    'line': line,
                    'planned': line.planned_amount,
                    'actual': line.practical_amount,
                    'committed': committed,
                    'new': new,
                    'over': line.currency_id.round(total - line.planned_amount),
                })
        return overruns

    @api.model
    def _format_budget_overruns(self, overruns, html=True):
        texts = []
        for overrun in overruns:
            line = overrun['line']
            money = lambda amount: formatLang(self.env, amount, currency_obj=line.currency_id)
            if line.currency_id.is_zero(overrun['committed']):
                text = _('%(line)s (%(budget)s): planned %(planned)s, actual %(actual)s, this document %(new)s, '
                         '%(over)s over budget',
                         line=line.name, budget=line.budget_id.name, planned=money(overrun['planned']),
                         actual=money(overrun['actual']), new=money(overrun['new']), over=money(overrun['over']))
            else:
                text = _('%(line)s (%(budget)s): planned %(planned)s, actual %(actual)s, committed %(committed)s, '
                         'this document %(new)s, %(over)s over budget',
                         line=line.name, budget=line.budget_id.name, planned=money(overrun['planned']),
                         actual=money(overrun['actual']), committed=money(overrun['committed']),
                         new=money(overrun['new']), over=money(overrun['over']))
            texts.append(text)
        if not html:
            return '\n'.join('- %s' % text for text in texts)
        return Markup('<strong>%s</strong><ul class="mb-0">%s</ul>') % (
            _('This document goes over budget'),
            Markup().join(Markup('<li>%s</li>') % text for text in texts))

    # -------------------------------------------------------------------------
    # CONSTRAINTS AND LOCK
    # -------------------------------------------------------------------------

    # budget_id is in the values of every line, so the check also runs on a line
    # created with neither a position nor an analytic account
    @api.constrains('position_id', 'analytic_account_id', 'budget_id')
    def _check_position_or_analytic_account(self):
        for line in self:
            if not line.analytic_account_id and not line.position_id:
                raise ValidationError(
                    _("You have to enter at least a budgetary position or analytic account on a budget line."))

    @api.constrains('date_from', 'date_to', 'budget_id')
    def _check_dates(self):
        for line in self:
            budget = line.budget_id
            if line.date_from > line.date_to:
                raise ValidationError(_('The line "%s" must start before it ends.', line.name))
            if (not (budget.date_from <= line.date_from <= budget.date_to)
                    or not (budget.date_from <= line.date_to <= budget.date_to)):
                raise ValidationError(_(
                    'The period of the line "%s" must be included in the period of the budget.', line.name))

    @api.constrains('planned_amount')
    def _check_planned_amount(self):
        for line in self:
            if line.currency_id.compare_amounts(line.planned_amount, 0.0) < 0:
                raise ValidationError(_(
                    'The planned amount of "%s" must be positive: choose whether the line is an expense or a revenue.',
                    line.name))

    @api.constrains('distribution', 'planned_date', 'date_from', 'date_to')
    def _check_planned_date(self):
        for line in self:
            if line.distribution == 'at_date' and not (
                    line.planned_date and line.date_from <= line.planned_date <= line.date_to):
                raise ValidationError(_('Set a planned date within the period of the line "%s".', line.name))

    @api.constrains('budget_id', 'position_id', 'analytic_account_id', 'budget_type', 'date_from', 'date_to')
    def _check_overlap(self):
        """ Overlapping lines on the same position and analytic account count the same entries twice. """
        for budget in self.budget_id:
            seen = defaultdict(list)
            for line in budget.line_ids.sorted('date_from'):
                key = (line.position_id, line.analytic_account_id, line.budget_type)
                for other in seen[key]:
                    if line.date_from <= other.date_to and other.date_from <= line.date_to:
                        raise ValidationError(_(
                            'The lines "%(line)s" and "%(other)s" overlap: the same entries would be counted twice.',
                            line=line.name, other=other.name))
                seen[key].append(line)

    def _check_budget_is_draft(self):
        if self.env.context.get('budget_force_edit'):
            return
        locked = self.budget_id.filtered(lambda budget: budget.state != 'draft')
        if locked:
            raise UserError(_('Reset the budget "%s" to draft to change its lines.', locked[0].name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_budget_is_draft()
        return lines

    def write(self, vals):
        self._check_budget_is_draft()
        result = super().write(vals)
        if 'budget_id' in vals:
            self._check_budget_is_draft()
        return result

    def unlink(self):
        self._check_budget_is_draft()
        return super().unlink()

    # -------------------------------------------------------------------------
    # ACTIONS
    # -------------------------------------------------------------------------

    def action_open_budget_entries(self):
        self.ensure_one()
        if self.analytic_account_id:
            # if there is an analytic account, then the analytic items are loaded
            action = self.env['ir.actions.act_window']._for_xml_id('analytic.account_analytic_line_action_entries')
            column = self.analytic_account_id.plan_id._column_name()
            action['domain'] = [(column, '=', self.analytic_account_id.id),
                                ('date', '>=', self.date_from),
                                ('date', '<=', self.date_to)]
            if self.position_id:
                action['domain'] += [('general_account_id', 'in', self.position_id.account_ids.ids)]
        else:
            # otherwise the journal entries booked on the accounts of the budgetary position are opened
            action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_moves_all_a')
            action['domain'] = [('account_id', 'in', self.position_id.account_ids.ids),
                                ('date', '>=', self.date_from),
                                ('date', '<=', self.date_to),
                                ('company_id', '=', self.company_id.id),
                                ('parent_state', '=', 'posted')]
        action['domain'] += self._get_ledger_domain()
        return action

    def _get_period_chunks(self, period_months):
        """ Periods of `period_months` calendar months (1: months, 3: quarters) covering the line. """
        self.ensure_one()
        chunks = []
        start = self.date_from
        while start <= self.date_to:
            first_month = start.month - (start.month - 1) % period_months
            period_end = start.replace(month=first_month, day=1) + relativedelta(months=period_months, days=-1)
            end = min(period_end, self.date_to)
            chunks.append((start, end))
            start = end + relativedelta(days=1)
        return chunks

    def _split_by_period(self, period_months):
        """ Replace each line covering several periods by one line per period, the planned amount
        being shared according to the days of each period.

        :return: the new lines
        """
        vals_list = []
        lines_to_replace = self.browse()
        for line in self:
            chunks = line._get_period_chunks(period_months)
            if len(chunks) < 2:
                continue
            lines_to_replace |= line
            total_days = (line.date_to - line.date_from).days + 1
            remaining = line.planned_amount
            for index, (start, end) in enumerate(chunks):
                if index == len(chunks) - 1:
                    amount = remaining
                else:
                    amount = line.currency_id.round(line.planned_amount * ((end - start).days + 1) / total_days)
                    remaining -= amount
                holds_planned_date = bool(line.planned_date) and start <= line.planned_date <= end
                if line.distribution == 'at_date':
                    if not holds_planned_date:
                        continue
                    # the whole amount stays on the period of the planned date
                    amount = line.planned_amount
                vals_list.append({
                    **line.copy_data()[0],
                    'date_from': start,
                    'date_to': end,
                    'planned_amount': amount,
                    'distribution': 'at_date' if line.distribution == 'at_date' and holds_planned_date else 'spread',
                    'planned_date': line.planned_date if holds_planned_date else False,
                })
        lines_to_replace.unlink()
        return self.create(vals_list)

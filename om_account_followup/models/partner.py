import io
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL, html_sanitize
from odoo.tools.misc import format_date, formatLang

FOLLOWUP_STATUSES = [
    ('in_need_of_action', 'Action Needed'),
    ('with_overdue_invoices', 'Overdue'),
    ('promise', 'Promise to Pay'),
    ('excluded', 'Excluded'),
    ('no_action_needed', 'No Overdue'),
]

# the account type of the open items of each kind of statement
STATEMENT_ACCOUNT_TYPES = {
    'customer': 'asset_receivable',
    'vendor': 'liability_payable',
}

# the ageing of the open items, in days overdue
AGEING_BUCKETS = [
    ('not_due', 'Not Due', 0, 0),
    ('1_30', '1-30 Days', 1, 30),
    ('31_60', '31-60 Days', 31, 60),
    ('61_90', '61-90 Days', 61, 90),
    ('over_90', 'Over 90 Days', 91, None),
]

# who sees the follow-ups and statements, which read the journal items as superuser
FOLLOWUP_READ_GROUP = 'account.group_account_invoice'
# who sends the reminders and changes the follow-up of a customer
FOLLOWUP_SEND_GROUP = 'account.group_account_user,account.group_account_manager'
# the groups of the amounts of the customers, as the debit and credit of the contacts
FOLLOWUP_AMOUNT_GROUPS = 'account.group_account_invoice,account.group_account_readonly'

# the follow-up settings of a customer, shared by a company and its branches
FOLLOWUP_SHARED_FIELDS = (
    'followup_excluded', 'followup_exclusion_reason', 'followup_promise_date',
    'followup_promise_amount',
)


class ResPartner(models.Model):
    _inherit = "res.partner"

    # -------------------------------------------------------------------------
    # Fields
    # -------------------------------------------------------------------------

    payment_responsible_id = fields.Many2one(
        'res.users', ondelete='set null',
        string='Follow-up Responsible', tracking=True, copy=False,
        help="The user in charge of collecting the payments of this customer: the manual actions of the "
             "follow-ups are assigned to this user.")
    payment_note = fields.Text(
        'Customer Payment Promise', help="Payment Note", copy=False
    )
    # replaced by the activities of the customer, kept for the history
    payment_next_action = fields.Text('Next Action', copy=False)
    payment_next_action_date = fields.Date('Next Action Date', copy=False)
    unreconciled_aml_ids = fields.One2many(
        'account.move.line', 'partner_id',
        domain=[('full_reconcile_id', '=', False), ('account_id.account_type', '=', 'asset_receivable'),
                ('parent_state', '=', 'posted')]
    )
    latest_followup_date = fields.Date(
        compute='_get_latest', string="Latest Follow-up Date", compute_sudo=True,
        help="Latest date that the follow-up level of the partner was changed"
    )
    latest_followup_level_id = fields.Many2one(
        'followup.line', compute='_get_latest', compute_sudo=True,
        string="Latest Follow-up Level", help="The maximum follow-up level"
    )
    # kept for the customisations of 19.0 that use them: the level is the one above
    latest_followup_level_id_without_lit = fields.Many2one(
        'followup.line', compute='_get_latest', compute_sudo=True,
        string="Latest Follow-up Level without litigation")
    latest_followup_sequence = fields.Integer(
        'Sequence',
        help="Gives the sequence order when displaying a list of follow-up lines.", default=0
    )
    payment_amount_due = fields.Float(
        compute='_get_amounts_and_date', groups=FOLLOWUP_AMOUNT_GROUPS,
        string="Amount Due", search='_payment_due_search'
    )
    payment_amount_overdue = fields.Float(
        compute='_get_amounts_and_date', groups=FOLLOWUP_AMOUNT_GROUPS,
        string="Amount Overdue", search='_payment_overdue_search'
    )
    payment_earliest_due_date = fields.Date(
        compute='_get_amounts_and_date', groups=FOLLOWUP_AMOUNT_GROUPS, string="Worst Due Date",
        search='_payment_earliest_date_search'
    )

    followup_excluded = fields.Boolean(
        string='Excluded from Follow-ups', company_dependent=True, tracking=True,
        help="No reminder is sent to this customer.")
    followup_exclusion_reason = fields.Char(string='Exclusion Reason', company_dependent=True, tracking=True)
    followup_promise_date = fields.Date(
        string='Promised Payment Date', company_dependent=True, tracking=True,
        help="The customer promised to pay by this date: no reminder is sent until then.")
    followup_promise_amount = fields.Float(
        string='Promised Amount', company_dependent=True, tracking=True, digits='Account')
    followup_status = fields.Selection(
        FOLLOWUP_STATUSES, string='Follow-up Status', compute='_compute_followup_status',
        search='_search_followup_status')
    followup_next_date = fields.Date(
        string='Next Reminder', compute='_compute_followup_status',
        help="The day the next reminder is due, from the due dates of the open invoices and the delays of the "
             "follow-up plan.")
    followup_level_due_id = fields.Many2one(
        'followup.line', string='Reminder Due', compute='_compute_followup_status',
        help="The level of the reminder to send now.")
    followup_currency_id = fields.Many2one('res.currency', compute='_compute_followup_currency')
    # in a branch: what the reminders sent from here leave out
    followup_branch_notice = fields.Html(
        compute='_compute_followup_branch_notice', sanitize=False, groups=FOLLOWUP_AMOUNT_GROUPS)

    # -------------------------------------------------------------------------
    # Follow-up engine
    # -------------------------------------------------------------------------

    def _followup_check_access(self, group=FOLLOWUP_READ_GROUP):
        """ Refuse the users outside of the accounting: the methods called from the screens read the journal
        items of the customers as superuser """
        user = self.env.user
        if self.env.su or user._is_superuser() or any(user.has_group(xmlid) for xmlid in group.split(',')):
            return
        raise AccessError(_("Only the accounting users have access to the follow-ups and statements of the "
                            "customers."))

    def _followup_settings(self):
        """ The customer with the follow-up settings of the current company: the ones of its main company, which
        does the follow-ups of its branches """
        root = self.env.company.root_id
        return self if root == self.env.company else self.sudo().with_company(root)

    def _followup_plan(self):
        """ :return: the plan of the customer in the current company: the one of the company """
        self.ensure_one()
        return self.env['followup.followup']._get_default_plan()

    def _followup_state(self, date=None):
        """ Where each customer stands in its follow-up plan, in the current company.

        Each open item has reached a level of the plan (none at first). The next level is due once the item is
        overdue by the delay of that level; the reminder due for the customer is the highest level due among its
        items.

        :return: {partner: {'lines_due': {line: level}, 'level_due': level, 'next_date': date,
                            'amount_due': float, 'amount_overdue': float}}
        """
        date = date or fields.Date.context_today(self)
        company = self.env.company
        lines = self.env['account.move.line'].sudo().search(
            self.env['account.move.line']._followup_open_domain(company, self))
        lines_by_partner = defaultdict(lambda: self.env['account.move.line'].sudo())
        for line in lines:
            lines_by_partner[line.partner_id.id] |= line
        state = {}
        levels_by_plan = {}
        for partner in self:
            plan = partner._followup_plan()
            if plan not in levels_by_plan:
                levels_by_plan[plan] = plan._get_levels() if plan else self.env['followup.line']
            levels = levels_by_plan[plan]
            lines_due = {}
            next_date = False
            amount_due = amount_overdue = 0.0
            for line in lines_by_partner[partner.id]:
                amount_due += line.amount_residual
                if line._followup_due_date() <= date:
                    amount_overdue += line.amount_residual
                if line.amount_residual <= 0:
                    continue
                current = line.followup_line_id if line.followup_line_id in levels else None
                following = levels.filtered(lambda level: not current or level.delay > current.delay)[:1]
                if not following:
                    continue
                due_on = line._followup_due_date() + timedelta(days=following.delay)
                if due_on <= date:
                    # an item late on several levels goes to the highest one reached
                    reached = levels.filtered(
                        lambda level: (not current or level.delay > current.delay)
                        and line._followup_due_date() + timedelta(days=level.delay) <= date)
                    lines_due[line] = reached[-1]
                    due_on = date
                if not next_date or due_on < next_date:
                    next_date = due_on
            level_due = max(lines_due.values(), key=lambda level: level.delay) if lines_due else \
                self.env['followup.line']
            state[partner] = {
                'lines_due': lines_due,
                'level_due': level_due,
                'next_date': next_date,
                'amount_due': amount_due,
                'amount_overdue': amount_overdue,
            }
        return state

    def _followup_status_of(self, values, today):
        self.ensure_one()
        settings = self._followup_settings()
        if settings.followup_excluded:
            return 'excluded'
        if values['amount_due'] <= 0:
            return 'no_action_needed'
        if settings.followup_promise_date and settings.followup_promise_date >= today:
            return 'promise'
        if values['lines_due']:
            return 'in_need_of_action'
        if values['amount_overdue'] > 0:
            return 'with_overdue_invoices'
        return 'no_action_needed'

    @api.depends_context('company')
    def _compute_followup_status(self):
        today = fields.Date.context_today(self)
        partners = self.filtered('id')
        state = partners._followup_state(today)
        for partner in self:
            values = state.get(partner)
            if not values:
                partner.followup_status = 'excluded' if partner._followup_settings().followup_excluded \
                    else 'no_action_needed'
                partner.followup_next_date = False
                partner.followup_level_due_id = False
                continue
            partner.followup_status = partner._followup_status_of(values, today)
            partner.followup_next_date = values['next_date']
            partner.followup_level_due_id = values['level_due']

    def _search_followup_status(self, operator, value):
        return self._followup_search(operator, value, self._followup_status_search)

    def _followup_status_search(self, operator, value):
        if operator not in ('in', '='):
            return NotImplemented
        values = {value} if operator == '=' else set(value)
        companies = self.env.company._followup_scope()
        self.env.flush_all()
        self.env.cr.execute(SQL("""
            SELECT DISTINCT line.partner_id
              FROM account_move_line line
              JOIN account_account account ON account.id = line.account_id
              JOIN account_move move ON move.id = line.move_id
             WHERE line.company_id IN %s
               AND account.account_type = 'asset_receivable'
               AND line.parent_state = 'posted'
               AND NOT line.reconciled
               AND line.amount_residual != 0
               AND line.partner_id IS NOT NULL
               AND NOT COALESCE(move.followup_disputed, FALSE)
        """, tuple(companies.ids)))
        with_items = self.browse([row[0] for row in self.env.cr.fetchall()])
        excluded = self.browse(self._followup_settings().with_context(active_test=False).search(
            [('followup_excluded', '=', True)]).ids)
        today = fields.Date.context_today(self)
        state = with_items._followup_state(today)
        matching = [partner.id for partner in with_items
                    if partner._followup_status_of(state[partner], today) in values]
        if 'excluded' in values:
            matching += excluded.ids
        if 'no_action_needed' in values:
            # the customers with nothing open, unless they are excluded
            return ['|', ('id', 'in', matching), ('id', 'not in', (with_items | excluded).ids)]
        return [('id', 'in', matching)]

    def _followup_elsewhere(self, companies=None):
        """ The open receivable items of the customers in the companies of the group the current company does
        not follow up, read as superuser: a branch user does not see them, only how much they come to.

        :return: {commercial partner id: {company: amount in the currency of the main company}}
        """
        companies = companies if companies is not None else self.env.company._followup_other_companies()
        result = defaultdict(lambda: defaultdict(float))
        if not companies or not self:
            return result
        groups = self.env['account.move.line'].sudo()._read_group([
            ('partner_id', 'in', self.commercial_partner_id.ids),
            ('company_id', 'in', companies.ids),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
            ('amount_residual', '!=', 0),
        ], ['partner_id', 'company_id'], ['amount_residual:sum'])
        for partner, company, amount in groups:
            result[partner.id][company] += amount
        return result

    @api.depends_context('company')
    def _compute_followup_branch_notice(self):
        company = self.env.company
        if not company.parent_id:
            self.followup_branch_notice = False
            return
        main = company.root_id
        elsewhere = self._followup_elsewhere()
        for partner in self:
            notice = Markup('<p class="mb-1">%s</p>') % _(
                "You are working in %(branch)s: the reminders and statements sent from here list only the open "
                "items of %(branch)s.", branch=company.name)
            amounts = elsewhere.get(partner.commercial_partner_id.id)
            total = sum(amounts.values()) if amounts else 0.0
            if amounts and not main.currency_id.is_zero(total):
                notice += Markup('<p class="mb-0">%s</p>') % _(
                    "This customer also has %(amount)s open in %(companies)s. Send the reminder from %(main)s to "
                    "include everything.",
                    amount=formatLang(self.env, total, currency_obj=main.currency_id),
                    companies=', '.join(sorted(company.name for company in amounts)),
                    main=main.name)
            partner.followup_branch_notice = notice

    @api.depends_context('company')
    def _compute_followup_currency(self):
        for partner in self:
            partner.followup_currency_id = self.env.company.root_id.currency_id

    # -------------------------------------------------------------------------
    # Amounts
    # -------------------------------------------------------------------------

    @api.depends_context('company')
    def _get_latest(self):
        companies = self.env.company._followup_scope()
        for partner in self:
            latest_date = False
            latest_level = self.env['followup.line']
            # the items of the branches of the current company count too, selected or not
            for aml in partner.sudo().unreconciled_aml_ids:
                if aml.company_id not in companies:
                    continue
                if aml.followup_line_id and (not latest_level or latest_level.delay < aml.followup_line_id.delay):
                    latest_level = aml.followup_line_id
                if aml.followup_date and (not latest_date or latest_date < aml.followup_date):
                    latest_date = aml.followup_date
            partner.latest_followup_date = latest_date
            partner.latest_followup_level_id = latest_level
            partner.latest_followup_level_id_without_lit = latest_level

    @api.depends_context('company')
    def _get_amounts_and_date(self):
        companies = self.env.company._followup_scope()
        current_date = fields.Date.context_today(self)
        for partner in self:
            worst_due_date = False
            amount_due = amount_overdue = 0.0
            # the items of the branches of the current company count too, selected or not
            for aml in partner.sudo().unreconciled_aml_ids:
                if aml.company_id not in companies or aml.move_id.followup_disputed:
                    continue
                date_maturity = aml.date_maturity or aml.date
                if not worst_due_date or date_maturity < worst_due_date:
                    worst_due_date = date_maturity
                amount_due += aml.result
                if date_maturity <= current_date:
                    amount_overdue += aml.result
            partner.payment_amount_due = amount_due
            partner.payment_amount_overdue = amount_overdue
            partner.payment_earliest_due_date = worst_due_date

    def _followup_search(self, operator, operand, search):
        """ Odoo 17 gives the search methods the operator as written: bring '=', '!='
        and 'not in' down to 'in' and negate the result, as the ORM of 19 does. """
        negate = operator in ('!=', 'not in')
        if operator in ('=', '!='):
            operand = [operand]
        if operator in ('=', '!=', 'not in'):
            operator = 'in'
        domain = search(operator, operand)
        if domain is NotImplemented:
            raise UserError(_('Operator %s is not supported for this search.', operator))
        return ['!', *domain] if negate else domain

    def _followup_having_condition(self, expression, operator, value):
        """ SQL condition comparing the aggregate `expression` to `value`, or
        NotImplemented for operators the ORM can derive (e.g. 'not in'). """
        if operator in ('>', '>=', '<', '<='):
            return SQL("%s %s %s", expression, SQL(operator), value)
        if operator == 'in':
            values = [v for v in value if v is not None and v is not False]
            conditions = []
            if values:
                conditions.append(SQL("%s IN %s", expression, tuple(values)))
            if len(values) != len(value):
                conditions.append(SQL("%s IS NULL", expression))
            if not conditions:
                return SQL("FALSE")
            return SQL("(%s)", SQL(" OR ").join(conditions))
        return NotImplemented

    def _followup_amount_search(self, operator, value, overdue_only):
        if operator == 'in':
            # partners without receivable lines have a zero balance
            value = [v or 0.0 for v in value]
        having = self._followup_having_condition(SQL("SUM(bal2)"), operator, value)
        if having is NotImplemented:
            return NotImplemented
        query = SQL("""
            SELECT pid AS partner_id, SUM(bal2) FROM (
                SELECT
                    CASE WHEN bal IS NOT NULL THEN bal ELSE 0.0 END AS bal2,
                    p.id as pid
                FROM (
                    SELECT
                        (l.debit - l.credit) AS bal,
                        l.partner_id
                    FROM account_move_line l
                    LEFT JOIN account_account a ON a.id = l.account_id
                    JOIN account_move m ON m.id = l.move_id
                    WHERE a.account_type = 'asset_receivable'
                    %s AND l.full_reconcile_id IS NULL
                    AND l.parent_state = 'posted'
                    AND NOT COALESCE(m.followup_disputed, FALSE)
                    AND l.company_id IN %s
                ) AS l
                RIGHT JOIN res_partner p ON p.id = partner_id
            ) AS pl
            GROUP BY pid HAVING %s
        """,
            (SQL("AND COALESCE(l.date_maturity, l.date) <= %s", fields.Date.context_today(self))
             if overdue_only else SQL()),
            tuple(self.env.company._followup_scope().ids),
            having,
        )
        self.env.flush_all()
        self.env.cr.execute(query)
        return [('id', 'in', [x[0] for x in self.env.cr.fetchall()])]

    def _payment_overdue_search(self, operator, operand):
        return self._followup_search(
            operator, operand, lambda op, value: self._followup_amount_search(op, value, overdue_only=True))

    def _payment_earliest_date_search(self, operator, operand):
        return self._followup_search(operator, operand, self._followup_earliest_date_search)

    def _followup_earliest_date_search(self, operator, operand):
        having = self._followup_having_condition(
            SQL("MIN(COALESCE(l.date_maturity, l.date))"), operator, operand)
        if having is NotImplemented:
            return NotImplemented
        self.env.flush_all()
        self.env.cr.execute(SQL("""
            SELECT l.partner_id, %s FROM account_move_line l
            LEFT JOIN account_account a ON a.id = l.account_id
            JOIN account_move m ON m.id = l.move_id
            WHERE a.account_type = 'asset_receivable'
            AND l.company_id IN %s
            AND l.full_reconcile_id IS NULL
            AND l.parent_state = 'posted'
            AND NOT COALESCE(m.followup_disputed, FALSE)
            AND l.partner_id IS NOT NULL
            GROUP BY l.partner_id
        """, having, tuple(self.env.company._followup_scope().ids)))
        rows = self.env.cr.fetchall()
        domain = [('id', 'in', [partner_id for partner_id, matches in rows if matches])]
        if operator == 'in' and any(v is None or v is False for v in operand):
            # partners without open receivable lines have no due date either
            domain = ['|', ('id', 'not in', [partner_id for partner_id, __ in rows])] + domain
        return domain

    def _payment_due_search(self, operator, operand):
        return self._followup_search(
            operator, operand, lambda op, value: self._followup_amount_search(op, value, overdue_only=False))

    # -------------------------------------------------------------------------
    # Open items
    # -------------------------------------------------------------------------

    def _followup_statement_lines(self, date=None, overdue_only=False, statement_type='customer'):
        """ The open items of the partner in the current company and its branches, as printed and emailed.

        :param statement_type: 'customer' for what the partner owes, 'vendor' for what is owed to the partner;
            the amounts are positive when owed
        :return: list of {'currency', 'lines': [...], 'total', 'total_overdue'}
        """
        self.ensure_one()
        date = date or fields.Date.context_today(self)
        company = self.env.company
        partner = self.commercial_partner_id
        sign = -1 if statement_type == 'vendor' else 1
        domain = [
            ('partner_id', '=', partner.id),
            ('company_id', 'in', company._followup_scope().ids),
            ('account_id.account_type', '=', STATEMENT_ACCOUNT_TYPES[statement_type]),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
            ('amount_residual', '!=', 0),
        ]
        lines = self.env['account.move.line'].sudo().search(domain, order='date_maturity, date, id')
        by_currency = defaultdict(list)
        for line in lines:
            overdue = line._followup_due_date() <= date
            if overdue_only and not overdue:
                continue
            foreign = line.currency_id and line.currency_id != company.currency_id
            currency = line.currency_id if foreign else company.currency_id
            move = line.move_id
            by_currency[currency].append({
                'line': line,
                'move': move,
                'name': move.name,
                'ref': move.ref or (line.name if line.name != move.name else ''),
                'date': line.date,
                'date_maturity': line._followup_due_date(),
                'days_overdue': max(line._followup_age(date), 0),
                'amount': sign * (line.amount_currency if foreign else line.balance),
                'residual': sign * (line.amount_residual_currency if foreign else line.amount_residual),
                'overdue': overdue,
                'disputed': move.followup_disputed,
                'portal_url': move.get_portal_url() if move.is_invoice(include_receipts=True) else False,
            })
        result = []
        for currency, items in by_currency.items():
            result.append({
                'currency': currency,
                'lines': items,
                'total': sum(item['residual'] for item in items),
                'total_overdue': sum(item['residual'] for item in items
                                     if item['overdue'] and not item['disputed']),
                'ageing': self._followup_ageing(items),
            })
        return result

    @api.model
    def _followup_ageing(self, items):
        """ :return: [(label, amount)] of the open items by age, the disputed ones left out """
        ageing = []
        for _key, label, low, high in AGEING_BUCKETS:
            amount = sum(
                item['residual'] for item in items
                if not item['disputed'] and item['days_overdue'] >= low
                and (high is None or item['days_overdue'] <= high))
            ageing.append((label, amount))
        return ageing

    def get_followup_table_html(self):
        """ The overdue items of the customer, inserted in the reminder emails """
        self._followup_check_access()
        self.ensure_one()
        partner = self.commercial_partner_id
        followup_table = Markup()
        today = fields.Date.context_today(self)
        for currency_dict in partner._followup_statement_lines(today):
            currency = currency_dict['currency']
            rows = Markup()
            for item in currency_dict['lines']:
                if item['disputed']:
                    continue
                cell = Markup('<td style="padding: 4px 8px; border-bottom: 1px solid #eee;">%s</td>')
                amount_cell = Markup(
                    '<td style="padding: 4px 8px; border-bottom: 1px solid #eee; text-align: right;">%s</td>')
                if item['overdue'] and item['residual'] > 0:
                    cell = Markup('<td style="padding: 4px 8px; border-bottom: 1px solid #eee;"><b>%s</b></td>')
                    amount_cell = Markup('<td style="padding: 4px 8px; border-bottom: 1px solid #eee; '
                                         'text-align: right;"><b>%s</b></td>')
                reference = item['name']
                if item['portal_url']:
                    reference = Markup('<a href="%s">%s</a>') % (
                        partner.get_base_url() + item['portal_url'], item['name'])
                rows += Markup('<tr>%s%s%s%s%s</tr>') % (
                    cell % format_date(self.env, item['date']),
                    cell % reference,
                    cell % (item['ref'] or ''),
                    cell % format_date(self.env, item['date_maturity']),
                    amount_cell % formatLang(self.env, item['residual'], digits=currency.decimal_places),
                )
            if not rows:
                continue
            header = Markup('<th style="padding: 4px 8px; text-align: left; border-bottom: 2px solid #ccc;">%s</th>')
            followup_table += Markup(
                '<table border="0" cellpadding="0" cellspacing="0" width="100%%" style="border-collapse: collapse;">'
                '<tr>%s%s%s%s<th style="padding: 4px 8px; text-align: right; border-bottom: 2px solid #ccc;">'
                '%s (%s)</th></tr>%s</table>'
                '<p style="text-align: right;"><b>%s: %s</b></p>') % (
                header % _("Invoice Date"), header % _("Invoice"), header % _("Reference"),
                header % _("Due Date"), _("Amount Due"), currency.symbol, rows,
                _("Overdue"), formatLang(self.env, currency_dict['total_overdue'], currency_obj=currency))
        return followup_table

    # -------------------------------------------------------------------------
    # Reminders
    # -------------------------------------------------------------------------

    def _followup_level_text(self, date=None):
        """ The message of the level reached by the customer, printed at the top of the statement """
        self.ensure_one()
        level = self.latest_followup_level_id or self.followup_level_due_id
        if not level or not level.description:
            return ''
        date = date or fields.Date.context_today(self)
        return level.with_context(lang=self.lang).description % {
            'partner_name': self.name,
            'date': format_date(self.env, date, lang_code=self.lang),
            'company_name': self.env.company.name,
            'user_signature': self.env.user.name,
        }

    def _followup_email_recipients(self):
        """ The invoicing contacts of the customer, or the customer itself """
        self.ensure_one()
        partner = self.commercial_partner_id
        recipients = partner.child_ids.filtered(lambda child: child.type == 'invoice' and child.email)
        if not recipients and partner.email:
            recipients = partner
        return recipients

    def _followup_overdue_invoices(self):
        self.ensure_one()
        items = self._followup_statement_lines(overdue_only=True)
        return self.env['account.move'].union(*[
            item['move'] for currency in items for item in currency['lines']
            if not item['disputed'] and item['residual'] > 0 and item['move'].is_invoice(include_receipts=True)
        ])

    def _followup_invoice_attachments(self):
        """ The PDF of the overdue invoices, attached to the reminder """
        self.ensure_one()
        attachments = self.env['ir.attachment']
        for invoice in self._followup_overdue_invoices():
            # the invoices of the branches the user has not selected are attached too
            content, _report_type = self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                'account.account_invoices', invoice.ids)
            attachments |= self.env['ir.attachment'].create({
                'name': '%s.pdf' % (invoice.name or _('Invoice')).replace('/', '_'),
                'raw': content,
                'mimetype': 'application/pdf',
                'res_model': 'res.partner',
                'res_id': self.id,
            })
        return attachments

    def _followup_chatter(self):
        """ The customers, to post on and schedule activities on: the follow-ups ask for the right to read
        them only. Posting on a contact in 19.0 asks for the right to edit it, which an accountant may not have.
        """
        self.check_access_rights('read')
        self.check_access_rule('read')
        return self.sudo()

    def _followup_send_email(self, template=None, subject=None, body=None, recipients=None,
                             attach_invoices=False):
        """ Send a reminder email to the customer and keep it in the chatter.

        :return: whether the email could be sent, i.e. the customer has an email address
        """
        self.ensure_one()
        recipients = recipients if recipients is not None else self._followup_email_recipients()
        if not recipients:
            return False
        template = template or self.env.ref(
            'om_account_followup.email_template_om_account_followup_default', raise_if_not_found=False)
        if body is None or subject is None:
            if not template:
                raise UserError(_('Choose the email template of the reminder.'))
            rendered = template.with_context(followup=True)._generate_template(self.ids, ('subject', 'body_html'))
            subject = subject if subject is not None else rendered[self.id].get('subject')
            body = body if body is not None else rendered[self.id].get('body_html')
        # a rendered template, or the body edited in the reminder dialog
        body = body if isinstance(body, Markup) else html_sanitize(body) if body else Markup()
        attachments = self._followup_invoice_attachments() if attach_invoices else self.env['ir.attachment']
        self._followup_chatter().with_context(mail_post_autofollow=False).message_post(
            body=body,
            subject=subject,
            partner_ids=recipients.ids,
            attachment_ids=attachments.ids,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            email_layout_xmlid='mail.mail_notification_light',
        )
        return True

    def _followup_schedule_action(self, level):
        """ The manual action of a level becomes an activity of the responsible """
        self.ensure_one()
        user = self.payment_responsible_id or level.manual_action_responsible_id or self.env.user
        activity_type = self.env.ref('om_account_followup.mail_activity_type_followup')
        existing = self.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type)
        note = level.manual_action_note or level.name
        if existing:
            existing[:1].sudo().write({
                'summary': level.name,
                'note': Markup('%s<br/>%s') % (existing[:1].note or '', note),
                'user_id': user.id,
            })
            return existing[:1]
        return self._followup_chatter().activity_schedule(
            'om_account_followup.mail_activity_type_followup',
            date_deadline=fields.Date.context_today(self),
            summary=level.name,
            note=note,
            user_id=user.id,
        )

    def _followup_process(self, date=None, send_email=None, print_letter=None, template=None, subject=None,
                          body=None, recipients=None, attach_invoices=False, levels=None):
        """ Send the reminders due to the customers: move their open items to the level reached, send the
        email, schedule the manual action and tell which letters to print.

        :param send_email, print_letter: None to follow the level
        :param levels: {partner: level} to force the level of the reminder
        :return: {'emails': int, 'unknown_emails': partners, 'letters': partners, 'actions': partners}
        """
        date = date or fields.Date.context_today(self)
        state = self._followup_state(date)
        result = {'emails': 0, 'unknown_emails': self.browse(), 'letters': self.browse(),
                  'actions': self.browse()}
        for partner in self:
            values = state[partner]
            level = (levels or {}).get(partner) or values['level_due'] or partner.latest_followup_level_id
            for line, line_level in values['lines_due'].items():
                line.sudo().write({'followup_line_id': line_level.id, 'followup_date': date})
            if not level:
                if send_email:
                    if partner._followup_send_email(template, subject, body, recipients, attach_invoices):
                        result['emails'] += 1
                    else:
                        result['unknown_emails'] |= partner
                if print_letter:
                    result['letters'] |= partner
                continue
            if send_email if send_email is not None else level.send_email:
                if partner._followup_send_email(template or level.email_template_id, subject, body, recipients,
                                                attach_invoices):
                    result['emails'] += 1
                else:
                    result['unknown_emails'] |= partner
                    partner._followup_chatter().activity_schedule(
                        'om_account_followup.mail_activity_type_followup',
                        date_deadline=date,
                        summary=_('Reminder not sent'),
                        note=_('The reminder could not be emailed: the customer has no email address.'),
                        user_id=(partner.payment_responsible_id or self.env.user).id,
                    )
            if print_letter if print_letter is not None else level.send_letter:
                result['letters'] |= partner
            if level.manual_action and not self.env.context.get('followup_skip_actions'):
                partner._followup_schedule_action(level)
                result['actions'] |= partner
            partner._followup_chatter().message_post(body=_('Follow-up reminder sent: %s', level.name))
        return result

    # -------------------------------------------------------------------------
    # Legacy entry points, used by the batch processing
    # -------------------------------------------------------------------------

    def do_partner_manual_action(self, partner_ids):
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        for partner in self.browse(partner_ids):
            level = partner.latest_followup_level_id
            if level:
                partner._followup_schedule_action(level)

    def do_partner_print(self, wizard_partner_ids, data):
        """ :param wizard_partner_ids: ids of follow-up statistics by partner """
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        if not wizard_partner_ids:
            return {}
        partners = self.env['followup.stat.by.partner'].browse(wizard_partner_ids).partner_id
        return partners._followup_statement_action()

    def do_partner_mail(self):
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        unknown_mails = 0
        for partner in self:
            level = partner.latest_followup_level_id
            template = level.email_template_id if level and level.send_email else None
            if not partner._followup_send_email(template):
                unknown_mails += 1
                partner._followup_chatter().activity_schedule(
                    'om_account_followup.mail_activity_type_followup',
                    date_deadline=fields.Date.context_today(self),
                    summary=_('Reminder not sent'),
                    note=_('The reminder could not be emailed: the customer has no email address.'),
                    user_id=(partner.payment_responsible_id or self.env.user).id,
                )
        return unknown_mails

    def write(self, vals):
        if vals.get("payment_responsible_id", False):
            for part in self:
                if part.payment_responsible_id != \
                        self.env['res.users'].browse(vals["payment_responsible_id"]):
                    # Find partner_id of user put as responsible
                    responsible_partner_id = self.env["res.users"].browse(
                        vals['payment_responsible_id']).partner_id.id
                    part.message_post(
                        body=Markup("%s <b>%s</b>") % (
                            _("You became responsible to do the next action "
                              "for the payment follow-up of"),
                            part._get_html_link()),
                        message_type='comment',
                        partner_ids=[responsible_partner_id])
        res = super().write(vals)
        shared = {fname: vals[fname] for fname in FOLLOWUP_SHARED_FIELDS if fname in vals}
        if shared:
            # the main company and its branches share the follow-up settings of the customer
            for company in self.env.company._followup_branches() - self.env.company:
                super(ResPartner, self.sudo().with_company(company).with_context(tracking_disable=True)).write(
                    shared)
        return res

    def action_done(self):
        self._followup_check_access()
        return self.write({'payment_next_action_date': False,
                           'payment_next_action': '',
                           'payment_responsible_id': False})

    def do_button_print(self):
        self._followup_check_access()
        self.ensure_one()
        return self.action_followup_print_statement()

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def _followup_statement_action(self, statement_type='customer'):
        return self.env.ref(f'om_account_followup.action_report_{statement_type}_statement').report_action(self)

    def _statement_partners(self, statement_type):
        """ :return: the commercial partners with something open in the statement of the current company """
        self._followup_check_access()
        partners = self.commercial_partner_id
        if not self.env['account.move.line'].sudo().search_count([
            ('partner_id', 'in', partners.ids),
            ('account_id.account_type', '=', STATEMENT_ACCOUNT_TYPES[statement_type]),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
            ('company_id', 'in', self.env.company._followup_scope().ids),
        ], limit=1):
            raise UserError(_("There is nothing open to print in the statement of the current company."))
        return partners

    def action_followup_print_statement(self):
        partners = self._statement_partners('customer')
        for partner in partners:
            partner._followup_chatter().message_post(body=_('Customer statement printed'))
        return partners._followup_statement_action()

    def action_print_vendor_statement(self):
        partners = self._statement_partners('vendor')
        for partner in partners:
            partner._followup_chatter().message_post(body=_('Vendor statement printed'))
        return partners._followup_statement_action('vendor')

    def action_send_customer_statement(self):
        return self._statement_partners('customer')._statement_composer('customer')

    def action_send_vendor_statement(self):
        return self._statement_partners('vendor')._statement_composer('vendor')

    def _statement_composer(self, statement_type):
        """ The email of the statement, with the statement attached, to review before sending """
        template = self.env.ref(f'om_account_followup.email_template_{statement_type}_statement')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Customer Statement') if statement_type == 'customer' else _('Send Vendor Statement'),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_model': 'res.partner',
                'default_res_ids': self.ids,
                'default_template_id': template.id,
                'default_composition_mode': 'comment' if len(self) == 1 else 'mass_mail',
            },
        }

    def action_customer_statement_xlsx(self):
        return self._statement_partners('customer')._statement_xlsx_action('customer')

    def action_vendor_statement_xlsx(self):
        return self._statement_partners('vendor')._statement_xlsx_action('vendor')

    def _statement_xlsx_action(self, statement_type):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/om_account_followup/statement/{statement_type}/xlsx?partner_ids='
                   + ','.join(str(partner_id) for partner_id in self.ids),
            'target': 'download',
        }

    def _statement_xlsx_filename(self, statement_type):
        title = _('Customer Statement') if statement_type == 'customer' else _('Vendor Statement')
        name = self.name if len(self) == 1 else self.env.company.name
        return f'{title} - {name} - {fields.Date.context_today(self)}.xlsx'

    def _statement_xlsx(self, statement_type):
        """ :return: the statements of the partners as an Excel workbook, one sheet per partner """
        import xlsxwriter  # noqa: PLC0415

        today = fields.Date.context_today(self)
        company = self.env.company
        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        bold = workbook.add_format({'bold': True})
        title_format = workbook.add_format({'bold': True, 'font_size': 14})
        header = workbook.add_format({'bold': True, 'bottom': 1, 'bg_color': '#EEEEEE'})
        date_format = workbook.add_format({'num_format': 'yyyy-mm-dd', 'align': 'left'})
        title = _('Customer Statement') if statement_type == 'customer' else _('Vendor Statement')
        used_names = set()
        for partner in self.commercial_partner_id:
            # the sheet names are unique, of 31 characters at most and without []:*?/\
            base_name = ''.join(c for c in partner.name or str(partner.id) if c not in '[]:*?/\\')[:28] or 'Sheet'
            sheet_name, index = base_name, 1
            while sheet_name.lower() in used_names:
                index += 1
                sheet_name = f'{base_name[:31 - len(str(index)) - 1]} {index}'
            used_names.add(sheet_name.lower())
            sheet = workbook.add_worksheet(sheet_name)
            sheet.set_column(0, 0, 12)
            sheet.set_column(1, 2, 22)
            sheet.set_column(3, 3, 12)
            sheet.set_column(4, 7, 15)
            sheet.write(0, 0, title, title_format)
            sheet.write(1, 0, partner.name, bold)
            sheet.write(2, 0, company.name)
            sheet.write(3, 0, _('Date'))
            sheet.write_datetime(3, 1, fields.Datetime.to_datetime(today), date_format)
            row = 5
            groups = partner.with_company(company)._followup_statement_lines(today, statement_type=statement_type)
            if not groups:
                sheet.write(row, 0, _('Nothing is open on this account.'))
            for group in groups:
                currency = group['currency']
                number_format = '#,##0' + ('.' + '0' * currency.decimal_places if currency.decimal_places else '')
                money = workbook.add_format({'num_format': number_format})
                money_bold = workbook.add_format({'bold': True, 'num_format': number_format})
                sheet.write_row(row, 0, [
                    _('Date'), _('Document'), _('Reference'), _('Due Date'), _('Days Overdue'),
                    _('Amount (%s)', currency.name), _('Open Amount (%s)', currency.name), _('Disputed'),
                ], header)
                row += 1
                for item in group['lines']:
                    sheet.write_datetime(row, 0, fields.Datetime.to_datetime(item['date']), date_format)
                    sheet.write(row, 1, item['name'] or '')
                    sheet.write(row, 2, item['ref'] or '')
                    sheet.write_datetime(row, 3, fields.Datetime.to_datetime(item['date_maturity']), date_format)
                    sheet.write_number(row, 4, item['days_overdue'])
                    sheet.write_number(row, 5, item['amount'], money)
                    sheet.write_number(row, 6, item['residual'], money)
                    sheet.write(row, 7, _('Yes') if item['disputed'] else '')
                    row += 1
                sheet.write(row, 5, _('Total Open'), bold)
                sheet.write_number(row, 6, group['total'], money_bold)
                row += 1
                sheet.write(row, 5, _('Overdue'), bold)
                sheet.write_number(row, 6, group['total_overdue'], money_bold)
                row += 2
                for col, (label, amount) in enumerate(group['ageing']):
                    sheet.write(row, col + 1, label, header)
                    sheet.write_number(row + 1, col + 1, amount, money)
                sheet.write(row + 1, 0, _('Ageing'), bold)
                row += 3
        workbook.close()
        return buffer.getvalue()

    def action_followup_send(self):
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Reminder'),
            'res_model': 'followup.send',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_partner_ids': self.commercial_partner_id.ids},
        }

    def action_followup_log_call(self):
        self._followup_check_access()
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Log a Call'),
            'res_model': 'mail.activity',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_res_model_id': self.env['ir.model']._get_id('res.partner'),
                'default_res_id': self.id,
                'default_activity_type_id': self.env.ref('mail.mail_activity_data_call').id,
                'default_summary': _('Payment follow-up call'),
                'default_user_id': (self.payment_responsible_id or self.env.user).id,
            },
        }

    def action_followup_exclude(self):
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        self.write({'followup_excluded': True})

    def action_followup_include(self):
        self._followup_check_access(FOLLOWUP_SEND_GROUP)
        self.write({'followup_excluded': False, 'followup_exclusion_reason': False})

    def action_followup_clear_promise(self):
        self._followup_check_access()
        self.write({'followup_promise_date': False, 'followup_promise_amount': 0.0})

    def action_followup_open_items(self):
        self._followup_check_access()
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Open Items'),
            'res_model': 'account.move.line',
            'view_mode': 'tree',
            'views': [(self.env.ref('om_account_followup.view_followup_open_items').id, 'tree')],
            'domain': [('partner_id', '=', self.commercial_partner_id.id),
                       ('company_id', 'in', self.env.company._followup_scope().ids),
                       ('account_id.account_type', '=', 'asset_receivable'),
                       ('parent_state', '=', 'posted'),
                       ('reconciled', '=', False)],
            'context': {'create': False},
        }

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from .schedule3 import TRADE_PAYABLES, TRADE_RECEIVABLES, category_side

_lt = LazyTranslate(__name__)


class OmL10nInAgeing(models.AbstractModel):
    """The ageing schedule of trade receivables or trade payables that Schedule III asks for in the notes:
    the amounts outstanding for the periods from the due date of payment (the date of the transaction when there
    is none), by kind of dues, at the date of the Balance Sheet and at the end of the previous financial year.

    The schedule takes the open items of the trade receivable (payable) accounts at each date, for the customers
    (vendors) whose balance on the account sits on the Balance Sheet as trade receivables (payables): its total is
    the amount of the Balance Sheet line. A row unfolds into the partners, a figure opens its open items.
    """
    _name = 'om.l10n.in.ageing'
    _inherit = 'om.l10n.in.report'
    _description = 'Indian Ageing Schedule (Schedule III)'

    _report_date_mode = 'as_of'
    # 'receivable' or 'payable'
    _in_side = False

    @api.model
    def _om_choices(self):
        return [self._in_division_choice(), self._in_unit_choice(), self._odr_target_move_choice()]

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty rows"), 'default': False,
                 'help': self.env._("Rows without amount are not shown.")}]

    @api.model
    def _om_name_label(self, options):
        return self.env._("Particulars")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _in_dates(self, options):
        """The two dates of the schedule: the date of the report, the end of the previous financial year."""
        date_to = fields.Date.to_date(options['date_to'])
        previous = self._om_year_dates(date_to)[0] - timedelta(days=1)
        return [date_to, previous]

    @api.model
    def _in_buckets(self):
        """[(key, label, months)]: the periods outstanding from the due date, each up to ``months`` (None for
        the last one), after 'not due'."""
        return []

    @api.model
    def _om_get_columns(self, options):
        columns = [self._in_amount_column(options, 'not_due', self.env._("Not due"))]
        group = self.env._("Outstanding for following periods from due date of payment")
        for key, label, _months in self._in_buckets():
            columns.append(self._in_amount_column(options, key, label, group=group))
        columns.append(self._in_amount_column(options, 'total', self._in_total_label(), optional=False))
        return columns

    @api.model
    def _in_total_label(self):
        return self.env._("Total")

    @api.model
    def _om_subtitle(self, options):
        dates = self._in_dates(options)
        return self.env._("%(division)s. As at %(date)s and %(previous)s. %(unit)s.",
                          division=self._in_division_label(options), date=self._om_format_date(dates[0]),
                          previous=self._om_format_date(dates[1]), unit=self._in_unit_label(options))

    @api.model
    def _in_bucket(self, due, date):
        """The column of an item due on ``due``, at ``date``."""
        if due >= date:
            return 'not_due'
        for key, _label, months in self._in_buckets():
            if months is None or due > date - relativedelta(months=months):
                return key
        return self._in_buckets()[-1][0]

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    @api.model
    def _in_rows(self, options):
        """[(key, label)] of the kinds of dues, in the order of Schedule III."""
        return []

    @api.model
    def _in_row_of(self, options, line, msme, account_category):
        """The row of the open item ``line``."""
        return False

    @api.model
    def _in_trade_categories(self):
        return ()

    @api.model
    def _in_on_side(self, balance):
        """Whether a partner's balance on an account is a trade receivable (payable) of the Balance Sheet."""
        return False

    @api.model
    def _in_sign(self):
        """The sign that shows the dues as positive amounts."""
        return 1

    # ------------------------------------------------------------------
    # Open items
    # ------------------------------------------------------------------

    @api.model
    def _in_trade_accounts(self, mapping):
        """{account: category} of the accounts whose rule is a trade receivable (payable) category."""
        accounts = self.env['account.account']._get_report_accounts([
            ('company_ids', 'in', self._odr_company_ids()),
            ('account_type', 'not in', ('income', 'income_other', 'expense', 'expense_other', 'expense_depreciation',
                                        'expense_direct_cost', 'equity_unaffected', 'off_balance')),
        ])
        result = {}
        for account in accounts:
            rule, _source = mapping.rule(account, self._odr_account_code(account))
            if not isinstance(rule, tuple) and rule in self._in_trade_categories():
                result[account] = rule
        return result

    @api.model
    def _in_schedule(self, options, date, trade_accounts):
        """{row: {'values': {column: amount}, 'partners': {partner id: {'values', 'ids': {column: [ids]}}},
        'ids': {column: [ids]}}} at ``date``."""
        date_str = fields.Date.to_string(date)
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_str})
        if not trade_accounts:
            return {}
        domain = Domain.AND([
            report._odr_domain(options, date_to=date_str),
            [('account_id', 'in', [account.id for account in trade_accounts])],
            report._odr_open_domain(date_str),
        ])
        lines = self.env['account.move.line'].search_fetch(
            list(domain), ['date', 'date_maturity', 'account_id', 'partner_id', 'balance', 'company_id', 'move_id'],
            order='date, id')
        amounts = report._odr_open_amounts(lines, date_str)
        net = {}
        for line in lines:
            group = (line.account_id.id, line.partner_id.id)
            net[group] = net.get(group, 0.0) + amounts[line.id]
        msme = report._in_msme_partners(set(lines.partner_id.ids))
        categories = {account.id: category for account, category in trade_accounts.items()}
        sign = self._in_sign()
        rows = {}
        for line in lines:
            group = (line.account_id.id, line.partner_id.id)
            if not self._in_on_side(net[group]):
                continue
            amount = sign * amounts[line.id]
            if self._om_currency().is_zero(amount):
                continue
            row = self._in_row_of(options, line, line.partner_id.id in msme, categories[line.account_id.id])
            column = self._in_bucket(line.date_maturity or line.date, date)
            entry = rows.setdefault(row, {'values': {}, 'partners': {}, 'ids': {}})
            partner = entry['partners'].setdefault(line.partner_id.id or 0, {'values': {}, 'ids': {}})
            for target in (entry, partner):
                for key in (column, 'total'):
                    target['values'][key] = target['values'].get(key, 0.0) + amount
                    target['ids'].setdefault(key, []).append(line.id)
        return rows

    @api.model
    def _om_compute(self, options):
        mapping = self._in_mapping()
        trade_accounts = self._in_trade_accounts(mapping)
        dates = self._in_dates(options)
        columns = [column['key'] for column in self._om_get_columns(options)]
        tree = []
        cells = {}
        totals = []
        partners = self.env['res.partner']
        for index, date in enumerate(dates):
            schedule = self._in_schedule(options, date, trade_accounts)
            title_id = 'l-d%s' % index
            title = self.env._("As at %s", self._om_format_date(date))
            tree.append(self._odr_node(title_id, title, self._om_line(title_id, title, {}, kind='section')))
            total = dict.fromkeys(columns, 0.0)
            total_ids = {}
            for row_key, label in self._in_rows(options):
                entry = schedule.get(row_key) or {'values': {}, 'partners': {}, 'ids': {}}
                values = {column: entry['values'].get(column, 0.0) for column in columns}
                node_id = 'l-d%s-%s' % (index, row_key)
                children = []
                names = {partner_id: (partners.browse(partner_id).display_name if partner_id
                                      else self.env._("Without partner"))
                         for partner_id in entry['partners']}
                for partner_id, partner_entry in sorted(entry['partners'].items(), key=lambda item: names[item[0]]):
                    child_id = '%s|p-%s' % (node_id, partner_id)
                    child_values = {column: partner_entry['values'].get(column, 0.0) for column in columns}
                    children.append(self._odr_node(child_id, names[partner_id], self._om_line(
                        child_id, names[partner_id], self._in_scale(options, child_values), parent_id=node_id,
                        level=2, kind='detail', drill=True)))
                    for column, ids in partner_entry['ids'].items():
                        cells[(child_id, column)] = ids
                for column, ids in entry['ids'].items():
                    cells[(node_id, column)] = ids
                if options.get('hide_zero') and not children:
                    continue
                for column in columns:
                    total[column] += values[column]
                for column, ids in entry['ids'].items():
                    total_ids.setdefault(column, []).extend(ids)
                tree.append(self._odr_node(node_id, str(label), self._om_line(
                    node_id, str(label), self._in_scale(options, values), level=1, kind='leaf',
                    has_children=bool(children), count=len(children), drill=bool(children)), children))
            total_id = 'l-d%s-total' % index
            tree.append(self._odr_node(total_id, self._in_total_label(), self._om_line(
                total_id, self._in_total_label(), self._in_scale(options, total), level=1, kind='group')))
            for column, ids in total_ids.items():
                cells[(total_id, column)] = ids
            totals.append(total)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {'tree': tree, 'total': False, 'cells': cells, 'totals': totals}

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        ids = data['cells'].get((line_id, column_key))
        if not ids:
            return False
        return self._odr_journal_items_action([('id', 'in', ids)], self._om_report_title())

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'total')

    @api.model
    def _in_extra_notices(self, options):
        return []

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(division)s of the Companies Act 2013: ageing from the due date of payment, or from the date of the "
            "transaction when there is no due date. %(rounding)s",
            division=self._in_division_label(options), rounding=self._in_rounding_note(options))}


class OmL10nInAgeingReceivable(models.AbstractModel):
    _name = 'om.l10n.in.ageing.receivable'
    _inherit = 'om.l10n.in.ageing'
    _description = 'Indian Trade Receivables Ageing Schedule'

    _report_name = 'Trade Receivables Ageing (Schedule III)'
    _report_description = _lt("Trade receivables outstanding by period from the due date, disputed or not.")
    _report_sequence = 63
    _report_icon = 'call_received'
    _in_side = 'receivable'

    @api.model
    def _om_report_title(self):
        return self.env._("Trade Receivables Ageing Schedule")

    @api.model
    def _in_buckets(self):
        return [('lt_6m', self.env._("Less than 6 months"), 6), ('6m_1y', self.env._("6 months - 1 year"), 12),
                ('1_2y', self.env._("1-2 years"), 24), ('2_3y', self.env._("2-3 years"), 36),
                ('gt_3y', self.env._("More than 3 years"), None)]

    @api.model
    def _in_rows(self, options):
        if options.get('division') == 'div2':
            return [
                ('und_good', self.env._("(i) Undisputed Trade receivables - considered good")),
                ('und_sicr', self.env._("(ii) Undisputed Trade Receivables - which have significant increase in "
                                        "credit risk")),
                ('und_impaired', self.env._("(iii) Undisputed Trade Receivables - credit impaired")),
                ('dis_good', self.env._("(iv) Disputed Trade Receivables - considered good")),
                ('dis_sicr', self.env._("(v) Disputed Trade Receivables - which have significant increase in "
                                        "credit risk")),
                ('dis_impaired', self.env._("(vi) Disputed Trade Receivables - credit impaired")),
            ]
        return [
            ('und_good', self.env._("(i) Undisputed Trade receivables - considered good")),
            ('und_doubtful', self.env._("(ii) Undisputed Trade Receivables - considered doubtful")),
            ('dis_good', self.env._("(iii) Disputed Trade Receivables - considered good")),
            ('dis_doubtful', self.env._("(iv) Disputed Trade Receivables - considered doubtful")),
        ]

    @api.model
    def _in_row_of(self, options, line, msme, account_category):
        move = line.move_id
        prefix = 'dis' if move.followup_disputed else 'und'
        quality = move.om_in_credit_quality or 'good'
        if options.get('division') == 'div2':
            return '%s_%s' % (prefix, quality)
        return '%s_%s' % (prefix, 'good' if quality == 'good' else 'doubtful')

    @api.model
    def _in_trade_categories(self):
        return TRADE_RECEIVABLES

    @api.model
    def _in_on_side(self, balance):
        return category_side('trade_receivables', balance) == 'trade_receivables'


class OmL10nInAgeingPayable(models.AbstractModel):
    _name = 'om.l10n.in.ageing.payable'
    _inherit = 'om.l10n.in.ageing'
    _description = 'Indian Trade Payables Ageing Schedule'

    _report_name = 'Trade Payables Ageing (Schedule III)'
    _report_description = _lt("Trade payables outstanding by period from the due date, MSME and others.")
    _report_sequence = 64
    _report_icon = 'call_made'
    _in_side = 'payable'

    @api.model
    def _om_report_title(self):
        return self.env._("Trade Payables Ageing Schedule")

    @api.model
    def _in_buckets(self):
        return [('lt_1y', self.env._("Less than 1 year"), 12), ('1_2y', self.env._("1-2 years"), 24),
                ('2_3y', self.env._("2-3 years"), 36), ('gt_3y', self.env._("More than 3 years"), None)]

    @api.model
    def _in_rows(self, options):
        return [
            ('msme', self.env._("(i) MSME")),
            ('others', self.env._("(ii) Others")),
            ('dis_msme', self.env._("(iii) Disputed dues - MSME")),
            ('dis_others', self.env._("(iv) Disputed dues - Others")),
        ]

    @api.model
    def _in_row_of(self, options, line, msme, account_category):
        split = TRADE_PAYABLES[account_category]
        is_msme = (split[0] if msme else split[1]).endswith('msme')
        row = 'msme' if is_msme else 'others'
        return 'dis_%s' % row if line.move_id.followup_disputed else row

    @api.model
    def _in_trade_categories(self):
        return tuple(TRADE_PAYABLES)

    @api.model
    def _in_on_side(self, balance):
        return balance < 0

    @api.model
    def _in_sign(self):
        return -1

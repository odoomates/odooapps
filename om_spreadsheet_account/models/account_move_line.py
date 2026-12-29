import json
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.spreadsheet.utils.helpers import spreadsheet_safe_batch

CURRENT_ASSETS = ('asset_cash', 'asset_receivable', 'asset_current', 'asset_prepayments')
CURRENT_LIABILITIES = ('liability_payable', 'liability_credit_card', 'liability_current')
INCOME = ('income', 'income_other')
EXPENSES = ('expense', 'expense_direct_cost', 'expense_depreciation', 'expense_other')
EQUITY = ('equity', 'equity_unaffected', 'equity_retained')

# The figures of the finance dashboards: name, account types (none for the taxes), what is added up, and its sign.
# The change of the cash is the opposite of the change of all the other accounts: the operating, investing and
# financing figures share out all of them, so that they add up to the net change. The depreciation is in the
# investing figure, where it cancels the fall of the fixed assets it books.
FIGURES = {
    'cash': ('Bank and Cash', ('asset_cash',), 'balance:sum', 1),
    'cash_in': ('Cash In', ('asset_cash',), 'debit:sum', 1),
    'cash_out': ('Cash Out', ('asset_cash',), 'credit:sum', 1),
    'operating': ('Operating Activities', (
        'asset_receivable', 'asset_current', 'asset_prepayments', *CURRENT_LIABILITIES, *INCOME,
        'expense', 'expense_direct_cost', 'expense_other'), 'balance:sum', -1),
    'investing': ('Investing Activities', (
        'asset_fixed', 'asset_non_current', 'expense_depreciation'), 'balance:sum', -1),
    'financing': ('Financing Activities', ('liability_non_current', *EQUITY), 'balance:sum', -1),
    'current_assets': ('Current Assets', CURRENT_ASSETS, 'balance:sum', 1),
    'quick_assets': ('Bank, Cash and Receivables', ('asset_cash', 'asset_receivable'), 'balance:sum', 1),
    'current_liabilities': ('Current Liabilities', CURRENT_LIABILITIES, 'balance:sum', -1),
    'receivable': ('Receivables', ('asset_receivable',), 'balance:sum', 1),
    'payable': ('Payables', ('liability_payable',), 'balance:sum', -1),
    'liabilities': ('Liabilities', (*CURRENT_LIABILITIES, 'liability_non_current'), 'balance:sum', -1),
    # with the profits not closed into it yet, as on the balance sheet
    'equity': ('Equity', (*EQUITY, *INCOME, *EXPENSES), 'balance:sum', -1),
    'total_income': ('Total Income', INCOME, 'balance:sum', -1),
    'gross_profit': ('Gross Profit', (*INCOME, 'expense_direct_cost'), 'balance:sum', -1),
    'net_profit': ('Net Profit', (*INCOME, *EXPENSES), 'balance:sum', -1),
    'purchases': ('Purchases', ('expense_direct_cost', 'expense'), 'balance:sum', 1),
    'revenue': ('Revenue', ('income',), 'balance:sum', -1),
    'invoiced_revenue': ('Revenue of the Invoices', ('income',), 'balance:sum', -1),
    'credited_revenue': ('Revenue of the Credit Notes', ('income',), 'balance:sum', 1),
    'invoices': ('Invoices', ('income',), 'move_id:count_distinct', 1),
    'spending': ('Spending', EXPENSES, 'balance:sum', 1),
    'cost_of_revenue': ('Cost of Revenue', ('expense_direct_cost',), 'balance:sum', 1),
    'operating_expenses': ('Operating Expenses', ('expense',), 'balance:sum', 1),
    'other_expenses': ('Depreciation and Other', ('expense_depreciation', 'expense_other'), 'balance:sum', 1),
    'output_tax': ('Output Tax', (), 'balance:sum', -1),
    'input_tax': ('Input Tax', (), 'balance:sum', 1),
    'net_tax': ('Net Tax', (), 'balance:sum', -1),
}
FIGURE_MOVE_TYPES = {
    'invoiced_revenue': ('out_invoice', 'out_receipt'),
    'invoices': ('out_invoice', 'out_receipt'),
    'credited_revenue': ('out_refund',),
}
FIGURE_TAX_USES = {
    'output_tax': ('sale',),
    'input_tax': ('purchase',),
    'net_tax': ('sale', 'purchase'),
}

# what the tables of the dashboards are grouped by
GROUPS = {
    'partner': 'partner_id',
    'category': 'product_id.categ_id',
    'salesperson': 'move_id.invoice_user_id',
    'country': 'partner_id.country_id',
    'account': 'account_id',
    'tax': 'tax_line_id',
}


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # Only searched on: the domain of the figures is written once, for the formulas and for the records they open
    om_spreadsheet_figure = fields.Selection(
        [(figure, spec[0]) for figure, spec in FIGURES.items()], string='Dashboard Figure', exportable=False,
        compute='_compute_om_spreadsheet_figure', search='_search_om_spreadsheet_figure')

    def _compute_om_spreadsheet_figure(self):
        # an item counts in several figures
        self.om_spreadsheet_figure = False

    @api.model
    def _search_om_spreadsheet_figure(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return Domain.OR(self._om_spreadsheet_figure_domain(figure) for figure in value if figure in FIGURES)

    @api.model
    def _om_spreadsheet_domain(self, include_unposted=False):
        """ The journal items the formulas of the dashboards count, before the accounts and the dates: those of the
        statutory ledger, the journals without a ledger of their own """
        return Domain([
            ('company_id', 'in', self.env.companies.ids),
            ('journal_id.journal_group_id', '=', False),
            ('parent_state', '!=', 'cancel') if include_unposted else ('parent_state', '=', 'posted'),
        ])

    @api.model
    def _om_spreadsheet_figure_domain(self, figure):
        domain = self._om_spreadsheet_domain()
        account_types = FIGURES[figure][1]
        if account_types:
            domain &= Domain('account_id.account_type', 'in', account_types)
        if figure in FIGURE_MOVE_TYPES:
            domain &= Domain('move_id.move_type', 'in', FIGURE_MOVE_TYPES[figure])
        if figure in FIGURE_TAX_USES:
            domain &= Domain('tax_line_id', 'in', self._om_spreadsheet_tax_ids(FIGURE_TAX_USES[figure]))
            # the tax due on the period: a cash basis tax counts on its payment
            domain &= self._get_tax_exigible_domain()
        return domain

    @api.model
    def _om_spreadsheet_tax_ids(self, tax_uses):
        """ The taxes of these uses, those of a group by the use of the group, without the withholding taxes """
        uses = {}
        for tax in self.env['account.tax'].with_context(active_test=False).search([
            ('type_tax_use', '!=', 'none'), ('company_id', 'parent_of', self.env.companies.ids),
        ]):
            if 'is_withholding_tax' in tax._fields and tax.is_withholding_tax:
                continue
            members = tax.children_tax_ids.filtered(lambda child: child.type_tax_use == 'none') or tax
            uses.update(dict.fromkeys(members.ids, tax.type_tax_use))
        return [tax_id for tax_id, use in uses.items() if use in tax_uses]

    @api.model
    def _om_spreadsheet_dates_domain(self, date_from, date_to):
        domain = Domain.TRUE
        if date_from:
            domain &= Domain('date', '>=', fields.Date.to_date(date_from))
        if date_to:
            domain &= Domain('date', '<=', fields.Date.to_date(date_to))
        return domain

    @api.readonly
    @api.model
    @spreadsheet_safe_batch
    def om_spreadsheet_fetch_balance(self, args_list):
        """ Balances of the OM.ACCOUNT.BALANCE spreadsheet formula, for the companies selected by the user.

        The input list looks like this::

            [{
                account_types: str[],
                date_from: str or False (from the beginning),
                date_to: str or False (up to now),
                include_unposted: bool,
            }]

        The journal items are grouped by account once per period, then summed by type and rounded to the currency
        of the company.
        """
        currency = self.env.company.currency_id
        balances_by_period = {}
        results = []
        for args in args_list:
            date_from = args.get('date_from') or False
            date_to = args.get('date_to') or False
            include_unposted = bool(args.get('include_unposted'))
            period = (date_from, date_to, include_unposted)
            if period not in balances_by_period:
                domain = (self._om_spreadsheet_domain(include_unposted)
                          & self._om_spreadsheet_dates_domain(date_from, date_to))
                balances = {}
                for account, balance in self._read_group(domain, ['account_id'], ['balance:sum']):
                    balances.setdefault(account.account_type, 0.0)
                    balances[account.account_type] += balance
                balances_by_period[period] = balances
            balances = balances_by_period[period]
            results.append({
                'balance': currency.round(
                    sum(balances.get(account_type, 0.0) for account_type in args.get('account_types') or [])),
            })
        return results

    @api.readonly
    @api.model
    @spreadsheet_safe_batch
    def om_spreadsheet_fetch_figures(self, args_list):
        """ Values of the OM.ACCOUNT.FIGURE spreadsheet formula, for the companies selected by the user.

        The input list looks like this::

            [{
                figure: str, a key of FIGURES,
                date_from: str or False (from the beginning),
                date_to: str,
                filters: list, the domain of the filters of the dashboard,
            }]

        The items of a figure are read once, by day, whatever the number of periods asked.
        """
        requests = defaultdict(list)
        for index, args in enumerate(args_list):
            requests[args['figure'], json.dumps(args.get('filters') or [])].append((
                index, fields.Date.to_date(args.get('date_from') or False), fields.Date.to_date(args['date_to'])))
        currency = self.env.company.currency_id
        results = [{'value': 0.0} for _args in args_list]
        for (figure, filters), periods in requests.items():
            if figure not in FIGURES:
                continue
            _name, _account_types, aggregate, sign = FIGURES[figure]
            domain = self._om_spreadsheet_figure_domain(figure) & Domain(json.loads(filters))
            # the periods without a start begin with what is before the first date of all the periods
            first = min([date_from for _index, date_from, _to in periods if date_from]
                        + [date_to + timedelta(days=1) for _index, date_from, date_to in periods if not date_from])
            last = max(date_to for _index, _from, date_to in periods)
            opening = 0.0
            if any(not date_from for _index, date_from, _to in periods):
                [(opening,)] = self._read_group(domain & Domain('date', '<', first), aggregates=[aggregate])
            days = self._read_group(
                domain & self._om_spreadsheet_dates_domain(first, last), ['date:day'], [aggregate])
            for index, date_from, date_to in periods:
                value = sum(amount for day, amount in days if (date_from or first) <= day <= date_to)
                if not date_from:
                    value += opening or 0.0
                # no -0.0
                results[index]['value'] = currency.round(sign * value) + 0.0
        return results

    @api.readonly
    @api.model
    @spreadsheet_safe_batch
    def om_spreadsheet_fetch_top(self, args_list):
        """ Tables of the OM.ACCOUNT.TOP spreadsheet formula, for the companies selected by the user.

        The input list looks like this::

            [{
                figure: str, a key of FIGURES,
                group_by: str, a key of GROUPS,
                date_from: str, date_to: str,
                compare_from: str, compare_to: str,
                limit: int,
                increases: bool, the largest increases against the comparison period instead of the largest values,
                filters: list, the domain of the filters of the dashboard,
            }]

        A row has the name of the group, its value on the period, its share of the total, its value on the
        comparison period and the domain of its journal items. What is over the limit is added up in a last row.
        """
        currency = self.env.company.currency_id
        results = []
        for args in args_list:
            if args['figure'] not in FIGURES or args['group_by'] not in GROUPS:
                results.append({'rows': []})
                continue
            _name, _account_types, aggregate, sign = FIGURES[args['figure']]
            path = GROUPS[args['group_by']]
            domain = self._om_spreadsheet_figure_domain(args['figure']) & Domain(args.get('filters') or [])
            values = defaultdict(lambda: [0.0, 0.0])
            for column, period in enumerate((
                (args['date_from'], args['date_to']), (args['compare_from'], args['compare_to']),
            )):
                for record, amount in self._read_group(
                        domain & self._om_spreadsheet_dates_domain(*period), [path], [aggregate]):
                    values[record][column] = currency.round(sign * amount) + 0.0
            total = sum(value for value, _previous in values.values())
            if args.get('increases'):
                groups = [group for group, (value, previous) in values.items()
                          if currency.compare_amounts(value, previous) > 0]
                groups.sort(key=lambda group: values[group][1] - values[group][0])
            else:
                groups = [group for group, (value, _previous) in values.items() if not currency.is_zero(value)]
                groups.sort(key=lambda group: -values[group][0])
            rows = [{
                'name': self._om_spreadsheet_group_name(args['group_by'], group),
                'value': values[group][0],
                'previous': values[group][1],
                'domain': self._om_spreadsheet_group_domain(path, group),
            } for group in groups[:args['limit']]]
            if not args.get('increases'):
                # the rest, with the groups of the comparison period only: the rows add up to the figure
                others = [amounts for group, amounts in values.items() if group not in groups[:args['limit']]]
                other_value, other_previous = (currency.round(sum(column)) + 0.0 for column in zip(
                    *others, strict=True)) if others else (0.0, 0.0)
                if other_value or other_previous:
                    rows.append({'name': self.env._("Others"), 'value': other_value, 'previous': other_previous,
                                 'domain': False})
            for row in rows:
                row['share'] = row['value'] / total if total else 0.0
            results.append({'rows': rows})
        return results

    @api.model
    def _om_spreadsheet_group_domain(self, path, record):
        field_name, _dot, rest = path.partition('.')
        if record or not rest:
            return [[path, '=', record.id]]
        # no category: a product without one, or no product
        return ['|', [field_name, '=', False], [path, '=', False]]

    @api.model
    def _om_spreadsheet_group_name(self, group_by, record):
        if not record:
            return {
                'partner': self.env._("No partner"),
                'category': self.env._("No product category"),
                'salesperson': self.env._("No salesperson"),
                'country': self.env._("No country"),
                'account': self.env._("No account"),
                'tax': self.env._("No tax"),
            }[group_by]
        # a partner or a salesperson of an entry the user reads may belong to another company
        record = record.sudo()
        if group_by == 'tax' and len(self.env.companies) > 1:
            return '%s (%s)' % (record.name, record.company_id.name)
        return record.display_name

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .syscohada import (
    BORROWING_PREFIXES,
    CASH_FLOW,
    CASH_FLOW_NOTES,
    CASH_FLOW_OF_LINE,
    CASH_FLOW_RULES,
    FIXED_ASSET_LINES,
    TREASURY_LINES,
    longest_prefix,
)

_lt = LazyTranslate(__name__)


def rule_lines(rule):
    """The Bilan lines of a rule (both sides of a rule that changes side), without the column."""
    return [part.partition(':')[0] for part in (rule if isinstance(rule, tuple) else (rule,))]


class OmL10nOhadaCashFlow(models.AbstractModel):
    """Tableau des flux de tresorerie: the cash flow statement of the revised SYSCOHADA, normal system, for a
    period and the same period one year earlier.

    The net cash is the cash - assets less the cash - liabilities of the Bilan (BQ, BR, BS less DQ, DR). Every
    other account gives its movements of the period to one line: the income and expenses to the overall
    self-financing capacity (CAFG), with the depreciation, the provisions and the book value of the fixed assets
    disposed of (the non-cash items); the proceeds of disposals to the receipts from disposals; the balance sheet
    accounts to the line of their Bilan line (inventories, receivables, current liabilities, acquisitions,
    capital, grants, dividends, borrowings and repayments). The flows add up to the change in net cash by
    construction.
    """
    _name = 'om.l10n.ohada.cash.flow'
    _inherit = 'om.l10n.ohada.report'
    _description = 'SYSCOHADA Cash Flow Statement (TFT)'

    _report_name = 'Cash Flow Statement (TFT SYSCOHADA)'
    _report_description = _lt("Cash flows from operating, investing and financing activities (TFT).")
    _report_sequence = 62
    _report_icon = 'payments'

    @api.model
    def _om_report_title(self):
        return self.env._("Cash Flow Statement (TFT SYSCOHADA)")

    @api.model
    def _ohada_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _ohada_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._ohada_periods(options)
        return self._ohada_ref_columns() + [
            {'key': 'n', 'label': self.env._("Year N"), 'type': 'monetary', 'drill': True, 'optional': False,
             'group': self._ohada_period_label(periods[0])},
            {'key': 'n1', 'label': self.env._("Year N-1"), 'type': 'monetary', 'drill': True,
             'group': self._ohada_period_label(periods[1])},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._ohada_periods(options)
        return self.env._("From %(start)s to %(end)s, compared with %(previous)s",
                          start=self._om_format_date(periods[0]['date_from']),
                          end=self._om_format_date(periods[0]['date_to']),
                          previous=self._ohada_period_label(periods[1]))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _ohada_is_treasury(self, rule):
        return all(line in TREASURY_LINES for line in rule_lines(rule))

    @api.model
    def _ohada_flow_line(self, account, rule, code, closing, earnings):
        """The line of the cash flow statement the movements of ``account`` go to, before the splits by side
        (FK/FM, FO/FP/FQ) and of the disposals."""
        if account.account_type == 'equity_unaffected':
            return 'FN'
        if earnings:
            if rule == 'TN':
                return 'FJ' if code.startswith('826') else 'FI'
            if code.startswith('799'):
                return 'FL'
            return 'FA'
        target = longest_prefix(code, CASH_FLOW_RULES)
        if target:
            return target
        if isinstance(rule, tuple):
            rule = rule[0] if closing >= 0 else rule[1]
        line, _sep, column = rule.partition(':')
        if column == 'A' and line in FIXED_ASSET_LINES:
            return 'FA'
        return CASH_FLOW_OF_LINE.get(line, 'FE')

    @api.model
    def _ohada_cash_amounts(self, options, date_from, date_to, mapping):
        """({line: amount}, {line: {part key: part}}, closing net cash, [unmapped accounts]) of the period:
        amounts as cash flows (receipts positive, payments negative), in the currency of the report."""
        opening = fields.Date.to_string(date_from - timedelta(days=1))
        date_from, date_to = fields.Date.to_string(date_from), fields.Date.to_string(date_to)
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        base = report._odr_domain(options)
        Account = self.env['account.account']
        amounts = {}
        parts = {}
        unmapped = []

        def add(line, account, value, name, domain):
            amounts[line] = amounts.get(line, 0.0) + value
            report._ohada_add_part(parts, line, 'acc-%s-%s' % (account.id, len(domain)), name,
                                   {'amount': value}, domain)

        def balances(date):
            sums = report._odr_grouped_sums(base + [('date', '<=', date)], ['account_id'])
            return {key[0]: values['balance'] for key, values in sums.items() if key[0]}

        opening_balances, closing_balances = balances(opening), balances(date_to)
        treasury = {'opening': 0.0, 'closing': 0.0}
        rules = {}
        for account in Account.browse(set(opening_balances) | set(closing_balances)):
            if account.account_type == 'off_balance':
                continue
            code = report._odr_account_code(account)
            rule, source = mapping.rule(account, code)
            rules[account.id] = (rule, code)
            if source == 'type':
                unmapped.append(account)
            if not mapping.is_earnings(account) and self._ohada_is_treasury(rule):
                treasury['opening'] += opening_balances.get(account.id, 0.0)
                treasury['closing'] += closing_balances.get(account.id, 0.0)
        period = base + [('date', '>=', date_from), ('date', '<=', date_to)]
        movements = report._odr_grouped_sums(period, ['account_id'])
        accounts = Account.browse([key[0] for key in movements if key[0]])
        # the entries of disposals: those booking the book value of a fixed asset disposed of (RO)
        disposal_accounts = accounts.filtered(lambda account: account.id in rules and rules[account.id][0] == 'RO')
        disposals = {}
        disposal_moves = []
        if disposal_accounts:
            disposal_moves = self.env['account.move.line'].search_fetch(
                period + [('account_id', 'in', disposal_accounts.ids)], ['move_id']).move_id.ids
            disposal_sums = report._odr_grouped_sums(
                period + [('move_id', 'in', disposal_moves), ('credit', '>', 0)], ['account_id'])
            disposals = {key[0]: values['credit'] for key, values in disposal_sums.items()}
        for account in accounts:
            if account.id not in rules:
                continue
            rule, code = rules[account.id]
            if not mapping.is_earnings(account) and self._ohada_is_treasury(rule):
                continue
            sums = movements[(account.id,)]
            name = report._odr_account_name(account)
            leaf = [('account_id', '=', account.id)]
            line = self._ohada_flow_line(account, rule, code, closing_balances.get(account.id, 0.0),
                                          mapping.is_earnings(account))
            lines = rule_lines(rule) if not isinstance(rule, tuple) else []
            if line in ('FF', 'FG', 'FH') and lines and lines[0] in FIXED_ASSET_LINES and account.id in disposals:
                disposed = disposals[account.id]
                add('FA', account, disposed, name, leaf + [('move_id', 'in', disposal_moves), ('credit', '>', 0)])
                add(line, account, -sums['balance'] - disposed, name,
                    leaf + ['|', ('move_id', 'not in', disposal_moves), ('credit', '=', 0)])
            elif line == 'FK':
                add('FK' if sums['balance'] <= 0 else 'FM', account, -sums['balance'], name, leaf)
            elif line in ('FO', 'FP') and not mapping.is_earnings(account):
                receipts = 'FO' if line == 'FO' and code.startswith(BORROWING_PREFIXES) else 'FP'
                if sums['credit']:
                    add(receipts, account, sums['credit'], name, leaf + [('credit', '>', 0)])
                if sums['debit']:
                    add('FQ', account, -sums['debit'], name, leaf + [('debit', '>', 0)])
            else:
                add(line, account, -sums['balance'], name, leaf)
        return amounts, parts, treasury, unmapped

    @api.model
    def _ohada_part_values(self, index, line_key, part):
        return {'n1' if index else 'n': part['values'].get('amount', 0.0)}

    @api.model
    def _ohada_compute(self, options):
        periods = self._ohada_periods(options)
        mapping = self._ohada_mapping()
        computed = [self._ohada_cash_amounts(options, period['date_from'], period['date_to'], mapping)
                    for period in periods]
        values = {}
        names = {}
        columns = ('n', 'n1')
        for kind, key, label, _level, _extra in CASH_FLOW:
            names[key] = str(label)
            if kind == 'line':
                values[key] = {column: computed[index][0].get(key, 0.0) for index, column in enumerate(columns)}
        for index, column in enumerate(columns):
            values['ZA'][column] = computed[index][2]['opening']
        self._ohada_totals(CASH_FLOW, values, columns)
        return {
            'values': values,
            'names': names,
            'treasury': [treasury for _a, _p, treasury, _u in computed],
            'periods': [{'parts': parts, 'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for period, (_amounts, parts, _t, _u) in zip(periods, computed, strict=False)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _a, _p, _t, unmapped in computed for account in unmapped}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._ohada_compute(options)
        tree = self._ohada_tree(CASH_FLOW, data, options, notes=CASH_FLOW_NOTES)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ohada_extra_notices(self, options):
        data = self._om_compute_cached(options)
        currency = self._om_currency()
        notices = []
        for index, column in enumerate(('n', 'n1')):
            difference = data['values']['ZH'][column] - data['treasury'][index]['closing']
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The net cash at the end of the period differs from the cash accounts by %(amount)s: amounts "
                    "converted from other currencies at different rates.",
                    amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._ohada_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(layout)s Control: net cash at the end of the period = cash - assets less cash - liabilities of the "
            "Bilan. Amounts in %(currency)s.", layout=self._ohada_layout_note(), currency=self._om_currency().name)}

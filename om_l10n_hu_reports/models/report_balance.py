from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .act_c import (
    BALANCE_PREFIXES,
    BALANCE_TYPES,
    IMPAIRMENT_PREFIXES,
    NETTED_PREFIXES,
    OF_WHICH,
    SHARED_PREFIXES,
    SWITCH_ASSET,
    SWITCH_LIABILITY,
    balance_rows,
    is_source,
    line_of,
)

_lt = LazyTranslate(__name__)

COLUMNS = ('current', 'previous')


class OmL10nHuBalanceSheet(models.AbstractModel):
    """The balance sheet of annex 1, version A, of the Accounting Act, at a date and at the end of the previous fiscal
    year, with every item (annual report) or with the letters and the Roman items (simplified annual report).

    Every account lands on one item by its code on the Hungarian chart of accounts. A balance on the wrong side goes
    to the other side (a customer in credit, a supplier in debit, a bank account in overdraft, a tax to reclaim); the
    VAT accounts are one claim or one debt. The income and expenses of the fiscal year are the profit or loss after tax,
    those of earlier years not carried forward by a closing entry yet are in the retained earnings.
    """
    _name = 'om.l10n.hu.balance.sheet'
    _inherit = 'om.l10n.hu.report'
    _description = 'Hungarian Balance Sheet'

    _report_name = 'Balance Sheet (Hungary)'
    _report_description = _lt("Assets, equity and liabilities in version A of annex 1 of the Accounting Act.")
    _report_sequence = 70
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet (Hungary)")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _hu_periods(self, options):
        """The dates of the two columns: the date of the report, the end of the previous fiscal year."""
        date_to = fields.Date.to_date(options['date_to'])
        fiscal_start = self._om_year_dates(date_to)[0]
        previous = fiscal_start - timedelta(days=1)
        return [
            {'date_to': date_to, 'fiscal_start': fiscal_start},
            {'date_to': previous, 'fiscal_start': self._om_year_dates(previous)[0]},
        ]

    @api.model
    def _om_get_columns(self, options):
        periods = self._hu_periods(options)
        return [
            {'key': 'current', 'label': self._om_format_date(periods[0]['date_to']), 'type': 'monetary',
             'drill': True, 'optional': False, 'group': self.env._("Fiscal year")},
            {'key': 'previous', 'label': self._om_format_date(periods[1]['date_to']), 'type': 'monetary',
             'drill': True, 'group': self.env._("Previous year")},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._hu_periods(options)
        return self.env._("As of %(date)s, compared with %(previous)s",
                          date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _hu_placed(self, rows):
        """({row index: item}, [accounts not on the chart], [accounts of several items]) of the balances."""
        codes = [self._odr_account_code(account) or '' for account, _partner, _balance in rows]
        netted = sum(balance for code, (_a, _p, balance) in zip(codes, rows, strict=True)
                     if code.startswith(NETTED_PREFIXES))
        placed, unknown, shared = {}, [], []
        for index, (code, (account, _partner, balance)) in enumerate(zip(codes, rows, strict=True)):
            item = line_of(code, BALANCE_PREFIXES)
            if not item:
                unknown.append(account)
                item = BALANCE_TYPES.get(account.account_type, 'B.II.6')
            group = next((group for prefix, group in SHARED_PREFIXES.items() if code.startswith(prefix)), None)
            if group:
                totals = {}
                for other, (_a, _p, value) in zip(codes, rows, strict=True):
                    if other.startswith(group):
                        line = line_of(other, BALANCE_PREFIXES)
                        totals[line] = totals.get(line, 0.0) + value
                if totals:
                    item = max(totals, key=totals.get)
                    if len(totals) > 1:
                        shared.append(account)
            side = netted if code.startswith(NETTED_PREFIXES) else balance
            if side < 0 and not code.startswith(IMPAIRMENT_PREFIXES):
                item = SWITCH_ASSET.get(item, item)
            elif side > 0:
                item = SWITCH_LIABILITY.get(item, item)
            placed[index] = item
        return placed, unknown, shared

    @api.model
    def _hu_period_amounts(self, options, period):
        """({item: amount}, {item: {part key: part}}, [accounts not on the chart], [accounts of several items]) at the
        end of ``period``, in the currency of the report (at the closing rate of that date). Assets in debit and
        equity and liabilities in credit are positive."""
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        fiscal_start = fields.Date.to_string(period['fiscal_start'])
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        amounts = {}
        parts = {}
        rows = report._hu_balances(base)
        earnings = self.env['account.account'].union(
            [account for account, _partner, _balance in rows if report._hu_is_earnings(account)])
        rows = [row for row in rows if row[0] not in earnings]
        placed, unknown, shared = report._hu_placed(rows)
        for index, (account, partner_id, balance) in enumerate(rows):
            item = placed[index]
            value = -balance if is_source(item) else balance
            amounts[item] = amounts.get(item, 0.0) + value
            key, domain = report._hu_account_part(account, partner_id)
            report._hu_add_part(parts, item, key, report._odr_account_name(account), value, domain)
            if (report._odr_account_code(account) or '').startswith(OF_WHICH.get(item) or ('-',)):
                amounts[item + 'x'] = amounts.get(item + 'x', 0.0) + value
                report._hu_add_part(parts, item + 'x', key, report._odr_account_name(account), value, domain)
        if earnings:
            # the income and expenses of the fiscal year are its profit or loss, those of the years before the
            # retained earnings, less what an entry carried forward from the undistributed profits account
            unaffected = earnings.filtered(lambda account: account.account_type == 'equity_unaffected')
            pl_accounts = earnings - unaffected
            totals = sum(balance for _a, _p, balance in report._hu_balances(
                base + [('account_id', 'in', earnings.ids)]))
            current = sum(balance for _a, _p, balance in report._hu_balances(
                base + [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)]))
            for item, value, key, name, domain in (
                    ('D.VII', -current, 'earnings-current', self.env._("Income and expenses of the fiscal year"),
                     [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)]),
                    ('D.IV', current - totals, 'earnings-previous',
                     self.env._("Earnings of the previous fiscal years, not carried forward yet"),
                     ['|', ('account_id', 'in', unaffected.ids),
                      '&', ('account_id', 'in', pl_accounts.ids), ('date', '<', fiscal_start)])):
                if report._om_currency().is_zero(value):
                    continue
                amounts[item] = amounts.get(item, 0.0) + value
                report._hu_add_part(parts, item, key, name, value, domain)
        return amounts, parts, unknown, shared

    @api.model
    def _hu_compute(self, options):
        periods = self._hu_periods(options)
        computed = [self._hu_period_amounts(options, period) for period in periods]
        rows = balance_rows(options.get('form') == 'simplified')
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, _level, items in rows:
            names[key] = self._hu_label(key)
            if kind == 'title':
                continue
            if kind == 'memo':
                items = [key]
            values[key] = {column: sum(computed[index][0].get(item, 0.0) for item in items)
                           for index, column in enumerate(COLUMNS)}
            if kind in ('line', 'memo'):
                for index in range(2):
                    merged = {}
                    for item in items:
                        for part_key, part in (computed[index][1].get(item) or {}).items():
                            target = merged.setdefault(part_key, {'name': part['name'], 'value': 0.0,
                                                                  'domains': []})
                            target['value'] += part['value']
                            target['domains'] += part['domains']
                    if merged:
                        line_parts[index][key] = merged
        return {
            'rows': [(kind, key, level) for kind, key, level, _items in rows],
            'values': values,
            'names': names,
            'columns': COLUMNS,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'previous': 1},
            'unknown': sorted({account.id for found in computed for account in found[2]}),
            'shared': sorted({account.id for found in computed for account in found[3]}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._hu_compute(options)
        tree = self._hu_tree(data['rows'], data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _hu_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in COLUMNS:
            difference = values['total_assets'][column] - values['total_sources'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The assets and the equity and liabilities differ by %(amount)s.",
                    amount=format_amount(self.env, difference, currency)))
                break
        if data['shared'] and options.get('form') != 'simplified':
            accounts = self.env['account.account'].browse(data['shared'])
            notices.append(self.env._(
                "The chart keeps one depreciation or impairment account for several items: %(accounts)s is on the item "
                "with the largest balance. Split it by hand in the annual report if needed.",
                accounts=', '.join(self._odr_account_name(account) for account in accounts)))
        return notices + self._hu_unknown_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Annex 1, version A, of Act C of 2000 on accounting. Amounts in %(currency)s.",
            currency=self._om_currency().name)}


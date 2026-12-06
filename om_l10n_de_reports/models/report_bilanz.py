from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .hgb import BALANCE_DEPTH, SWITCH_ASSET, SWITCH_LIABILITY, balance_rows

_lt = LazyTranslate(__name__)

COLUMNS = ('current', 'previous')


class OmL10nDeBilanz(models.AbstractModel):
    """Bilanz: the balance sheet of § 266 HGB, assets and equity and liabilities, at a date and at the end of the
    previous fiscal year (§ 265 (2) HGB), as detailed as the size of the company asks (§ 266 (1) HGB: Arabic
    numerals for medium-sized and large companies, letters and Roman numerals for small ones, letters only for
    micro companies).

    Every account lands on its item by the HGB tag the German localization gives it. An account on the wrong side
    for its balance goes to the other side (a customer or a VAT account in credit, a supplier in debit, a bank
    account in overdraft). The income and expenses of the fiscal year are the net income of the year, those of
    earlier years not carried forward by a closing entry yet the profit or loss carried forward.
    """
    _name = 'om.l10n.de.bilanz'
    _inherit = 'om.l10n.de.report'
    _description = 'German Balance Sheet (Bilanz)'

    _report_name = 'Balance Sheet (Bilanz)'
    _report_description = _lt("Assets, equity and liabilities in the layout of § 266 HGB.")
    _report_sequence = 60
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet (Bilanz)")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _de_periods(self, options):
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
        periods = self._de_periods(options)
        return [
            {'key': 'current', 'label': self._om_format_date(periods[0]['date_to']), 'type': 'monetary',
             'drill': True, 'optional': False, 'group': self.env._("Fiscal year")},
            {'key': 'previous', 'label': self._om_format_date(periods[1]['date_to']), 'type': 'monetary',
             'drill': True, 'group': self.env._("Previous year")},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._de_periods(options)
        return self.env._("As of %(date)s, compared with %(previous)s",
                          date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _de_item_of(self, account, balance, tags, neighbours):
        """(item, known) of a balance sheet account with ``balance``: its item, or the item of the other side
        when the balance is on the wrong side."""
        item, known = self._de_balance_item(account, tags, neighbours)
        if item in SWITCH_ASSET and balance < 0:
            item = SWITCH_ASSET[item]
        elif item in SWITCH_LIABILITY and balance > 0:
            item = SWITCH_LIABILITY[item]
        return item, known

    @api.model
    def _de_period_amounts(self, options, period, tags):
        """({item: amount}, {item: {part key: part}}, [accounts without a tag]) at the end of ``period``, in the
        currency of the report (at the closing rate of that date). Assets in debit and equity and liabilities in
        credit are positive."""
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        fiscal_start = fields.Date.to_string(period['fiscal_start'])
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        amounts = {}
        parts = {}
        unknown = []
        earnings = self.env['account.account']
        rows = report._de_balances(base)
        neighbours = report._de_neighbours(self.env['account.account'].union(row[0] for row in rows), tags)
        for account, partner_id, balance in rows:
            if report._de_is_earnings(account):
                earnings |= account
                continue
            item, known = report._de_item_of(account, balance, tags, neighbours)
            if not known:
                unknown.append(account)
            value = -balance if item.startswith('P_') else balance
            amounts[item] = amounts.get(item, 0.0) + value
            key, domain = report._de_account_part(account, partner_id)
            report._de_add_part(parts, item, key, report._odr_account_name(account), value, domain)
        if earnings:
            # the income and expenses of the fiscal year are its net income, those of the years before (not
            # carried forward by a closing entry yet) the profit or loss carried forward
            totals = sum(balance for _a, _p, balance in report._de_balances(
                base + [('account_id', 'in', earnings.ids)]))
            current = sum(balance for _a, _p, balance in report._de_balances(
                base + [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]))
            for item, value, key, name, domain in (
                    ('P_A_V', -current, 'earnings-current', self.env._("Income and expenses of the fiscal year"),
                     [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]),
                    ('P_A_IV', current - totals, 'earnings-previous',
                     self.env._("Earnings of the previous fiscal years, not carried forward yet"),
                     [('account_id', 'in', earnings.ids), ('date', '<', fiscal_start)])):
                if report._om_currency().is_zero(value):
                    continue
                amounts[item] = amounts.get(item, 0.0) + value
                report._de_add_part(parts, item, key, name, value, domain)
        return amounts, parts, unknown

    @api.model
    def _de_compute(self, options):
        periods = self._de_periods(options)
        tags = self._de_tags()
        computed = [self._de_period_amounts(options, period, tags) for period in periods]
        rows = balance_rows(BALANCE_DEPTH[options.get('size') or 'large'])
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, _level, items in rows:
            names[key] = self._de_label(key)
            if kind == 'title':
                continue
            values[key] = {column: sum(computed[index][0].get(item, 0.0) for item in items)
                           for index, column in enumerate(COLUMNS)}
            if kind == 'line':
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
            'unknown': sorted({account.id for _a, _p, unknown in computed for account in unknown}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._de_compute(options)
        tree = self._de_tree(data['rows'], data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _de_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in COLUMNS:
            difference = values['total_assets'][column] - values['total_liabilities'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The assets and the equity and liabilities differ by %(amount)s.",
                    amount=format_amount(self.env, difference, currency)))
                break
        for column in COLUMNS:
            if currency.compare_amounts(values['P_A'][column], 0.0) < 0:
                notices.append(self.env._(
                    "The equity is negative: § 268 (3) HGB asks to show the deficit not covered by equity as the "
                    "last item of the assets."))
                break
        return notices + self._de_unknown_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Layout of § 266 HGB. Amounts in %(currency)s.", currency=self._om_currency().name)}


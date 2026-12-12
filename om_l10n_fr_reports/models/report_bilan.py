from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .pcg import ASSET_LINES, BILAN_ASSETS, BILAN_LIABILITIES, LIABILITY_LINES, PARTNER_PREFIXES, bilan_target

_lt = LazyTranslate(__name__)


class OmL10nFrBilan(models.AbstractModel):
    """Bilan: the balance sheet in the layout of the Plan Comptable General (ANC regulation 2014-03, basic
    system), assets gross, depreciation and net, equity and liabilities, at a date and at the end of the
    previous fiscal year.

    Every account of classes 1 to 5 lands on one line by the prefix of its code; the accounts that change side
    with their balance (banks, VAT, current accounts...) go to the assets when in debit and to the liabilities
    when in credit, the customers and suppliers partner by partner. The income and expense of the fiscal year
    are the profit or loss of the year; those of the fiscal years before, not allocated yet, the retained
    earnings. Both sides add up to the same total.
    """
    _name = 'om.l10n.fr.bilan'
    _inherit = 'om.l10n.fr.report'
    _description = 'French Balance Sheet (Bilan)'

    _report_name = 'Balance Sheet (Bilan)'
    _report_description = _lt("Assets and liabilities in the layout of the French chart of accounts.")
    _report_sequence = 50
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet (Bilan)")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _fr_periods(self, options):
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
        periods = self._fr_periods(options)
        group_n = self.env._("Year N (%s)", self._om_format_date(periods[0]['date_to']))
        group_n1 = self.env._("Year N-1 (%s)", self._om_format_date(periods[1]['date_to']))
        return [
            {'key': 'gross', 'label': self.env._("Gross"), 'type': 'monetary', 'group': group_n, 'drill': True,
             'help': self.env._("Assets before depreciation and impairment.")},
            {'key': 'depreciation', 'label': self.env._("Depreciation, impairment"), 'type': 'monetary',
             'group': group_n, 'drill': True},
            {'key': 'net', 'label': self.env._("Net"), 'type': 'monetary', 'group': group_n, 'drill': True,
             'optional': False},
            {'key': 'net_n1', 'label': self.env._("Net"), 'type': 'monetary', 'group': group_n1, 'drill': True},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._fr_periods(options)
        return self.env._("As of %(date)s, compared with %(previous)s",
                          date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _fr_period_amounts(self, options, period):
        """({line: {column: amount}}, {line: {part key: part}}, [accounts out of the chart]) at the end of
        ``period``, in the currency of the report (at the closing rate of that date)."""
        report = self._om_prepare({**options, 'date_from': False, 'date_to': fields.Date.to_string(period['date_to'])})
        date_to = fields.Date.to_string(period['date_to'])
        fiscal_start = fields.Date.to_string(period['fiscal_start'])
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        amounts = {}
        parts = {}
        unknown = []
        earnings = self.env['account.account']
        for account, partner_id, balance in report._fr_balances(base, PARTNER_PREFIXES):
            if report._fr_is_earnings(account):
                earnings |= account
                continue
            code = report._odr_account_code(account)
            line, column, known = bilan_target(code, balance)
            if not known:
                unknown.append(account)
            value = -balance if column in ('depreciation', 'amount') else balance
            bucket = amounts.setdefault(line, {})
            bucket[column] = bucket.get(column, 0.0) + value
            key, domain = report._fr_account_part(account, partner_id)
            report._fr_add_part(parts, line, key, report._odr_account_name(account), {column: value}, domain)
        if earnings:
            # the income and expense of the fiscal year are its result, those of the years before (not
            # allocated by a closing entry yet) the retained earnings
            totals = {account: balance for account, _p, balance in report._fr_balances(
                base + [('account_id', 'in', earnings.ids)])}
            current = {account: balance for account, _p, balance in report._fr_balances(
                base + [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)])}
            current_total = sum(current.values())
            previous_total = sum(totals.values()) - current_total
            current_name = self.env._("Income and expenses of the fiscal year")
            previous_name = self.env._("Earnings of the previous fiscal years, not allocated yet")
            for line, value, key, name, domain in (
                    ('result', -current_total, 'earnings-current', current_name,
                     [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]),
                    ('retained', -previous_total, 'earnings-previous', previous_name,
                     [('account_id', 'in', earnings.ids), ('date', '<', fiscal_start)])):
                if report._om_currency().is_zero(value):
                    continue
                bucket = amounts.setdefault(line, {})
                bucket['amount'] = bucket.get('amount', 0.0) + value
                report._fr_add_part(parts, line, key, name, {'amount': value}, domain)
        return amounts, parts, unknown

    @api.model
    def _fr_line_values(self, line, period_amounts):
        """The values of a line in the columns of the report, from its amounts in each period."""
        current = period_amounts[0].get(line) or {}
        previous = period_amounts[1].get(line) or {}
        if line in LIABILITY_LINES:
            return {'gross': False, 'depreciation': False, 'net': current.get('amount', 0.0),
                    'net_n1': previous.get('amount', 0.0)}
        gross, depreciation = current.get('gross', 0.0), current.get('depreciation', 0.0)
        return {'gross': gross, 'depreciation': depreciation, 'net': gross - depreciation,
                'net_n1': previous.get('gross', 0.0) - previous.get('depreciation', 0.0)}

    @api.model
    def _fr_part_values(self, index, line_key, part):
        values = part['values']
        if index:
            return {'net_n1': values.get('gross', 0.0) - values.get('depreciation', 0.0) - values.get('amount', 0.0)
                    if line_key in ASSET_LINES else values.get('amount', 0.0)}
        if line_key in LIABILITY_LINES:
            return {'net': values.get('amount', 0.0)}
        gross, depreciation = values.get('gross', 0.0), values.get('depreciation', 0.0)
        return {'gross': gross, 'depreciation': depreciation, 'net': gross - depreciation}

    @api.model
    def _fr_compute(self, options):
        periods = self._fr_periods(options)
        computed = [self._fr_period_amounts(options, period) for period in periods]
        period_amounts = [amounts for amounts, _parts, _unknown in computed]
        values = {}
        names = {}
        for rows in (BILAN_ASSETS, BILAN_LIABILITIES):
            for kind, key, label, _level, extra in rows:
                names[key] = str(label)
                if kind == 'line':
                    values[key] = self._fr_line_values(key, period_amounts)
                elif kind == 'total':
                    total = {}
                    for column in ('gross', 'depreciation', 'net', 'net_n1'):
                        amounts = [values[item][column] for item in extra if values[item][column] is not False]
                        total[column] = sum(amounts) if amounts else False
                    values[key] = total
        return {
            'values': values,
            'names': names,
            'periods': [{'parts': parts, 'domain': [('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for period, (_amounts, parts, _unknown) in zip(periods, computed, strict=False)],
            'column_periods': {'net_n1': 1},
            'unknown': sorted({account.id for _a, _p, unknown in computed for account in unknown}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._fr_compute(options)
        tree = self._fr_tree(BILAN_ASSETS + BILAN_LIABILITIES, data, options, self._om_get_columns(options))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _fr_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in ('net', 'net_n1'):
            if not currency.is_zero(values['total_assets'][column] - values['total_liabilities'][column]):
                notices.append(self.env._(
                    "The assets and the liabilities differ by %(amount)s: check the accounts out of the chart.",
                    amount=format_amount(self.env, values['total_assets'][column] - values['total_liabilities'][column],
                                         currency)))
                break
        if data['unknown']:
            accounts = self.env['account.account'].browse(data['unknown'])
            notices.append(self.env._(
                "Accounts out of the French chart of accounts, shown in other receivables or other liabilities "
                "by their balance: %(accounts)s.",
                accounts=', '.join(self._odr_account_name(account) for account in accounts)))
        return notices

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Layout of the Plan Comptable Général (ANC regulation 2014-03), basic system. Amounts in %(currency)s.",
            currency=self._om_currency().name)}

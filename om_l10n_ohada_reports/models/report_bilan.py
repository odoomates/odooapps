from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .syscohada import BILAN_ASSETS, BILAN_LIABILITIES, LIABILITY_LINES, bilan_side

_lt = LazyTranslate(__name__)

COLUMNS = ('gross', 'depreciation', 'net', 'net_n1')


class OmL10nOhadaBilan(models.AbstractModel):
    """Bilan: the balance sheet of the revised SYSCOHADA, normal system: assets gross, depreciation and impairment,
    net, equity and liabilities, at a date and at the end of the previous fiscal year, with the REF and the note
    of each line.

    Every account of classes 1 to 5 lands on one line (see OmOhadaMapping); the accounts that change side with
    their balance (banks, taxes, sundry debtors and creditors...) go to the assets when in debit and to the
    liabilities when in credit, the customers and suppliers partner by partner. The income and expense of the
    fiscal year are the net result of the year (CJ); those of the fiscal years before, not allocated yet, the
    retained earnings (CH). Both sides add up to the same total.
    """
    _name = 'om.l10n.ohada.bilan'
    _inherit = 'om.l10n.ohada.report'
    _description = 'SYSCOHADA Balance Sheet (Bilan)'

    _report_name = 'Balance Sheet (Bilan SYSCOHADA)'
    _report_description = _lt("Assets, equity and liabilities in the layout of the revised SYSCOHADA.")
    _report_sequence = 60
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet (Bilan SYSCOHADA)")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _ohada_periods(self, options):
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
        periods = self._ohada_periods(options)
        group_n = self.env._("Year N (%s)", self._om_format_date(periods[0]['date_to']))
        group_n1 = self.env._("Year N-1 (%s)", self._om_format_date(periods[1]['date_to']))
        return self._ohada_ref_columns() + [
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
        periods = self._ohada_periods(options)
        return self.env._("As of %(date)s, compared with %(previous)s",
                          date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _ohada_bilan_amounts(self, options, date_to, fiscal_start, mapping):
        """({line: {column: amount}}, {line: {part key: part}}, [unmapped accounts]) at ``date_to``, in the
        currency of the report (at the closing rate of that date). Columns: 'gross' and 'depreciation' of an
        asset line, 'amount' of a liability line."""
        date_to = fields.Date.to_string(date_to)
        fiscal_start = fields.Date.to_string(fiscal_start)
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        amounts = {}
        parts = {}
        unmapped = []
        earnings = self.env['account.account']
        for account, partner_id, balance in report._ohada_balances(base, mapping):
            if mapping.is_earnings(account):
                earnings |= account
                continue
            rule, source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unmapped.append(account)
            line, column = bilan_side(rule, balance)
            value = -balance if column in ('depreciation', 'amount') else balance
            bucket = amounts.setdefault(line, {})
            bucket[column] = bucket.get(column, 0.0) + value
            key, domain = report._ohada_account_part(account, partner_id)
            report._ohada_add_part(parts, line, key, report._odr_account_name(account), {column: value}, domain)
        if earnings:
            # the income and expense of the fiscal year are its net result, those of the years before (not
            # allocated by a closing entry yet) the retained earnings
            totals = sum(balance for _a, _p, balance in report._ohada_balances(
                base + [('account_id', 'in', earnings.ids)], mapping, split=False))
            current = sum(balance for _a, _p, balance in report._ohada_balances(
                base + [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)], mapping, split=False))
            current_name = self.env._("Income and expenses of the fiscal year")
            previous_name = self.env._("Earnings of the previous fiscal years, not allocated yet")
            for line, value, key, name, domain in (
                    ('CJ', -current, 'earnings-current', current_name,
                     [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]),
                    ('CH', current - totals, 'earnings-previous', previous_name,
                     [('account_id', 'in', earnings.ids), ('date', '<', fiscal_start)])):
                if report._om_currency().is_zero(value):
                    continue
                bucket = amounts.setdefault(line, {})
                bucket['amount'] = bucket.get('amount', 0.0) + value
                report._ohada_add_part(parts, line, key, name, {'amount': value}, domain)
        return amounts, parts, unmapped

    @api.model
    def _ohada_line_values(self, line, period_amounts):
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
    def _ohada_part_values(self, index, line_key, part):
        values = part['values']
        if index:
            return {'net_n1': values.get('gross', 0.0) - values.get('depreciation', 0.0) + values.get('amount', 0.0)}
        if line_key in LIABILITY_LINES:
            return {'net': values.get('amount', 0.0)}
        gross, depreciation = values.get('gross', 0.0), values.get('depreciation', 0.0)
        return {'gross': gross, 'depreciation': depreciation, 'net': gross - depreciation}

    @api.model
    def _ohada_compute(self, options):
        periods = self._ohada_periods(options)
        mapping = self._ohada_mapping()
        computed = [self._ohada_bilan_amounts(options, period['date_to'], period['fiscal_start'], mapping)
                    for period in periods]
        period_amounts = [amounts for amounts, _parts, _unmapped in computed]
        values = {}
        names = {}
        rows = BILAN_ASSETS + BILAN_LIABILITIES
        for kind, key, label, _level, _extra in rows:
            names[key] = str(label)
            if kind == 'line':
                values[key] = self._ohada_line_values(key, period_amounts)
        self._ohada_totals(rows, values, COLUMNS)
        return {
            'values': values,
            'names': names,
            'periods': [{'parts': parts, 'domain': [('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for period, (_amounts, parts, _unmapped) in zip(periods, computed, strict=False)],
            'column_periods': {'gross': 0, 'depreciation': 0, 'net': 0, 'net_n1': 1},
            'unmapped': sorted({account.id for _a, _p, unmapped in computed for account in unmapped}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._ohada_compute(options)
        tree = self._ohada_tree(BILAN_ASSETS + BILAN_LIABILITIES, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ohada_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in ('net', 'net_n1'):
            difference = values['BZ'][column] - values['DZ'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The assets and the liabilities differ by %(amount)s.",
                    amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._ohada_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(layout)s Amounts in %(currency)s.", layout=self._ohada_layout_note(),
                                   currency=self._om_currency().name)}


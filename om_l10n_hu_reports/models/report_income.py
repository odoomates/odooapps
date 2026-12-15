from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .act_c import (
    EXPENSE_LINES,
    FUNCTIONAL_PREFIXES,
    INCOME_PREFIXES,
    INCOME_TYPES,
    OF_WHICH,
    RESULTS,
    income_rows,
    line_of,
)

_lt = LazyTranslate(__name__)

COLUMNS = ('current', 'previous')


class OmL10nHuIncomeStatement(models.AbstractModel):
    """The income statement of annex 2 of the Accounting Act (total cost method) for a period and the same period one
    year earlier, with every line (annual report) or with the letters and the Roman items (simplified annual report).
    The income and expense accounts land on one line by their code on the Hungarian chart of accounts.
    """
    _name = 'om.l10n.hu.income.statement'
    _inherit = 'om.l10n.hu.report'
    _description = 'Hungarian Income Statement'

    _report_name = 'Income Statement (Hungary)'
    _report_description = _lt("Income and expenses by the total cost method, annex 2 of the Accounting Act.")
    _report_sequence = 71
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Income Statement (Hungary)")

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _hu_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _hu_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._hu_periods(options)
        return [
            {'key': 'current', 'label': self.env._("Fiscal year"), 'type': 'monetary', 'drill': True,
             'optional': False, 'group': self._hu_period_label(periods[0])},
            {'key': 'previous', 'label': self.env._("Previous year"), 'type': 'monetary', 'drill': True,
             'group': self._hu_period_label(periods[1])},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._hu_periods(options)
        return self.env._("From %(start)s to %(end)s, compared with %(previous)s",
                          start=self._om_format_date(periods[0]['date_from']),
                          end=self._om_format_date(periods[0]['date_to']),
                          previous=self._hu_period_label(periods[1]))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _hu_period_parts(self, options, period):
        """({line: {part key: part}}, [accounts not on the chart], [functional accounts]) of ``period``."""
        date_from = fields.Date.to_string(period['date_from'])
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        parts, unknown, functional = {}, [], []
        for account, _partner, balance in report._hu_balances(
                report._odr_domain(options, date_from=date_from, date_to=date_to), flow=True):
            if account.internal_group not in ('income', 'expense'):
                continue
            code = report._odr_account_code(account) or ''
            line = line_of(code, INCOME_PREFIXES)
            if not line:
                unknown.append(account)
                line = INCOME_TYPES.get(account.account_type) or (
                    'III' if account.internal_group == 'income' else 'VII')
            if code.startswith(FUNCTIONAL_PREFIXES):
                functional.append(account)
            value = balance if line in EXPENSE_LINES else -balance
            key, domain = report._hu_account_part(account, None)
            name = report._odr_account_name(account)
            report._hu_add_part(parts, line, key, name, value, domain)
            if code.startswith(OF_WHICH.get(line) or ('-',)):
                report._hu_add_part(parts, line + 'x', key, name, value, domain)
        return parts, unknown, functional

    @api.model
    def _hu_compute(self, options):
        periods = self._hu_periods(options)
        computed = [self._hu_period_parts(options, period) for period in periods]
        rows = income_rows(options.get('form') == 'simplified')
        values = {}
        line_parts = [{}, {}]
        for kind, key, _level, lines in rows:
            if kind == 'total':
                values[key] = {column: sum(sign * values[other][column] for other, sign in RESULTS[key].items())
                               for column in COLUMNS}
                continue
            lines = [key] if kind == 'memo' else lines
            merged = [{part_key: part for line in lines for part_key, part in (found[0].get(line) or {}).items()}
                      for found in computed]
            values[key] = {column: sum(part['value'] for part in merged[index].values())
                           for index, column in enumerate(COLUMNS)}
            if kind != 'group':
                for index in range(len(COLUMNS)):
                    line_parts[index][key] = merged[index]
        return {
            'rows': [(kind, key, level) for kind, key, level, _lines in rows],
            'values': values,
            'names': {key: self._hu_label(key) for _kind, key, _level, _lines in rows},
            'columns': COLUMNS,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'previous': 1},
            'unknown': sorted({account.id for found in computed for account in found[1]}),
            'functional': sorted({account.id for found in computed for account in found[2]}),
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
        if data['functional']:
            accounts = self.env['account.account'].browse(data['functional'])
            notices.append(self.env._(
                "%(accounts)s belong to the turnover cost method; they are under VII. Other expenses here. Check that "
                "the "
                "same costs are not booked in class 5 too.",
                accounts=', '.join(self._odr_account_name(account) for account in accounts)))
        return notices + self._hu_unknown_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Annex 2 of Act C of 2000 on accounting, total cost method. Amounts in %(currency)s.",
            currency=self._om_currency().name)}

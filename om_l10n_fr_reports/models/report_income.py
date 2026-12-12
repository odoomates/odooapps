from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .pcg import INCOME_LAYOUTS, REFORM_2025, REFORM_2025_START, income_target

_lt = LazyTranslate(__name__)


class OmL10nFrIncomeStatement(models.AbstractModel):
    """Compte de resultat: the income statement by nature in the layout of the Plan Comptable General (ANC
    regulation 2014-03, basic system): operating, financial and exceptional income and expenses, employee
    profit-sharing, income tax and the profit or loss, for a period and the same period one year earlier.

    The fiscal years beginning on or after 1 January 2025 follow the layout of ANC regulation 2022-06, the year
    before in the same layout as the comparative; the earlier fiscal years keep the layout of regulation 2014-03.

    The accounts of classes 6 and 7 land on their line by the prefix of their code; an income or expense account
    out of the chart on the other income or other expenses line (the exchange difference accounts of the company
    on the exchange difference lines).
    """
    _name = 'om.l10n.fr.income.statement'
    _inherit = 'om.l10n.fr.report'
    _description = 'French Income Statement (Compte de résultat)'

    _report_name = 'Income Statement (Compte de résultat)'
    _report_description = _lt("Income and expenses by nature in the layout of the French chart of accounts.")
    _report_sequence = 51
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Income Statement (Compte de résultat)")

    @api.model
    def _fr_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _fr_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._fr_periods(options)
        return [
            {'key': 'n', 'label': self.env._("Year N"), 'type': 'monetary', 'drill': True, 'optional': False,
             'group': self._fr_period_label(periods[0])},
            {'key': 'n1', 'label': self.env._("Year N-1"), 'type': 'monetary', 'drill': True,
             'group': self._fr_period_label(periods[1])},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._fr_periods(options)
        return self.env._("From %(start)s to %(end)s, compared with %(previous)s",
                          start=self._om_format_date(periods[0]['date_from']),
                          end=self._om_format_date(periods[0]['date_to']),
                          previous=self._fr_period_label(periods[1]))

    @api.model
    def _fr_layout(self, options):
        """The layout of the statement: REFORM_2025 for a fiscal year beginning on or after 1 January 2025 (ANC
        regulation 2022-06), False before."""
        fiscal_start = self._om_year_dates(fields.Date.to_date(options['date_from']))[0]
        return REFORM_2025 if fiscal_start >= date(*REFORM_2025_START) else False

    @api.model
    def _fr_income_line(self, account, layout=False):
        """(line, known) of an income or expense account."""
        line, known = income_target(self._odr_account_code(account), layout)
        if line:
            return line, known
        companies = self._odr_companies()
        if account in companies.income_currency_exchange_account_id:
            return 'fin_exchange_gains', True
        if account in companies.expense_currency_exchange_account_id:
            return 'fin_exchange_losses', True
        return ('other_income' if account.internal_group == 'income' else 'other_expenses'), False

    @api.model
    def _fr_in_statement(self, account):
        return self._fr_is_earnings(account) and account.account_type != 'equity_unaffected'

    @api.model
    def _fr_period_amounts(self, options, period):
        """({line: amount}, {line: {part key: part}}, [accounts out of the chart]) of ``period``, in the currency
        of the report (month by month at the average rate)."""
        date_from = fields.Date.to_string(period['date_from'])
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        layout = self._fr_layout(options)
        lines = INCOME_LAYOUTS[layout][2]
        amounts = {}
        parts = {}
        unknown = []
        for account, _partner, balance in report._fr_balances(domain, flow=True):
            if not report._fr_in_statement(account):
                continue
            line, known = report._fr_income_line(account, layout)
            if not known:
                unknown.append(account)
            value = -balance if lines[line] > 0 else balance
            amounts[line] = amounts.get(line, 0.0) + value
            key, part_domain = report._fr_account_part(account, None)
            report._fr_add_part(parts, line, key, report._odr_account_name(account), {'amount': value}, part_domain)
        return amounts, parts, unknown

    @api.model
    def _fr_part_values(self, index, line_key, part):
        return {'n1' if index else 'n': part['values'].get('amount', 0.0)}

    @api.model
    def _fr_compute(self, options):
        periods = self._fr_periods(options)
        computed = [self._fr_period_amounts(options, period) for period in periods]
        values = {}
        names = {}
        for kind, key, label, _level, extra in INCOME_LAYOUTS[self._fr_layout(options)][0]:
            names[key] = str(label)
            if kind == 'line':
                values[key] = {column: computed[index][0].get(key, 0.0) for index, column in enumerate(('n', 'n1'))}
            elif kind == 'total':
                values[key] = {column: sum(sign * values[item][column] for sign, item in extra)
                               for column in ('n', 'n1')}
        return {
            'values': values,
            'names': names,
            'periods': [{'parts': parts, 'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for period, (_amounts, parts, _unknown) in zip(periods, computed, strict=False)],
            'column_periods': {'n1': 1},
            'unknown': sorted({account.id for _a, _p, unknown in computed for account in unknown}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._fr_compute(options)
        tree = self._fr_tree(INCOME_LAYOUTS[self._fr_layout(options)][0], data, options, self._om_get_columns(options))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _fr_extra_notices(self, options):
        data = self._om_compute_cached(options)
        if not data['unknown']:
            return []
        accounts = self.env['account.account'].browse(data['unknown'])
        return [self.env._(
            "Income and expense accounts out of the French chart of accounts, shown in other income or other "
            "expenses: %(accounts)s.", accounts=', '.join(self._odr_account_name(account) for account in accounts))]

    @api.model
    def _om_export_extra(self, options):
        if self._fr_layout(options) == REFORM_2025:
            return {'note': self.env._(
                "Layout of the Plan Comptable Général (ANC regulation 2014-03 as amended by regulation 2022-06, "
                "fiscal years beginning on or after 1 January 2025), basic system, by nature; the year before is "
                "shown in the same layout. Amounts in %(currency)s.", currency=self._om_currency().name)}
        return {'note': self.env._(
            "Layout of the Plan Comptable Général (ANC regulation 2014-03), basic system, by nature. Amounts in "
            "%(currency)s.", currency=self._om_currency().name)}

from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .ifrs import ASSET_LINES, FINANCIAL_POSITION

_lt = LazyTranslate(__name__)


class OmL10nAeFinancialPosition(models.AbstractModel):
    """Statement of Financial Position (IAS 1), current and non-current, at a date and at the end of the previous
    financial year.

    Every account lands on one line by its IFRS category (the mapping of the company, the UAE chart it comes
    from, its type). Banks in overdraft are borrowings, customers in credit contract liabilities, vendors in debit
    advances (partner by partner). The income and expenses are in the retained earnings (the profit for the year
    and the earnings brought forward), the other comprehensive income in the other reserves: both sides add up to
    the same total.
    """
    _name = 'om.l10n.ae.financial.position'
    _inherit = 'om.l10n.ae.report'
    _description = 'UAE Statement of Financial Position'

    _report_name = 'Statement of Financial Position (IFRS)'
    _report_description = _lt("Assets, equity and liabilities, current and non-current, under IAS 1.")
    _report_sequence = 70
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Financial Position")

    @api.model
    def _ae_periods(self, options):
        """The dates of the two columns: the date of the report, the end of the previous financial year."""
        date_to = fields.Date.to_date(options['date_to'])
        fiscal_start = self._om_year_dates(date_to)[0]
        previous = fiscal_start - timedelta(days=1)
        return [
            {'date_to': date_to, 'fiscal_start': fiscal_start},
            {'date_to': previous, 'fiscal_start': self._om_year_dates(previous)[0]},
        ]

    @api.model
    def _om_get_columns(self, options):
        periods = self._ae_periods(options)
        return [
            self._ae_amount_column(options, 'n', self._om_format_date(periods[0]['date_to']), optional=False),
            self._ae_amount_column(options, 'n1', self._om_format_date(periods[1]['date_to'])),
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._ae_periods(options)
        return self.env._("%(standard)s. As at %(date)s, compared with %(previous)s. %(unit)s.",
                          standard=self._ae_standard_label(), date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']), unit=self._ae_unit_label(options))

    @api.model
    def _ae_compute(self, options):
        mapping = self._ae_mapping()
        periods = self._ae_periods(options)
        computed = [self._ae_bs_balances(options, period['date_to'], period['fiscal_start'], mapping)
                    for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, label, _level, extra in FINANCIAL_POSITION:
            names[key] = str(label)
            if kind == 'line':
                sign = 1 if key in ASSET_LINES else -1
                values[key] = {}
                for index, (balances, parts, _unmapped) in enumerate(computed):
                    values[key][columns[index]] = sign * sum(balances.get(category, 0.0) for category in extra) + 0.0
                    line_parts[index][key] = self._ae_line_parts(parts, extra, sign)
            elif kind == 'total':
                values[key] = {column: sum((values[item][column] for item in extra), 0.0) for column in columns}
        return {
            'values': values,
            'names': names,
            'columns': columns,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _b, _p, unmapped in computed for account in unmapped}),
            'categories': [balances for balances, _parts, _unmapped in computed],
        }

    @api.model
    def _om_compute(self, options):
        data = self._ae_compute(options)
        tree = self._ae_tree(FINANCIAL_POSITION, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ae_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in ('n', 'n1'):
            difference = values['total_assets'][column] - values['total_el'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The assets and the equity and liabilities differ by %(amount)s.",
                    amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._ae_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 1. %(rounding)s", standard=self._ae_standard_label(),
                                   rounding=self._ae_rounding_note(options))}

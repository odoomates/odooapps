from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from .ifrs import EQUITY_COLUMNS, LABELS, OCI

_lt = LazyTranslate(__name__)

COLUMN_KEYS = tuple(key for key, _categories in EQUITY_COLUMNS) + ('total',)


class OmL10nSaEquity(models.AbstractModel):
    """Statement of Changes in Equity (IAS 1), for a period and the same period one year earlier.

    Columns: share capital, statutory reserve, other reserves, retained earnings (with the profit of the year and
    the dividends), total. Rows: the balance at the beginning, the profit for the period and the other
    comprehensive income (both in the retained earnings), the issue of share capital, the transfer to the
    statutory reserve (taken from the retained earnings), the dividends, the other movements, and the balance at
    the end, which is the equity of the Statement of Financial Position at that date.
    """
    _name = 'om.l10n.sa.equity'
    _inherit = 'om.l10n.sa.report'
    _description = 'Saudi Statement of Changes in Equity'

    _report_name = 'Statement of Changes in Equity (KSA)'
    _report_description = _lt("Movements of share capital, reserves and retained earnings over the period.")
    _report_sequence = 73
    _report_icon = 'savings'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Changes in Equity")

    @api.model
    def _sa_title_source(self):
        return "Statement of Changes in Equity"

    @api.model
    def _om_get_columns(self, options):
        return [self._sa_amount_column(options, key, self._sa_label(options, LABELS['eq_col_%s' % key]),
                                       optional=key != 'total' and key != 'retained_earnings')
                for key in COLUMN_KEYS]

    @api.model
    def _om_subtitle(self, options):
        periods = self._sa_two_periods(options)
        return self._sa_subtitle(options, self.env._(
            "%(standard)s. For the period %(period)s, compared with %(previous)s. %(unit)s.",
            standard=self._sa_standard_label(options), period=self._sa_period_label(periods[0]),
            previous=self._sa_period_label(periods[1]), unit=self._sa_unit_label(options)))

    @api.model
    def _sa_equity_period(self, options, period, mapping):
        """{row: {column: amount}} and {(row, column): domain} of one period; equity printed positive."""
        start = period['date_from'] - timedelta(days=1)
        opening, opening_parts, unmapped_start = self._sa_bs_balances(options, start, self._om_year_dates(start)[0],
                                                                      mapping)
        closing, closing_parts, unmapped_end = self._sa_bs_balances(
            options, period['date_to'], self._om_year_dates(period['date_to'])[0], mapping)
        flows, flow_parts, unmapped_pl = self._sa_pl_balances(options, period['date_from'], period['date_to'],
                                                              mapping)
        date_from, date_to = fields.Date.to_string(period['date_from']), fields.Date.to_string(period['date_to'])
        in_period = [('date', '>=', date_from), ('date', '<=', date_to)]

        def balance(balances, categories):
            return -sum(balances.get(category, 0.0) for category in categories) + 0.0

        def domains(parts, categories):
            return [domain for category in categories for part in (parts.get(category) or {}).values()
                    for domain in part['domains']]

        def items(domain_list, dates):
            if not domain_list:
                return False
            return Domain.AND([Domain.OR([Domain(domain) for domain in domain_list]), Domain(dates)])

        profit = -sum(amount for category, amount in flows.items() if category not in OCI) + 0.0
        oci = -sum(flows.get(category, 0.0) for category in OCI) + 0.0
        values = {row: dict.fromkeys(COLUMN_KEYS, 0.0) for row in (
            'eq_opening', 'eq_profit', 'eq_oci', 'eq_tci', 'eq_capital', 'eq_statutory', 'eq_dividends', 'eq_other',
            'eq_closing')}
        cells = {}
        for column, categories in EQUITY_COLUMNS:
            values['eq_opening'][column] = balance(opening, categories)
            values['eq_closing'][column] = balance(closing, categories)
            cells[('eq_opening', column)] = items(domains(opening_parts, categories), [('date', '<', date_from)])
            cells[('eq_closing', column)] = items(domains(closing_parts, categories), [('date', '<=', date_to)])
            moved = items(domains(opening_parts, categories) + domains(closing_parts, categories), in_period)
            cells[('eq_other', column)] = moved
        pl_items = items(domains(flow_parts, [category for category in flow_parts if category not in OCI]),
                         in_period)
        oci_items = items(domains(flow_parts, OCI), in_period)
        statutory = values['eq_closing']['statutory_reserve'] - values['eq_opening']['statutory_reserve']
        dividends = balance(closing, ('dividends',)) - balance(opening, ('dividends',))
        values['eq_profit']['retained_earnings'] = profit
        values['eq_oci']['retained_earnings'] = oci
        values['eq_tci']['retained_earnings'] = profit + oci
        values['eq_capital']['share_capital'] = (values['eq_closing']['share_capital']
                                                 - values['eq_opening']['share_capital'])
        values['eq_statutory']['statutory_reserve'] = statutory
        values['eq_statutory']['retained_earnings'] = -statutory
        values['eq_dividends']['retained_earnings'] = dividends
        values['eq_other']['other_reserves'] = (values['eq_closing']['other_reserves']
                                                - values['eq_opening']['other_reserves'])
        values['eq_other']['retained_earnings'] = (
            values['eq_closing']['retained_earnings'] - values['eq_opening']['retained_earnings']
            - profit - oci + statutory - dividends)
        cells.update({
            ('eq_profit', 'retained_earnings'): pl_items,
            ('eq_oci', 'retained_earnings'): oci_items,
            ('eq_tci', 'retained_earnings'): items(domains(flow_parts, list(flow_parts)), in_period),
            ('eq_capital', 'share_capital'): cells.pop(('eq_other', 'share_capital')),
            ('eq_statutory', 'statutory_reserve'): cells.pop(('eq_other', 'statutory_reserve')),
            ('eq_dividends', 'retained_earnings'): items(domains(closing_parts, ('dividends',)), in_period),
        })
        for row in values.values():
            row['total'] = sum(row[column] for column, _categories in EQUITY_COLUMNS) + 0.0
        return values, cells, unmapped_start + unmapped_end + unmapped_pl

    @api.model
    def _sa_compute(self, options):
        mapping = self._sa_mapping()
        periods = self._sa_two_periods(options)
        computed = [self._sa_equity_period(options, period, mapping) for period in periods]
        return {
            'periods': [{'date_from': period['date_from'], 'date_to': period['date_to'], 'values': values,
                         'cells': cells} for period, (values, cells, _unmapped) in zip(periods, computed)],
            'unmapped': sorted({account.id for _v, _c, unmapped in computed for account in unmapped}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._sa_compute(options)
        hide_zero = options.get('hide_zero')
        tree = []
        # the earlier year first, as the statement is read from top to bottom
        for index in (1, 0):
            period = data['periods'][index]
            title_id = 'l-%s' % index
            title = self.env._("For the period %(period)s", period=self._sa_period_label(period))
            tree.append(self._odr_node(title_id, title, self._om_line(title_id, title, {}, kind='section')))
            for row, row_values in period['values'].items():
                if hide_zero and row not in ('eq_opening', 'eq_closing', 'eq_tci') and self._sa_is_zero(row_values):
                    continue
                node_id = 'l-%s-%s' % (index, row)
                name = self._sa_label(options, LABELS[row])
                kind = 'group' if row in ('eq_opening', 'eq_tci', 'eq_closing') else 'leaf'
                line = self._om_line(node_id, name, self._sa_scale(options, row_values), level=1, kind=kind,
                                     drill=kind == 'leaf')
                tree.append(self._odr_node(node_id, name, line))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _sa_cell_domain(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        parts = (line_id or '').split('-', 2)
        if len(parts) != 3 or not parts[1].isdigit():
            return False
        period = data['periods'][int(parts[1])]
        if column_key == 'total':
            found = [period['cells'].get((parts[2], column)) for column, _categories in EQUITY_COLUMNS]
            found = [domain for domain in found if domain]
            return Domain.OR(found) if found else False
        return period['cells'].get((parts[2], column_key)) or False

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        domain = self._sa_cell_domain(options, line_id, column_key)
        if not domain:
            return False
        return self._odr_journal_items_action(list(Domain.AND([Domain(self._odr_domain(options)), domain])),
                                              self.env._("Equity"))

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'total')

    @api.model
    def _sa_extra_notices(self, options):
        return self._sa_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(standard)s. The other comprehensive income is kept in the retained earnings; a transfer to the "
            "statutory reserve is taken from the retained earnings. %(rounding)s",
            standard=self._sa_standard_label(options), rounding=self._sa_rounding_note(options))}

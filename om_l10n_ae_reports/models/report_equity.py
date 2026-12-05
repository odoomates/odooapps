from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .ifrs import EQUITY_COLUMNS, LABELS, OCI_CATEGORIES

_lt = LazyTranslate(__name__)

# the rows of one year: (key, label key, kind)
YEAR_ROWS = (
    ('open', 'soce_open', 'balance'),
    ('profit', 'soce_profit', 'line'),
    ('oci', 'soce_oci', 'line'),
    ('tci', 'soce_tci', 'total'),
    ('capital', 'soce_capital', 'line'),
    ('dividends', 'soce_dividends', 'line'),
    ('transfers', 'soce_transfers', 'line'),
    ('close', 'soce_close', 'balance'),
)


class OmL10nAeEquity(models.AbstractModel):
    """Statement of Changes in Equity (IAS 1), for the period and the year before: share capital, statutory
    reserve, other reserves and retained earnings in columns, the balance at the start, the profit and the other
    comprehensive income, the transactions with the owners and the balance at the end of each year.

    The balances are those of the Statement of Financial Position. The profit goes to the retained earnings, the
    other comprehensive income to the other reserves; the changes of the share capital accounts are capital
    issued, those of the dividends accounts dividends, the other changes of the equity accounts transfers between
    reserves.
    """
    _name = 'om.l10n.ae.equity'
    _inherit = 'om.l10n.ae.report'
    _description = 'UAE Statement of Changes in Equity'

    _report_name = 'Statement of Changes in Equity (IFRS)'
    _report_description = _lt("Share capital, reserves and retained earnings at the start and the end of the "
                              "year, and what changed them.")
    _report_sequence = 73
    _report_icon = 'savings'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Changes in Equity")

    @api.model
    def _om_toggles(self):
        return []

    @api.model
    def _ae_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
            {'date_from': date_from, 'date_to': date_to},
        ]

    @api.model
    def _om_get_columns(self, options):
        columns = [self._ae_amount_column(options, key, str(LABELS['soce_%s' % key]))
                   for key, _categories in EQUITY_COLUMNS]
        columns.append(self._ae_amount_column(options, 'total', str(LABELS['soce_total']), optional=False))
        return columns

    @api.model
    def _om_subtitle(self, options):
        periods = self._ae_periods(options)
        return self.env._("%(standard)s, IAS 1. For the years ended %(previous)s and %(date)s. %(unit)s.",
                          standard=self._ae_standard_label(), previous=self._om_format_date(periods[0]['date_to']),
                          date=self._om_format_date(periods[1]['date_to']), unit=self._ae_unit_label(options))

    @api.model
    def _ae_components(self, balances):
        """{column: amount} of the equity, a credit printed positive."""
        values = {key: -sum(balances.get(category, 0.0) for category in categories) + 0.0
                  for key, categories in EQUITY_COLUMNS}
        values['total'] = sum(values.values())
        return values

    @api.model
    def _ae_cell_domain(self, parts, categories, part_keys=None):
        domains = [self._ae_part_domain(part) for category in categories
                   for key, part in (parts.get(category) or {}).items() if part_keys is None or key in part_keys]
        return Domain.OR(domains) if domains else Domain.FALSE

    @api.model
    def _ae_compute(self, options):
        mapping = self._ae_mapping()
        periods = self._ae_periods(options)
        dates = [periods[0]['date_from'] - timedelta(days=1), periods[0]['date_to'], periods[1]['date_to']]
        full = [self._ae_bs_balances(options, day, self._om_year_dates(day)[0], mapping) for day in dates]
        plain = [self._ae_bs_balances(options, day, self._om_year_dates(day)[0], mapping, with_earnings=False)
                 for day in dates]
        values = {}
        names = {}
        cells = {}
        rows = []
        unmapped = set()
        for _balances, _parts, accounts in full + plain:
            unmapped |= {account.id for account in accounts}
        for year, period in enumerate(periods):
            flows, flow_parts, flow_unmapped = self._ae_pl_balances(
                options, period['date_from'], period['date_to'], mapping)
            unmapped |= {account.id for account in flow_unmapped}
            start, end = full[year], full[year + 1]
            plain_start, plain_end = plain[year][0], plain[year + 1][0]
            date_leafs = [('date', '>=', fields.Date.to_string(period['date_from'])),
                          ('date', '<=', fields.Date.to_string(period['date_to']))]
            profit_categories = [category for category in flows
                                 if not category.startswith('fn_') and category not in OCI_CATEGORIES]

            def change(category):
                return -(plain_end.get(category, 0.0) - plain_start.get(category, 0.0))

            movements = {
                'profit': {'retained_earnings': -sum(flows[category] for category in profit_categories)},
                'oci': {'other_reserves': -sum(flows.get(category, 0.0) for category in OCI_CATEGORIES)},
                'capital': {'share_capital': change('share_capital')},
                'dividends': {'retained_earnings': change('dividends')},
                'transfers': {'statutory_reserve': change('statutory_reserve'),
                              'other_reserves': change('other_reserves'),
                              'retained_earnings': change('retained_earnings')},
            }
            movement_domains = {
                'profit': {'retained_earnings': self._ae_cell_domain(flow_parts, profit_categories)},
                'oci': {'other_reserves': self._ae_cell_domain(flow_parts, OCI_CATEGORIES)},
                'capital': {'share_capital': self._ae_cell_domain(plain[year + 1][1], ('share_capital',))},
                'dividends': {'retained_earnings': self._ae_cell_domain(plain[year + 1][1], ('dividends',))},
                'transfers': {key: self._ae_cell_domain(plain[year + 1][1], (key,))
                              for key in ('statutory_reserve', 'other_reserves', 'retained_earnings')},
            }
            opening = self._ae_components(start[0])
            for key, label_key, kind in YEAR_ROWS:
                row_key = '%s_%s' % (key, year)
                if key == 'open':
                    label = str(LABELS[label_key]) % {'date': self._om_format_date(dates[year])}
                    row_values = opening
                    balance = start
                    cell_date = dates[year]
                elif key == 'close':
                    label = str(LABELS[label_key]) % {'date': self._om_format_date(dates[year + 1])}
                    row_values = self._ae_components(end[0])
                    balance = end
                    cell_date = dates[year + 1]
                else:
                    label = str(LABELS[label_key])
                    balance = None
                    if key == 'tci':
                        row_values = {column: values['profit_%s' % year].get(column, 0.0)
                                      + values['oci_%s' % year].get(column, 0.0)
                                      for column in values['profit_%s' % year]}
                    else:
                        row_values = {column: movements[key].get(column, 0.0) + 0.0
                                      for column, _categories in EQUITY_COLUMNS}
                        row_values['total'] = sum(row_values.values())
                        for column, domain in movement_domains[key].items():
                            cells[(row_key, column)] = list(Domain.AND([domain, date_leafs]))
                if balance is not None:
                    for column, categories in EQUITY_COLUMNS:
                        cells[(row_key, column)] = list(Domain.AND([
                            self._ae_cell_domain(balance[1], categories),
                            [('date', '<=', fields.Date.to_string(cell_date))]]))
                values[row_key] = row_values
                names[row_key] = str(label)
                if key != 'open' or not year:
                    # the balance at the start of a later year is the balance at the end of the year before
                    rows.append((kind, row_key, label, year))
        return {
            'values': values,
            'names': names,
            'rows': rows,
            'cells': cells,
            'unmapped': sorted(unmapped),
            'difference': {column: values['close_0'][column] - (
                values['open_0'][column] + sum(values['%s_0' % key][column] for key in (
                    'profit', 'oci', 'capital', 'dividends', 'transfers'))) for column in values['close_0']},
            'difference_1': {column: values['close_1'][column] - (
                values['open_1'][column] + sum(values['%s_1' % key][column] for key in (
                    'profit', 'oci', 'capital', 'dividends', 'transfers'))) for column in values['close_1']},
        }

    @api.model
    def _om_compute(self, options):
        data = self._ae_compute(options)
        tree = []
        for kind, key, label, _year in data['rows']:
            node_id = 'l-%s' % key
            values = self._ae_scale(options, data['values'][key])
            if kind == 'line' and options.get('hide_zero') and self._ae_is_zero(data['values'][key]):
                continue
            line_kind = 'group' if kind in ('balance', 'total') else 'leaf'
            line = self._om_line(node_id, str(label), values, level=0 if kind == 'balance' else 1, kind=line_kind)
            tree.append(self._odr_node(node_id, str(label), line))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        key = (line_id or '')[2:] if (line_id or '').startswith('l-') else line_id
        domain = data['cells'].get((key, column_key))
        if not domain:
            return False
        domain = Domain.AND([self._odr_domain(options), domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(key, ''))

    @api.model
    def _om_line_action(self, options, line_id):
        return False

    @api.model
    def _ae_extra_notices(self, options):
        data = self._om_compute_cached(options)
        currency = self._om_currency()
        notices = []
        for difference in (data['difference'], data['difference_1']):
            if not currency.is_zero(difference['total']):
                notices.append(self.env._(
                    "The movements of the year do not explain the change of the equity by %(amount)s.",
                    amount=format_amount(self.env, difference['total'], currency)))
                break
        return notices + self._ae_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 1. %(rounding)s", standard=self._ae_standard_label(),
                                   rounding=self._ae_rounding_note(options))}

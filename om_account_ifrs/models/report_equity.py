from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class OmIfrsEquity(models.AbstractModel):
    """Statement of Changes in Equity (IAS 1), for the period and the year before: the equity columns of the
    layout (share capital, statutory reserve, other reserves and retained earnings), the balance at the start, the
    profit and the other comprehensive income, the transactions with the owners and the balance at the end of each
    year.

    The balances are those of the Statement of Financial Position. The profit goes to the retained earnings, the
    other comprehensive income to the other reserves; the changes of the share capital accounts are capital
    issued, those of the dividends accounts dividends, the other changes of the equity accounts transfers between
    reserves (``_ifrs_equity_movements``, which a country module may extend with rows of its own).
    """
    _name = 'om.ifrs.equity'
    _inherit = 'om.ifrs.report'
    _description = 'IFRS Statement of Changes in Equity'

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
    def _ifrs_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
            {'date_from': date_from, 'date_to': date_to},
        ]

    @api.model
    def _om_get_columns(self, options):
        layout = self._ifrs_layout()
        columns = [self._ifrs_amount_column(options, key, self._ifrs_label(options, layout.LABELS['soce_%s' % key]))
                   for key, _categories in layout.EQUITY_COLUMNS]
        columns.append(self._ifrs_amount_column(options, 'total', self._ifrs_label(options, layout.LABELS[
            'soce_total']), optional=False))
        return columns

    @api.model
    def _om_subtitle(self, options):
        periods = self._ifrs_periods(options)
        return self._ifrs_subtitle(options, self.env._(
            "%(standard)s, IAS 1. For the years ended %(previous)s and %(date)s. %(unit)s.",
            standard=self._ifrs_standard_label(), previous=self._om_format_date(periods[0]['date_to']),
            date=self._om_format_date(periods[1]['date_to']), unit=self._ifrs_unit_label(options)))

    @api.model
    def _ifrs_components(self, balances, layout):
        """{column: amount} of the equity, a credit printed positive."""
        values = {key: -sum(balances.get(category, 0.0) for category in categories) + 0.0
                  for key, categories in layout.EQUITY_COLUMNS}
        values['total'] = sum(values.values())
        return values

    @api.model
    def _ifrs_cell_domain(self, parts, categories, part_keys=None):
        domains = [self._ifrs_part_domain(part) for category in categories
                   for key, part in (parts.get(category) or {}).items() if part_keys is None or key in part_keys]
        return Domain.OR(domains) if domains else Domain.FALSE

    @api.model
    def _ifrs_equity_movements(self, layout, flows, flow_parts, plain_start, plain_end):
        """The movements of the equity of one year: ({row: {column: amount}}, {row: {column: domain}}).

        ``flows``/``flow_parts``: the income and expenses of the year (``_ifrs_pl_balances``); ``plain_start`` and
        ``plain_end``: (balances, parts) of the statement of financial position at the start and the end of the
        year, the income and expenses left out. A credit is printed positive."""
        start, end, end_parts = plain_start[0], plain_end[0], plain_end[1]
        profit_categories = [category for category in flows
                             if not category.startswith('fn_') and category not in layout.OCI_CATEGORIES]

        def change(category):
            return -(end.get(category, 0.0) - start.get(category, 0.0))

        movements = {
            'profit': {'retained_earnings': -sum(flows[category] for category in profit_categories)},
            'oci': {'other_reserves': -sum(flows.get(category, 0.0) for category in layout.OCI_CATEGORIES)},
            'capital': {'share_capital': change('share_capital')},
            'dividends': {'retained_earnings': change('dividends')},
            'transfers': {'statutory_reserve': change('statutory_reserve'),
                          'other_reserves': change('other_reserves'),
                          'retained_earnings': change('retained_earnings')},
        }
        domains = {
            'profit': {'retained_earnings': self._ifrs_cell_domain(flow_parts, profit_categories)},
            'oci': {'other_reserves': self._ifrs_cell_domain(flow_parts, layout.OCI_CATEGORIES)},
            'capital': {'share_capital': self._ifrs_cell_domain(end_parts, ('share_capital',))},
            'dividends': {'retained_earnings': self._ifrs_cell_domain(end_parts, ('dividends',))},
            'transfers': {key: self._ifrs_cell_domain(end_parts, (key,))
                          for key in ('statutory_reserve', 'other_reserves', 'retained_earnings')},
        }
        return movements, domains

    @api.model
    def _ifrs_compute(self, options):
        mapping = self._ifrs_mapping()
        layout = mapping.layout
        periods = self._ifrs_periods(options)
        dates = [periods[0]['date_from'] - timedelta(days=1), periods[0]['date_to'], periods[1]['date_to']]
        full = [self._ifrs_bs_balances(options, day, self._om_year_dates(day)[0], mapping) for day in dates]
        plain = [self._ifrs_bs_balances(options, day, self._om_year_dates(day)[0], mapping, with_earnings=False)
                 for day in dates]
        tci_key, tci_members = layout.EQUITY_TCI
        movement_keys = [key for key, _label, kind in layout.EQUITY_ROWS if kind == 'line']
        values = {}
        names = {}
        cells = {}
        rows = []
        unmapped = set()
        for _balances, _parts, accounts in full + plain:
            unmapped |= {account.id for account in accounts}
        for year, period in enumerate(periods):
            flows, flow_parts, flow_unmapped = self._ifrs_pl_balances(
                options, period['date_from'], period['date_to'], mapping)
            unmapped |= {account.id for account in flow_unmapped}
            start, end = full[year], full[year + 1]
            date_leafs = [('date', '>=', fields.Date.to_string(period['date_from'])),
                          ('date', '<=', fields.Date.to_string(period['date_to']))]
            movements, movement_domains = self._ifrs_equity_movements(
                layout, flows, flow_parts, plain[year], plain[year + 1])
            for key, label_key, kind in layout.EQUITY_ROWS:
                row_key = '%s_%s' % (key, year)
                label = self._ifrs_label(options, layout.LABELS[label_key])
                if kind == 'balance':
                    index = year if key == 'open' else year + 1
                    label = label % {'date': self._om_format_date(dates[index])}
                    balance = start if key == 'open' else end
                    row_values = self._ifrs_components(balance[0], layout)
                    for column, categories in layout.EQUITY_COLUMNS:
                        cells[(row_key, column)] = list(Domain.AND([
                            self._ifrs_cell_domain(balance[1], categories),
                            [('date', '<=', fields.Date.to_string(dates[index]))]]))
                elif key == tci_key:
                    row_values = {column: sum(values['%s_%s' % (member, year)].get(column, 0.0)
                                              for member in tci_members)
                                  for column in values['%s_%s' % (tci_members[0], year)]}
                else:
                    row_values = {column: (movements.get(key) or {}).get(column, 0.0) + 0.0
                                  for column, _categories in layout.EQUITY_COLUMNS}
                    row_values['total'] = sum(row_values.values())
                    for column, domain in (movement_domains.get(key) or {}).items():
                        cells[(row_key, column)] = list(Domain.AND([domain, date_leafs]))
                values[row_key] = row_values
                names[row_key] = str(label)
                if key != 'open' or not year:
                    # the balance at the start of a later year is the balance at the end of the year before
                    rows.append((kind, row_key, label, year))

        def difference(year):
            close, opening = values['close_%s' % year], values['open_%s' % year]
            return {column: close[column] - (opening[column] + sum(
                values['%s_%s' % (key, year)][column] for key in movement_keys)) for column in close}

        return {
            'values': values,
            'names': names,
            'rows': rows,
            'cells': cells,
            'unmapped': sorted(unmapped),
            'difference': difference(0),
            'difference_1': difference(1),
        }

    @api.model
    def _om_compute(self, options):
        data = self._ifrs_compute(options)
        tree = []
        for kind, key, label, _year in data['rows']:
            node_id = 'l-%s' % key
            values = self._ifrs_scale(options, data['values'][key])
            if kind == 'line' and options.get('hide_zero') and self._ifrs_is_zero(data['values'][key]):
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
    def _ifrs_extra_notices(self, options):
        data = self._om_compute_cached(options)
        currency = self._om_currency()
        notices = []
        for difference in (data['difference'], data['difference_1']):
            if not currency.is_zero(difference['total']):
                notices.append(self.env._(
                    "The movements of the year do not explain the change of the equity by %(amount)s.",
                    amount=format_amount(self.env, difference['total'], currency)))
                break
        return notices + self._ifrs_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 1. %(rounding)s", standard=self._ifrs_standard_label(),
                                   rounding=self._ifrs_rounding_note(options))}

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class OmIfrsCashFlow(models.AbstractModel):
    """Statement of Cash Flows, indirect method (IAS 7), for a period and the same period one year earlier.

    The profit before tax is adjusted for the depreciation, the finance costs and income and the share of
    associates, then for the changes of the working capital; the investing and financing flows are the changes of
    the other categories of the statement of financial position. Every category but cash sits in exactly one line
    and every income or expense once, so the net change is the change of the cash and cash equivalents.
    """
    _name = 'om.ifrs.cash.flow'
    _inherit = 'om.ifrs.report'
    _description = 'IFRS Statement of Cash Flows'

    _report_name = 'Statement of Cash Flows (IFRS)'
    _report_description = _lt("Indirect method under IAS 7, from the IFRS mapping of the accounts.")
    _report_sequence = 72
    _report_icon = 'payments'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Cash Flows")

    @api.model
    def _ifrs_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _ifrs_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._ifrs_periods(options)
        return [
            self._ifrs_amount_column(options, 'n', self._ifrs_period_label(periods[0]), optional=False),
            self._ifrs_amount_column(options, 'n1', self._ifrs_period_label(periods[1])),
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._ifrs_periods(options)
        return self._ifrs_subtitle(options, self.env._(
            "%(standard)s, indirect method (IAS 7). For the period %(period)s, compared with %(previous)s. "
            "%(unit)s.", standard=self._ifrs_standard_label(), period=self._ifrs_period_label(periods[0]),
            previous=self._ifrs_period_label(periods[1]), unit=self._ifrs_unit_label(options)))

    @api.model
    def _ifrs_rows(self, options):
        return self._ifrs_layout().CASH_FLOW

    @api.model
    def _ifrs_period_flows(self, options, period, mapping):
        """{line: amount}, {line: {part key: part}}, cash at the end, unmapped accounts of one period."""
        layout = mapping.layout
        start = period['date_from'] - timedelta(days=1)
        opening, opening_parts, unmapped_start = self._ifrs_bs_balances(
            options, start, self._om_year_dates(start)[0], mapping, with_earnings=False)
        closing, closing_parts, unmapped_end = self._ifrs_bs_balances(
            options, period['date_to'], self._om_year_dates(period['date_to'])[0], mapping, with_earnings=False)
        flows, flow_parts, unmapped_pl = self._ifrs_pl_balances(options, period['date_from'], period['date_to'],
                                                                mapping)
        labels = {key: self._ifrs_label(options, label) for key, label in layout.CATEGORY_LABELS.items()}

        def bs_part(category, amount):
            domains = [domain for parts in (opening_parts, closing_parts)
                       for part in (parts.get(category) or {}).values() for domain in part['domains']]
            return 'bs-%s' % category, {'name': labels[category], 'amount': amount, 'domains': domains}

        def pl_part(category, amount):
            domains = [domain for part in (flow_parts.get(category) or {}).values() for domain in part['domains']]
            return 'pl-%s' % category, {'name': labels[category], 'amount': amount, 'domains': domains}

        values = {}
        parts = {}
        for row in self._ifrs_rows(options):
            kind, key, extra = row[0], row[1], row[4]
            if kind != 'line':
                continue
            how, bs_categories, pl_categories = extra
            if how == 'pbt':
                excluded = tuple(layout.TAX_CATEGORIES) + tuple(layout.OCI_CATEGORIES)
                items = [pl_part(category, -balance) for category, balance in flows.items()
                         if category in layout.CATEGORY_LABELS and category not in excluded]
            elif how == 'cash_start':
                items = [bs_part(category, opening.get(category, 0.0)) for category in bs_categories]
            else:
                # 'add': the income or expense added back (a non-cash or non-operating item); 'less': the cash
                # effect of the changes and of the income or expense of the line
                sign = 1 if how == 'add' else -1
                items = [bs_part(category, -(closing.get(category, 0.0) - opening.get(category, 0.0)))
                         for category in bs_categories]
                items += [pl_part(category, sign * flows.get(category, 0.0)) for category in pl_categories]
            values[key] = sum(item[1]['amount'] for item in items)
            parts[key] = {part_key: part for part_key, part in items if part['domains']}
        return values, parts, closing.get('cash', 0.0), unmapped_start + unmapped_end + unmapped_pl

    @api.model
    def _ifrs_compute(self, options):
        mapping = self._ifrs_mapping()
        layout = mapping.layout
        periods = self._ifrs_periods(options)
        computed = [self._ifrs_period_flows(options, period, mapping) for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        for row in self._ifrs_rows(options):
            kind, key, extra = row[0], row[1], row[4]
            names[key] = str(layout.label(row))
            if kind == 'line':
                values[key] = {column: computed[index][0][key] for index, column in enumerate(columns)}
            elif kind == 'total':
                values[key] = self._ifrs_total(values, extra, columns)
        return {
            'values': values,
            'names': names,
            'columns': columns,
            'cash_end': {column: computed[index][2] for index, column in enumerate(columns)},
            'periods': [{'parts': computed[index][1],
                         'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _v, _p, _c, unmapped in computed for account in unmapped}),
        }

    @api.model
    def _ifrs_items_action(self, options, data, line_id, index):
        line_key = (line_id or '').partition('|')[0]
        if line_key == 'l-cf_cash_start':
            period = data['periods'][index]
            start = [leaf for leaf in period['domain'] if leaf[1] == '>='][0][2]
            data = {**data, 'periods': [dict(item) for item in data['periods']]}
            data['periods'][index]['domain'] = [('date', '<', start)]
        return super()._ifrs_items_action(options, data, line_id, index)

    @api.model
    def _om_compute(self, options):
        data = self._ifrs_compute(options)
        tree = self._ifrs_tree(self._ifrs_rows(options), data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ifrs_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        currency = self._om_currency()
        for column in ('n', 'n1'):
            difference = data['values']['cf_cash_end'][column] - data['cash_end'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The cash at the end of the statement differs by %(amount)s from the cash and cash equivalents "
                    "of the Statement of Financial Position.", amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._ifrs_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 7 indirect method, from the IFRS mapping of the accounts. "
                                   "Non-cash additions (new leases, assets received in exchange) are not separated "
                                   "from the cash flows. %(rounding)s", standard=self._ifrs_standard_label(),
                                   rounding=self._ifrs_rounding_note(options))}

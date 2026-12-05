from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .ifrs import CASH_FLOW, CATEGORY_LABELS, OCI, ZAKAT_TAX

_lt = LazyTranslate(__name__)


class OmL10nSaCashFlow(models.AbstractModel):
    """Statement of Cash Flows, indirect method (IAS 7), for a period and the same period one year earlier.

    The profit before zakat and income tax is adjusted for the non-cash and non-operating items, then for the
    changes of the working capital; zakat and income tax paid are the expense less the change of what is payable;
    the investing and financing flows are the changes of the other categories of the Statement of Financial
    Position. Every category but cash sits in exactly one line, so the net change of the statement is the change
    of the cash and cash equivalents.
    """
    _name = 'om.l10n.sa.cash.flow'
    _inherit = 'om.l10n.sa.report'
    _description = 'Saudi Statement of Cash Flows'

    _report_name = 'Statement of Cash Flows (KSA)'
    _report_description = _lt("Indirect method under IAS 7, from the IFRS mapping of the accounts.")
    _report_sequence = 72
    _report_icon = 'payments'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Cash Flows")

    @api.model
    def _sa_title_source(self):
        return "Statement of Cash Flows"

    @api.model
    def _om_get_columns(self, options):
        periods = self._sa_two_periods(options)
        return [
            self._sa_amount_column(options, 'n', self._sa_period_label(periods[0]), optional=False),
            self._sa_amount_column(options, 'n1', self._sa_period_label(periods[1])),
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._sa_two_periods(options)
        return self._sa_subtitle(options, self.env._(
            "Indirect method (IAS 7). For the period %(period)s, compared with %(previous)s. %(unit)s.",
            period=self._sa_period_label(periods[0]), previous=self._sa_period_label(periods[1]),
            unit=self._sa_unit_label(options)))

    @api.model
    def _sa_period_flows(self, options, period, mapping):
        """{line: amount}, {line: {part key: part}}, cash at the end, unmapped accounts of one period."""
        start = period['date_from'] - timedelta(days=1)
        opening, opening_parts, unmapped_start = self._sa_bs_balances(
            options, start, self._om_year_dates(start)[0], mapping, with_earnings=False)
        closing, closing_parts, unmapped_end = self._sa_bs_balances(
            options, period['date_to'], self._om_year_dates(period['date_to'])[0], mapping, with_earnings=False)
        flows, flow_parts, unmapped_pl = self._sa_pl_balances(options, period['date_from'], period['date_to'],
                                                              mapping)
        labels = {key: self._sa_label(options, label) for key, label in CATEGORY_LABELS.items()}

        def change(category):
            return closing.get(category, 0.0) - opening.get(category, 0.0)

        def bs_part(category, amount):
            domains = [domain for parts in (opening_parts, closing_parts)
                       for part in (parts.get(category) or {}).values() for domain in part['domains']]
            return 'cat-%s' % category, {'name': labels[category], 'amount': amount, 'domains': domains}

        def pl_part(category, amount):
            domains = [domain for part in (flow_parts.get(category) or {}).values() for domain in part['domains']]
            return 'cat-%s' % category, {'name': labels[category], 'amount': amount, 'domains': domains}

        values = {}
        parts = {}
        for kind, key, _label, _level, extra in CASH_FLOW:
            if kind != 'line':
                continue
            how, categories = extra
            items = []
            if how == 'pbzt':
                items = [pl_part(category, -balance) for category, balance in flows.items()
                         if category not in ZAKAT_TAX + OCI]
            elif how == 'pl':
                items = [pl_part(category, flows.get(category, 0.0)) for category in categories]
            elif how == 'received':
                items = [pl_part(category, -flows.get(category, 0.0)) for category in categories]
            elif how == 'bs':
                items = [bs_part(category, -change(category)) for category in categories]
            elif how == 'taxes':
                items = [pl_part(category, -flows.get(category, 0.0)) if category in ZAKAT_TAX
                         else bs_part(category, -change(category)) for category in categories]
            elif how == 'capex':
                items = [pl_part(category, -flows.get(category, 0.0)) if category == 'depreciation'
                         else bs_part(category, -change(category)) for category in categories]
            elif how == 'cash_start':
                items = [bs_part(category, opening.get(category, 0.0)) for category in categories]
            values[key] = sum(item[1]['amount'] for item in items)
            parts[key] = {part_key: part for part_key, part in items if part['domains']}
        return values, parts, closing.get('cash', 0.0), unmapped_start + unmapped_end + unmapped_pl

    @api.model
    def _sa_compute(self, options):
        mapping = self._sa_mapping()
        periods = self._sa_two_periods(options)
        computed = [self._sa_period_flows(options, period, mapping) for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        for kind, key, label, _level, extra in CASH_FLOW:
            names[key] = str(label)
            if kind == 'line':
                values[key] = {column: computed[index][0][key] for index, column in enumerate(columns)}
            elif kind == 'total':
                values[key] = {column: sum(values[item][column] for item in extra) for column in columns}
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
    def _sa_items_action(self, options, data, line_id, index):
        line_key = (line_id or '').partition('|')[0]
        if line_key == 'l-cf_cash_start':
            period = data['periods'][index]
            start = [leaf for leaf in period['domain'] if leaf[1] == '>='][0][2]
            data = {**data, 'periods': [dict(item) for item in data['periods']]}
            data['periods'][index]['domain'] = [('date', '<', start)]
        return super()._sa_items_action(options, data, line_id, index)

    @api.model
    def _om_compute(self, options):
        data = self._sa_compute(options)
        tree = self._sa_tree(CASH_FLOW, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _sa_extra_notices(self, options):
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
        return notices + self._sa_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(standard)s. Indirect method, from the IFRS mapping of the accounts. %(rounding)s",
            standard=self._sa_standard_label(options), rounding=self._sa_rounding_note(options))}

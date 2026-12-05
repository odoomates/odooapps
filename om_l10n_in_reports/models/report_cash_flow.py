from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .schedule3 import CASH_FLOW, CATEGORY_LABELS, SPLIT_LABELS

_lt = LazyTranslate(__name__)

TAX_EXPENSES = ('current_tax', 'deferred_tax')
OCI = ('oci_items', 'oci_reclass')


class OmL10nInCashFlow(models.AbstractModel):
    """Cash Flow Statement, indirect method (AS 3 for Division I, Ind AS 7 for Division II), for a period and the
    same period one year earlier.

    The profit before tax is adjusted for the non-cash and non-operating items of the Statement of Profit and
    Loss, then for the changes of the working capital; the investing and financing flows are the changes of the
    other balance sheet categories. Every balance sheet category but cash sits in exactly one line, so the net
    change of the statement is the change of the cash and cash equivalents of the Balance Sheet.
    """
    _name = 'om.l10n.in.cash.flow'
    _inherit = 'om.l10n.in.report'
    _description = 'Indian Cash Flow Statement (Schedule III)'

    _report_name = 'Cash Flow Statement (Schedule III)'
    _report_description = _lt("Indirect method under AS 3 or Ind AS 7, from the Schedule III mapping.")
    _report_sequence = 62
    _report_icon = 'payments'

    @api.model
    def _om_report_title(self):
        return self.env._("Cash Flow Statement")

    @api.model
    def _in_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _in_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._in_periods(options)
        return [
            self._in_amount_column(options, 'n', self._in_period_label(periods[0]), optional=False),
            self._in_amount_column(options, 'n1', self._in_period_label(periods[1])),
        ]

    @api.model
    def _in_standard_label(self, options):
        if options.get('division') == 'div2':
            return self.env._("Indirect method (Ind AS 7)")
        return self.env._("Indirect method (AS 3)")

    @api.model
    def _om_subtitle(self, options):
        periods = self._in_periods(options)
        return self.env._("%(standard)s. For the period %(period)s, compared with %(previous)s. %(unit)s.",
                          standard=self._in_standard_label(options), period=self._in_period_label(periods[0]),
                          previous=self._in_period_label(periods[1]), unit=self._in_unit_label(options))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _in_period_flows(self, options, period, mapping):
        """{line: amount}, {line: {part key: part}}, cash at the end, unmapped accounts of one period."""
        start = period['date_from'] - timedelta(days=1)
        opening, opening_parts, unmapped_start = self._in_bs_balances(
            options, start, self._om_year_dates(start)[0], mapping, with_earnings=False)
        closing, closing_parts, unmapped_end = self._in_bs_balances(
            options, period['date_to'], self._om_year_dates(period['date_to'])[0], mapping, with_earnings=False)
        flows, flow_parts, unmapped_pl = self._in_pl_balances(options, period['date_from'], period['date_to'], mapping)
        division = options.get('division') or 'div1'
        labels = {key: str(label) for key, label in CATEGORY_LABELS.items()}
        labels.update({key: labels[target] for key, target in SPLIT_LABELS.items()})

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
            if how == 'pbt':
                excluded = TAX_EXPENSES + (OCI if division == 'div2' else ())
                items = [pl_part(category, -balance) for category, balance in flows.items()
                         if category not in excluded]
            elif how == 'pl':
                items = [pl_part(category, flows.get(category, 0.0)) for category in categories]
            elif how == 'received':
                items = [pl_part(category, -flows.get(category, 0.0)) for category in categories]
            elif how == 'oci':
                if division == 'div2':
                    items = [pl_part(category, -flows.get(category, 0.0)) for category in categories]
            elif how == 'bs':
                items = [bs_part(category, -change(category)) for category in categories]
            elif how == 'taxes':
                items = [pl_part(category, -flows.get(category, 0.0)) if category in TAX_EXPENSES
                         else bs_part(category, -change(category)) for category in categories]
            elif how == 'capex':
                items = [pl_part(category, -flows.get(category, 0.0)) if category == 'depreciation'
                         else bs_part(category, -change(category)) for category in categories]
            elif how == 'cash_start':
                items = [bs_part(category, opening.get(category, 0.0)) for category in categories]
            values[key] = sum(item[1]['amount'] for item in items)
            parts[key] = {part_key: part for part_key, part in items if part['domains']}
        cash_end = closing.get('cash', 0.0)
        return values, parts, cash_end, unmapped_start + unmapped_end + unmapped_pl

    @api.model
    def _in_compute(self, options):
        mapping = self._in_mapping()
        periods = self._in_periods(options)
        computed = [self._in_period_flows(options, period, mapping) for period in periods]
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
    def _in_items_action(self, options, data, line_id, index):
        line_key = (line_id or '').partition('|')[0]
        if line_key == 'l-cf_cash_start':
            period = data['periods'][index]
            start = [leaf for leaf in period['domain'] if leaf[1] == '>='][0][2]
            data = {**data, 'periods': [dict(item) for item in data['periods']]}
            data['periods'][index]['domain'] = [('date', '<', start)]
        return super()._in_items_action(options, data, line_id, index)

    @api.model
    def _om_compute(self, options):
        data = self._in_compute(options)
        tree = self._in_tree(CASH_FLOW, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _in_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        currency = self._om_currency()
        for column in ('n', 'n1'):
            difference = data['values']['cf_cash_end'][column] - data['cash_end'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The cash at the end of the statement differs by %(amount)s from the cash and cash equivalents "
                    "of the Balance Sheet.", amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._in_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(standard)s, from the Schedule III mapping of the accounts. %(rounding)s",
            standard=self._in_standard_label(options), rounding=self._in_rounding_note(options))}

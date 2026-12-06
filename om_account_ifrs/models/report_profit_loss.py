from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class OmIfrsProfitLoss(models.AbstractModel):
    """Statement of Profit or Loss and Other Comprehensive Income (IAS 1), one statement, the expenses by nature
    or by function, for a period and the same period one year earlier.

    Income is printed positive and expenses negative (a line of the layout may print a debit positive instead).
    By function the expenses of the employees, the depreciation and the other operating expenses go to cost of
    sales, selling and distribution, administration or other expenses by the function of their account (the
    mapping of the company, else general and administrative); impairment losses on financial assets keep a line of
    their own in both layouts. The total comprehensive income is the change of the retained earnings and the other
    reserves that comes from the income and expenses.
    """
    _name = 'om.ifrs.profit.loss'
    _inherit = 'om.ifrs.report'
    _description = 'IFRS Statement of Profit or Loss and Other Comprehensive Income'

    _report_name = 'Statement of Profit or Loss and OCI (IFRS)'
    _report_description = _lt("Income, expenses and other comprehensive income under IAS 1, by nature or by "
                              "function.")
    _report_sequence = 71
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Profit or Loss and Other Comprehensive Income")

    @api.model
    def _om_choices(self):
        return [{'key': 'expense_method', 'label': self.env._("Expenses"), 'icon': 'segment', 'menu': 'bar',
                 'default': self.env.company.om_ifrs_expense_method or 'nature',
                 'choices': [['nature', self.env._("By nature")], ['function', self.env._("By function")]]},
                *super()._om_choices()]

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
    def _ifrs_method_label(self, options):
        if options.get('expense_method') == 'function':
            return self.env._("Expenses by function")
        return self.env._("Expenses by nature")

    @api.model
    def _om_subtitle(self, options):
        periods = self._ifrs_periods(options)
        return self._ifrs_subtitle(options, self.env._(
            "%(standard)s, %(method)s. For the period %(period)s, compared with %(previous)s. %(unit)s.",
            standard=self._ifrs_standard_label(), method=self._ifrs_method_label(options),
            period=self._ifrs_period_label(periods[0]), previous=self._ifrs_period_label(periods[1]),
            unit=self._ifrs_unit_label(options)))

    @api.model
    def _ifrs_rows(self, options):
        rows = self._ifrs_layout().PROFIT_LOSS
        return rows['function' if options.get('expense_method') == 'function' and 'function' in rows else 'nature']

    @api.model
    def _ifrs_compute(self, options):
        rows = self._ifrs_rows(options)
        mapping = self._ifrs_mapping()
        layout = mapping.layout
        periods = self._ifrs_periods(options)
        computed = [self._ifrs_pl_balances(options, period['date_from'], period['date_to'], mapping)
                    for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        line_parts = [{}, {}]
        for row in rows:
            kind, key, extra = row[0], row[1], row[4]
            names[key] = str(layout.label(row))
            if kind == 'line':
                # sign 1: a credit (income) is printed positive, a debit (expense) negative; -1 the other way
                sign = row[5] if len(row) > 5 else 1
                values[key] = {}
                for index, (balances, parts, _unmapped) in enumerate(computed):
                    values[key][columns[index]] = -sign * sum(
                        (balances.get(category, 0.0) for category in extra), 0.0) + 0.0
                    line_parts[index][key] = self._ifrs_line_parts(parts, extra, -sign)
            elif kind == 'total':
                values[key] = self._ifrs_total(values, extra, columns)
        return {
            'values': values,
            'names': names,
            'columns': columns,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _b, _p, unmapped in computed for account in unmapped}),
            'categories': [balances for balances, _parts, _unmapped in computed],
        }

    @api.model
    def _om_compute(self, options):
        data = self._ifrs_compute(options)
        tree = self._ifrs_tree(self._ifrs_rows(options), data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ifrs_extra_notices(self, options):
        return self._ifrs_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 1, %(method)s. %(rounding)s",
                                   standard=self._ifrs_standard_label(), method=self._ifrs_method_label(options),
                                   rounding=self._ifrs_rounding_note(options))}

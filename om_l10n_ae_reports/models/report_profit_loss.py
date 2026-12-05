from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .ifrs import PROFIT_LOSS

_lt = LazyTranslate(__name__)


class OmL10nAeProfitLoss(models.AbstractModel):
    """Statement of Profit or Loss and Other Comprehensive Income (IAS 1), one statement, the expenses by nature
    or by function, for a period and the same period one year earlier.

    Income is printed positive and expenses negative. By function the expenses of the employees, the depreciation
    and the other operating expenses go to cost of sales, selling and distribution, administration or other
    expenses by the function of their account (the mapping of the company, else general and administrative);
    impairment losses on financial assets keep a line of their own in both layouts. The total comprehensive income
    is the change of the retained earnings and the other reserves that comes from the income and expenses.
    """
    _name = 'om.l10n.ae.profit.loss'
    _inherit = 'om.l10n.ae.report'
    _description = 'UAE Statement of Profit or Loss and Other Comprehensive Income'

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
                 'default': self.env.company.om_ae_expense_method or 'nature',
                 'choices': [['nature', self.env._("By nature")], ['function', self.env._("By function")]]},
                *super()._om_choices()]

    @api.model
    def _ae_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _ae_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._ae_periods(options)
        return [
            self._ae_amount_column(options, 'n', self._ae_period_label(periods[0]), optional=False),
            self._ae_amount_column(options, 'n1', self._ae_period_label(periods[1])),
        ]

    @api.model
    def _ae_method_label(self, options):
        if options.get('expense_method') == 'function':
            return self.env._("Expenses by function")
        return self.env._("Expenses by nature")

    @api.model
    def _om_subtitle(self, options):
        periods = self._ae_periods(options)
        return self.env._("%(standard)s, %(method)s. For the period %(period)s, compared with %(previous)s. "
                          "%(unit)s.", standard=self._ae_standard_label(), method=self._ae_method_label(options),
                          period=self._ae_period_label(periods[0]), previous=self._ae_period_label(periods[1]),
                          unit=self._ae_unit_label(options))

    @api.model
    def _ae_rows(self, options):
        return PROFIT_LOSS['function' if options.get('expense_method') == 'function' else 'nature']

    @api.model
    def _ae_compute(self, options):
        rows = self._ae_rows(options)
        mapping = self._ae_mapping()
        periods = self._ae_periods(options)
        computed = [self._ae_pl_balances(options, period['date_from'], period['date_to'], mapping)
                    for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, label, _level, extra in rows:
            names[key] = str(label)
            if kind == 'line':
                # a credit (income) is printed positive, a debit (expense) negative
                values[key] = {}
                for index, (balances, parts, _unmapped) in enumerate(computed):
                    values[key][columns[index]] = -sum((balances.get(category, 0.0) for category in extra), 0.0) + 0.0
                    line_parts[index][key] = self._ae_line_parts(parts, extra, -1)
            elif kind == 'total':
                values[key] = {column: sum((values[item][column] for item in extra), 0.0) + 0.0
                               for column in columns}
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
        data = self._ae_compute(options)
        tree = self._ae_tree(self._ae_rows(options), data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ae_extra_notices(self, options):
        return self._ae_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(standard)s, IAS 1, %(method)s. %(rounding)s",
                                   standard=self._ae_standard_label(), method=self._ae_method_label(options),
                                   rounding=self._ae_rounding_note(options))}

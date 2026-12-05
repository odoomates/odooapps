from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .ifrs import PROFIT_LOSS

_lt = LazyTranslate(__name__)


class OmL10nSaProfitLoss(models.AbstractModel):
    """Statement of Profit or Loss and Other Comprehensive Income (IAS 1), expenses by nature or by function, for a
    period and the same period one year earlier.

    The income and expense accounts land on their line by their IFRS category. Zakat and income tax come after
    the profit before zakat and income tax; the other comprehensive income follows the profit for the year, and
    the total comprehensive income is the profit of the year in the retained earnings of the Statement of
    Financial Position.
    """
    _name = 'om.l10n.sa.profit.loss'
    _inherit = 'om.l10n.sa.report'
    _description = 'Saudi Statement of Profit or Loss and Other Comprehensive Income'

    _report_name = 'Statement of Profit or Loss and OCI (KSA)'
    _report_description = _lt("Income, expenses, zakat and other comprehensive income, by nature or by function.")
    _report_sequence = 71
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Profit or Loss and Other Comprehensive Income")

    @api.model
    def _sa_title_source(self):
        return "Statement of Profit or Loss and Other Comprehensive Income"

    @api.model
    def _om_choices(self):
        return [{'key': 'presentation', 'label': self.env._("Expenses"), 'icon': 'list', 'menu': 'bar',
                 'default': self.env.company.om_sa_pl_presentation or 'nature',
                 'choices': [['nature', self.env._("By nature")], ['function', self.env._("By function")]]},
                *super()._om_choices()]

    @api.model
    def _om_get_columns(self, options):
        periods = self._sa_two_periods(options)
        return [
            self._sa_amount_column(options, 'n', self._sa_period_label(periods[0]), optional=False),
            self._sa_amount_column(options, 'n1', self._sa_period_label(periods[1])),
        ]

    @api.model
    def _sa_presentation_label(self, options):
        if options.get('presentation') == 'function':
            return self.env._("Expenses by function")
        return self.env._("Expenses by nature")

    @api.model
    def _om_subtitle(self, options):
        periods = self._sa_two_periods(options)
        return self._sa_subtitle(options, self.env._(
            "%(standard)s. %(presentation)s. For the period %(period)s, compared with %(previous)s. %(unit)s.",
            standard=self._sa_standard_label(options), presentation=self._sa_presentation_label(options),
            period=self._sa_period_label(periods[0]), previous=self._sa_period_label(periods[1]),
            unit=self._sa_unit_label(options)))

    @api.model
    def _sa_rows(self, options):
        return PROFIT_LOSS[options.get('presentation') or 'nature']

    @api.model
    def _sa_compute(self, options):
        rows = self._sa_rows(options)
        mapping = self._sa_mapping()
        periods = self._sa_two_periods(options)
        computed = [self._sa_pl_balances(options, period['date_from'], period['date_to'], mapping)
                    for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, label, _level, extra in rows:
            names[key] = str(label)
            if kind == 'line':
                categories, sign = extra
                # an income line shows a credit as a positive amount, an expense line a debit
                values[key] = {}
                for index, (balances, parts, _unmapped) in enumerate(computed):
                    values[key][columns[index]] = -sign * sum(
                        (balances.get(category, 0.0) for category in categories), 0.0) + 0.0
                    line_parts[index][key] = self._sa_line_parts(parts, categories, -sign)
            elif kind == 'total':
                values[key] = {column: sum((sign * values[item][column] for sign, item in extra), 0.0) + 0.0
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
        data = self._sa_compute(options)
        tree = self._sa_tree(self._sa_rows(options), data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _sa_extra_notices(self, options):
        return self._sa_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(standard)s. %(presentation)s. %(rounding)s", standard=self._sa_standard_label(options),
            presentation=self._sa_presentation_label(options), rounding=self._sa_rounding_note(options))}

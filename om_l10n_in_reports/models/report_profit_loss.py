from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .schedule3 import PROFIT_LOSS, PROFIT_LOSS_RESULT

_lt = LazyTranslate(__name__)


class OmL10nInProfitLoss(models.AbstractModel):
    """Statement of Profit and Loss in the form of Schedule III of the Companies Act 2013, Division I or II, for a
    period and the same period one year earlier, with note numbers following those of the Balance Sheet.

    The income and expense accounts land on their line by their Schedule III category; the earnings per share
    lines are printed without amounts (the number of shares is not in the books). In Division II the other
    comprehensive income follows the profit for the period, and the total comprehensive income is the surplus of
    the period of the Balance Sheet; in Division I that surplus is the profit for the period.
    """
    _name = 'om.l10n.in.profit.loss'
    _inherit = 'om.l10n.in.report'
    _description = 'Indian Statement of Profit and Loss (Schedule III)'

    _report_name = 'Statement of Profit and Loss (Schedule III)'
    _report_description = _lt("Income and expenses in the form of Schedule III of the Companies Act.")
    _report_sequence = 61
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Statement of Profit and Loss")

    @api.model
    def _om_numbers(self):
        return [{'key': 'first_note', 'label': self.env._("First note number of the Balance Sheet"), 'default': 1,
                 'min': 1, 'max': 999, 'step': 1}]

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
            {'key': 'note', 'label': self.env._("Note No."), 'type': 'char'},
            self._in_amount_column(options, 'n', self._in_period_label(periods[0]), optional=False),
            self._in_amount_column(options, 'n1', self._in_period_label(periods[1])),
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._in_periods(options)
        return self.env._("%(division)s. For the period %(period)s, compared with %(previous)s. %(unit)s.",
                          division=self._in_division_label(options), period=self._in_period_label(periods[0]),
                          previous=self._in_period_label(periods[1]), unit=self._in_unit_label(options))

    @api.model
    def _in_first_note(self, options):
        """The note number of the first line: after those of the Balance Sheet at the end of the period."""
        balance_sheet = self.env['om.l10n.in.balance.sheet']
        bs_options = balance_sheet._om_normalize_options({
            'date_preset': 'custom', 'date_to': options['date_to'], 'division': options.get('division'),
            'target_move': options.get('target_move'), 'first_note': options.get('first_note'),
            'presentation_currency': options.get('presentation_currency'),
            'journal_ids': options.get('journal_ids') or [], 'ledger': options.get('ledger'),
        })
        return balance_sheet._om_prepare(bs_options)._om_compute_cached(bs_options)['next_note']

    @api.model
    def _in_compute(self, options):
        division = options.get('division') or 'div1'
        rows = PROFIT_LOSS[division]
        mapping = self._in_mapping()
        periods = self._in_periods(options)
        computed = [self._in_pl_balances(options, period['date_from'], period['date_to'], mapping)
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
                    values[key][columns[index]] = -sign * sum((balances.get(category, 0.0) for category in categories), 0.0) + 0.0
                    line_parts[index][key] = self._in_line_parts(parts, categories, -sign)
            elif kind == 'total':
                values[key] = {column: sum((sign * values[item][column] for sign, item in extra), 0.0) + 0.0
                               for column in columns}
        notes = {}
        number = self._in_first_note(options)
        for kind, key, _label, _level, extra in rows:
            if kind == 'line' and extra[0] and not self._in_is_zero(values[key]):
                notes[key] = number
                number += 1
        return {
            'values': values,
            'names': names,
            'notes': notes,
            'columns': columns,
            'result': PROFIT_LOSS_RESULT[division],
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
        data = self._in_compute(options)
        tree = self._in_tree(PROFIT_LOSS[options.get('division') or 'div1'], data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _in_extra_notices(self, options):
        return self._in_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(division)s of the Companies Act 2013. Earnings per share: see the notes (number of shares not in "
            "the books). %(rounding)s",
            division=self._in_division_label(options), rounding=self._in_rounding_note(options))}

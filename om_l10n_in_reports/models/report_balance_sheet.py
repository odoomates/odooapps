from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .schedule3 import BALANCE_SHEET_ASSET_LINES, BALANCE_SHEETS

_lt = LazyTranslate(__name__)


class OmL10nInBalanceSheet(models.AbstractModel):
    """Balance Sheet in the form of Schedule III of the Companies Act 2013, Division I (Accounting Standards) or
    Division II (Ind AS), at a date and at the end of the previous financial year, with note numbers.

    Every account lands on one line by its Schedule III category (the mapping of the company, the Indian chart it
    comes from, its tag, its type). Banks in overdraft are borrowings, customers in credit advances received,
    vendors in debit advances paid (partner by partner); trade payables are split between micro and small
    enterprises and other creditors by the MSME category of the vendor. The income and expenses of the financial
    year are the surplus of the period in the reserves, those of earlier years the surplus brought forward: both
    sides add up to the same total.
    """
    _name = 'om.l10n.in.balance.sheet'
    _inherit = 'om.l10n.in.report'
    _description = 'Indian Balance Sheet (Schedule III)'

    _report_name = 'Balance Sheet (Schedule III)'
    _report_description = _lt("Equity, liabilities and assets in the form of Schedule III of the Companies Act.")
    _report_sequence = 60
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet")

    @api.model
    def _om_numbers(self):
        return [{'key': 'first_note', 'label': self.env._("First note number"), 'default': 1, 'min': 1,
                 'max': 999, 'step': 1}]

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _in_periods(self, options):
        """The dates of the two columns: the date of the report, the end of the previous financial year."""
        date_to = fields.Date.to_date(options['date_to'])
        fiscal_start = self._om_year_dates(date_to)[0]
        previous = fiscal_start - timedelta(days=1)
        return [
            {'date_to': date_to, 'fiscal_start': fiscal_start},
            {'date_to': previous, 'fiscal_start': self._om_year_dates(previous)[0]},
        ]

    @api.model
    def _om_get_columns(self, options):
        periods = self._in_periods(options)
        return [
            {'key': 'note', 'label': self.env._("Note No."), 'type': 'char'},
            self._in_amount_column(options, 'n', self.env._("As at %s", self._om_format_date(periods[0]['date_to'])),
                                   optional=False),
            self._in_amount_column(options, 'n1', self.env._("As at %s", self._om_format_date(periods[1]['date_to']))),
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._in_periods(options)
        return self.env._("%(division)s. As at %(date)s, compared with %(previous)s. %(unit)s.",
                          division=self._in_division_label(options),
                          date=self._om_format_date(periods[0]['date_to']),
                          previous=self._om_format_date(periods[1]['date_to']), unit=self._in_unit_label(options))

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _in_compute(self, options):
        division = options.get('division') or 'div1'
        rows = BALANCE_SHEETS[division]
        asset_lines = BALANCE_SHEET_ASSET_LINES[division]
        mapping = self._in_mapping()
        periods = self._in_periods(options)
        computed = [self._in_bs_balances(options, period['date_to'], period['fiscal_start'], mapping)
                    for period in periods]
        columns = ['n', 'n1']
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, label, _level, extra in rows:
            names[key] = str(label)
            if kind == 'line':
                sign = 1 if key in asset_lines else -1
                values[key] = {}
                for index, (balances, parts, _unmapped) in enumerate(computed):
                    values[key][columns[index]] = sign * sum(balances.get(category, 0.0) for category in extra) + 0.0
                    line_parts[index][key] = self._in_line_parts(parts, extra, sign)
            elif kind == 'total':
                values[key] = {column: sum((values[item][column] for item in extra), 0.0) for column in columns}
        notes = {}
        number = int(options.get('first_note') or 1)
        for kind, key, _label, _level, _extra in rows:
            if kind == 'line' and not self._in_is_zero(values[key]):
                notes[key] = number
                number += 1
        return {
            'values': values,
            'names': names,
            'notes': notes,
            'next_note': number,
            'columns': columns,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _b, _p, unmapped in computed for account in unmapped}),
            'categories': [balances for balances, _parts, _unmapped in computed],
        }

    @api.model
    def _om_compute(self, options):
        data = self._in_compute(options)
        tree = self._in_tree(BALANCE_SHEETS[options.get('division') or 'div1'], data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _in_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        values = data['values']
        currency = self._om_currency()
        for column in ('n', 'n1'):
            difference = values['total_assets'][column] - values['total_liabilities'][column]
            if not currency.is_zero(difference):
                notices.append(self.env._(
                    "The assets and the equity and liabilities differ by %(amount)s.",
                    amount=format_amount(self.env, difference, currency)))
                break
        return notices + self._in_unmapped_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "%(division)s of the Companies Act 2013. %(rounding)s",
            division=self._in_division_label(options), rounding=self._in_rounding_note(options))}

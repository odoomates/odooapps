from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .syscohada import HAO_NOTE, INCOME_STATEMENT

_lt = LazyTranslate(__name__)


class OmL10nOhadaIncomeStatement(models.AbstractModel):
    """Compte de resultat: the income statement of the revised SYSCOHADA, normal system, as a list with the
    intermediate balances in cascade (gross margin on goods, turnover, value added, gross operating surplus,
    operating result, financial result, result of ordinary activities, result outside ordinary activities, net
    result), for a period and the same period one year earlier. Income is printed positive, expenses negative,
    as in the model.

    The accounts of classes 6, 7 and 8 land on their line (see OmOhadaMapping).
    """
    _name = 'om.l10n.ohada.income.statement'
    _inherit = 'om.l10n.ohada.report'
    _description = 'SYSCOHADA Income Statement (Compte de résultat)'

    _report_name = 'Income Statement (Compte de résultat SYSCOHADA)'
    _report_description = _lt("Income and expenses with the intermediate balances of the revised SYSCOHADA.")
    _report_sequence = 61
    _report_icon = 'monitoring'

    _ohada_rows = INCOME_STATEMENT

    @api.model
    def _om_report_title(self):
        return self.env._("Income Statement (Compte de résultat SYSCOHADA)")

    @api.model
    def _ohada_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _ohada_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._ohada_periods(options)
        return self._ohada_ref_columns() + [
            {'key': 'n', 'label': self.env._("Year N"), 'type': 'monetary', 'drill': True, 'optional': False,
             'group': self._ohada_period_label(periods[0])},
            {'key': 'n1', 'label': self.env._("Year N-1"), 'type': 'monetary', 'drill': True,
             'group': self._ohada_period_label(periods[1])},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._ohada_periods(options)
        return self.env._("From %(start)s to %(end)s, compared with %(previous)s",
                          start=self._om_format_date(periods[0]['date_from']),
                          end=self._om_format_date(periods[0]['date_to']),
                          previous=self._ohada_period_label(periods[1]))

    @api.model
    def _ohada_income_amounts(self, options, date_from, date_to, mapping):
        """({line: amount}, {line: {part key: part}}, [unmapped accounts]) of the income and expenses from
        ``date_from`` to ``date_to``, credit - debit, in the currency of the report (month by month at the average
        rate)."""
        date_from = fields.Date.to_string(date_from)
        date_to = fields.Date.to_string(date_to)
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        amounts = {}
        parts = {}
        unmapped = []
        for account, _partner, balance in report._ohada_balances(domain, mapping, flow=True, split=False):
            if not mapping.is_earnings(account) or account.account_type == 'equity_unaffected':
                continue
            line, source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unmapped.append(account)
            amounts[line] = amounts.get(line, 0.0) - balance
            key, part_domain = report._ohada_account_part(account, None)
            report._ohada_add_part(parts, line, key, report._odr_account_name(account), {'amount': -balance},
                                   part_domain)
        return amounts, parts, unmapped

    @api.model
    def _ohada_part_values(self, index, line_key, part):
        return {'n1' if index else 'n': part['values'].get('amount', 0.0)}

    @api.model
    def _ohada_compute(self, options):
        periods = self._ohada_periods(options)
        mapping = self._ohada_mapping()
        computed = [self._ohada_income_amounts(options, period['date_from'], period['date_to'], mapping)
                    for period in periods]
        values = {}
        names = {}
        rows = self._ohada_rows
        for kind, key, label, _level, _extra in rows:
            names[key] = str(label)
            if kind == 'line':
                values[key] = {column: computed[index][0].get(key, 0.0) for index, column in enumerate(('n', 'n1'))}
        self._ohada_totals(rows, values, ('n', 'n1'))
        return {
            'values': values,
            'names': names,
            'periods': [{'parts': parts, 'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for period, (_amounts, parts, _unmapped) in zip(periods, computed, strict=False)],
            'column_periods': {'n': 0, 'n1': 1},
            'unmapped': sorted({account.id for _a, _p, unmapped in computed for account in unmapped}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._ohada_compute(options)
        tree = self._ohada_tree(self._ohada_rows, data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _ohada_extra_notices(self, options):
        return self._ohada_unmapped_notice(self._om_compute_cached(options))

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._("%(layout)s Amounts in %(currency)s.", layout=self._ohada_layout_note(),
                                   currency=self._om_currency().name)}


class OmL10nOhadaHaoNote(models.AbstractModel):
    """Note on the items outside ordinary activities (HAO, class 8): the disposals of fixed assets (proceeds,
    book value, gain or loss), the other HAO income and expenses, the employee profit-sharing and the income tax,
    account by account, for a period and the same period one year earlier."""
    _name = 'om.l10n.ohada.hao.note'
    _inherit = 'om.l10n.ohada.income.statement'
    _description = 'SYSCOHADA Note: Items Outside Ordinary Activities'

    _report_name = 'Note: Items Outside Ordinary Activities (HAO)'
    _report_description = _lt("Disposals of fixed assets and the other items of class 8, account by account.")
    _report_sequence = 66
    _report_icon = 'swap_horiz'
    _report_expand_default = True

    _ohada_rows = HAO_NOTE

    @api.model
    def _om_report_title(self):
        return self.env._("Note: Items Outside Ordinary Activities (HAO)")

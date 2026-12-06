from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .hgb import DEFAULT_FUNCTIONS, OPERATING_TAGS, income_rows

_lt = LazyTranslate(__name__)

COLUMNS = ('current', 'previous')


class OmL10nDeGuv(models.AbstractModel):
    """Gewinn- und Verlustrechnung: the income statement of § 275 HGB in stepped form, by the nature of expense
    method (Gesamtkostenverfahren, § 275 (2)) or by the cost of sales method (Umsatzkostenverfahren, § 275 (3)),
    for a period and the same period one year earlier; small and medium-sized companies may start with the gross
    result (§ 276 HGB), micro companies show the eight items of § 275 (5) HGB.

    The income and expense accounts land on their item by the HGB tag the German localization gives them. For the
    cost of sales method, the operating expenses are spread over production, selling, administration and other
    operating expenses by the mapping of the company (Configuration > Cost of Sales Mapping), the others by their
    item (materials to the cost of sales, advertising and delivery to selling, the rest to administration).
    """
    _name = 'om.l10n.de.guv'
    _inherit = 'om.l10n.de.report'
    _description = 'German Income Statement (GuV)'

    _report_name = 'Income Statement (GuV)'
    _report_description = _lt("Income and expenses in the stepped form of § 275 HGB.")
    _report_sequence = 61
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Income Statement (GuV)")

    @api.model
    def _om_choices(self):
        labels = dict(self.env['res.company']._fields['om_de_pl_method']._description_selection(self.env))
        method = {'key': 'method', 'label': self.env._("Method"), 'icon': 'account_tree', 'menu': 'bar',
                  'default': self.env.company.om_de_pl_method or 'nature',
                  'choices': [[key, labels[key]] for key in ('nature', 'cost_of_sales')]}
        return [self._de_size_choice(), method, self._odr_target_move_choice()]

    @api.model
    def _om_toggles(self):
        return super()._om_toggles() + [{
            'key': 'gross_result', 'label': self.env._("Start with the gross result (§ 276 HGB)"), 'default': False,
            'help': self.env._("Small and medium-sized companies may show revenue, changes in inventories, own work "
                               "capitalised, other operating income and cost of materials as one item (with the "
                               "cost of sales method: revenue, cost of sales and other operating income).")}]

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _de_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        return [
            {'date_from': date_from, 'date_to': date_to},
            {'date_from': date_from - relativedelta(years=1), 'date_to': date_to - relativedelta(years=1)},
        ]

    @api.model
    def _de_period_label(self, period):
        return self.env._("%(start)s - %(end)s", start=self._om_format_date(period['date_from']),
                          end=self._om_format_date(period['date_to']))

    @api.model
    def _om_get_columns(self, options):
        periods = self._de_periods(options)
        return [
            {'key': 'current', 'label': self.env._("Fiscal year"), 'type': 'monetary', 'drill': True,
             'optional': False, 'group': self._de_period_label(periods[0])},
            {'key': 'previous', 'label': self.env._("Previous year"), 'type': 'monetary', 'drill': True,
             'group': self._de_period_label(periods[1])},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._de_periods(options)
        method = dict(self._om_choices()[1]['choices']).get(options.get('method'), '')
        return self.env._("From %(start)s to %(end)s, compared with %(previous)s - %(method)s",
                          start=self._om_format_date(periods[0]['date_from']),
                          end=self._om_format_date(periods[0]['date_to']),
                          previous=self._de_period_label(periods[1]), method=method)

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    @api.model
    def _de_functions(self):
        """{account id: [(function, share)]}: the cost of sales mapping of the companies of the report."""
        functions = {}
        for mapping in self.env['om.l10n.de.cost.function'].search(
                [('company_id', 'in', self._odr_company_ids())]):
            functions.setdefault(mapping.account_id.id, []).append((mapping.function, mapping.percent / 100.0))
        return functions

    @api.model
    def _de_spread(self, account, item, functions):
        """[(function, share)] of an operating expense: its mapping, the rest to the function of its item."""
        spread = list(functions.get(account.id) or [])
        rest = 1.0 - sum(share for _function, share in spread)
        if rest > 1e-9:
            spread.append((DEFAULT_FUNCTIONS.get(item, 'administration'), rest))
        return spread

    @api.model
    def _de_period_sources(self, options, period, tags, functions):
        """({source: {part key: part}}, [accounts without a tag]) of ``period``: the balances of the income and
        expense accounts by tag item, and by function ('f:<function>') for the operating expenses."""
        date_from = fields.Date.to_string(period['date_from'])
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        sources = {}
        unknown = []
        for account, _partner, balance in report._de_balances(domain, flow=True):
            if account.internal_group not in ('income', 'expense'):
                continue
            item, known = report._de_income_item(account, tags)
            if not known:
                unknown.append(account)
            key, part_domain = report._de_account_part(account, None)
            name = report._odr_account_name(account)
            report._de_add_part(sources, item, key, name, balance, part_domain)
            if item in OPERATING_TAGS:
                for function, share in report._de_spread(account, item, functions):
                    report._de_add_part(sources, 'f:%s' % function, key, name, balance * share, part_domain)
        return sources, unknown

    @api.model
    def _de_compute(self, options):
        periods = self._de_periods(options)
        tags = self._de_tags()
        functions = self._de_functions() if options.get('method') == 'cost_of_sales' else {}
        computed = [self._de_period_sources(options, period, tags, functions) for period in periods]
        rows = income_rows(options.get('method'), options.get('size') or 'large', options.get('gross_result'))
        values = {}
        names = {}
        line_parts = [{}, {}]
        for kind, key, _level, sign, sources in rows:
            names[key] = self._de_label(key)
            if kind == 'line':
                values[key] = {}
                for index, column in enumerate(COLUMNS):
                    merged = {}
                    for source in sources:
                        for part_key, part in (computed[index][0].get(source) or {}).items():
                            target = merged.setdefault(part_key, {'name': part['name'], 'value': 0.0,
                                                                  'domains': []})
                            # an income shows its credit, an expense its debit, as a positive amount
                            target['value'] += part['value'] * -sign
                            target['domains'] += part['domains']
                    values[key][column] = sum(part['value'] for part in merged.values())
                    if merged:
                        line_parts[index][key] = merged
        for kind, key, _level, sign, sources in rows:
            if kind == 'group':
                values[key] = {column: sum(values[sub][column] for sub in sources) for column in COLUMNS}
        for kind, key, _level, sign, sources in rows:
            if kind == 'total':
                values[key] = {column: sum(item_sign * values[item][column] for item_sign, item in sources)
                               for column in COLUMNS}
        return {
            'rows': [(kind, key, level) for kind, key, level, _sign, _sources in rows],
            'values': values,
            'names': names,
            'columns': COLUMNS,
            'periods': [{'parts': line_parts[index],
                         'domain': [('date', '>=', fields.Date.to_string(period['date_from'])),
                                    ('date', '<=', fields.Date.to_string(period['date_to']))]}
                        for index, period in enumerate(periods)],
            'column_periods': {'previous': 1},
            'unknown': sorted({account.id for _s, unknown in computed for account in unknown}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._de_compute(options)
        tree = self._de_tree(data['rows'], data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _de_result_key(self, options):
        """The key of the net income or net loss for the year in the rows of ``options``."""
        if options.get('size') == 'micro':
            return 'm8'
        return 'u16' if options.get('method') == 'cost_of_sales' else 'g17'

    @api.model
    def _de_extra_notices(self, options):
        data = self._om_compute_cached(options)
        notices = []
        if options.get('gross_result') and options.get('size') not in ('small', 'medium'):
            notices.append(self.env._(
                "The gross result of § 276 HGB is for small and medium-sized companies only: choose that size to "
                "use it."))
        return notices + self._de_unknown_notice(data)

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Stepped form of § 275 HGB. Amounts in %(currency)s.", currency=self._om_currency().name)}

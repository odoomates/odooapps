import hashlib

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class OmDynamicReportCashForecast(models.AbstractModel):
    """Cash Forecast: the opening balance, the receipts and the payments
    expected and the closing balance of each week or month; a receipt or a
    payment unfolds into its partners, a partner into the documents.

    The figures are those of the printed Cash Forecast: the same method lists
    what is expected and the same one lays it out in the periods. With several
    companies in the company switcher, their forecasts are added up, in the
    currency of the report.
    """
    _name = 'om.dynamic.report.cash.forecast'
    _inherit = 'om.dynamic.report'
    _odr_ledger = False
    _description = 'Dynamic Cash Forecast'

    _report_name = 'Cash Forecast'
    _report_description = _lt("Receipts and payments expected by week or month, and the cash left after them.")
    _report_section = 'statements'
    _report_sequence = 4
    _report_icon = 'savings'
    _report_group = 'account.group_account_readonly,account.group_account_invoice'
    # one date: the first day of the forecast
    _report_date_mode = 'as_of'
    _report_default_preset = 'today'

    @api.model
    def _om_report_title(self):
        return self.env._("Cash Forecast")

    # ------------------------------------------------------------------
    # Options: those of the Cash Forecast wizard
    # ------------------------------------------------------------------

    @api.model
    def _om_date_presets(self):
        return [
            {'key': 'today', 'label': self.env._("From today")},
            {'key': 'this_month', 'label': self.env._("From the start of this month")},
            {'key': 'next_month', 'label': self.env._("From the start of next month")},
        ]

    @api.model
    def _om_preset_dates(self, preset, today):
        start = {
            'this_month': today + relativedelta(day=1),
            'next_month': today + relativedelta(months=1, day=1),
        }.get(preset, today)
        return False, start

    @api.model
    def _om_choices(self):
        return [
            {'key': 'period_type', 'label': self.env._("By"), 'icon': 'calendar_month', 'menu': 'bar',
             'default': 'month', 'summary': False,
             'choices': [['week', self.env._("Weeks")], ['month', self.env._("Months")]]},
            {'key': 'overdue', 'label': self.env._("Overdue Invoices and Bills"), 'default': 'include',
             'choices': [['include', self.env._("Expected now, in an Overdue column")],
                         ['exclude', self.env._("Left out")]]},
        ]

    @api.model
    def _om_numbers(self):
        return [{'key': 'period_count', 'label': self.env._("Number of Periods"), 'default': 12, 'min': 1, 'max': 60,
                 'step': 1}]

    @api.model
    def _om_toggles(self):
        return [{'key': 'include_drafts', 'label': self.env._("Include Draft Invoices and Bills"), 'default': False}]

    @api.model
    def _odr_start_label(self, options):
        values = {'date': self._om_format_date(options['date_to']), 'count': options['period_count']}
        if options['period_type'] == 'week':
            return self.env._("From %(date)s, weeks: %(count)s", **values)
        return self.env._("From %(date)s, months: %(count)s", **values)

    @api.model
    def _om_period_label(self, options):
        return self._odr_start_label(options)

    @api.model
    def _om_subtitle(self, options):
        return self._odr_start_label(options)

    @api.model
    def _om_notice(self, options):
        if self._om_compute_cached(options)['lowest'] < 0:
            return self.env._("The cash balance is expected to go negative.")
        return super()._om_notice(options)

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    @api.model
    def _odr_forecast_companies(self):
        """The companies to forecast: the forecast of a company holds the one of its branches."""
        companies = self.env.companies
        return companies.filtered(lambda company: not (company.parent_ids - company) & companies)

    @api.model
    def _odr_wizard(self, options, company):
        """The wizard of the printed forecast with the options of the report, not saved."""
        return self.env['account.cash.forecast.report'].with_company(company).new({
            'company_id': company.id,
            'date_from': options['date_to'],
            'period_type': options['period_type'],
            'period_count': options['period_count'],
            'overdue': options['overdue'],
            'include_drafts': options['include_drafts'],
        })

    @api.model
    def _odr_forecast(self, options):
        """The forecast of the companies, as the printed report gets it."""
        items, opening = [], 0.0
        for company in self._odr_forecast_companies():
            wizard = self._odr_wizard(options, company)
            forecast = self._odr_source().with_company(company)
            for item in forecast._get_forecast_items(wizard, wizard._get_periods()[-1][1]):
                items.append({**item, 'amount': self._odr_convert(item['amount'], company)})
            opening += self._odr_convert(forecast._get_opening_balance(wizard), company)
        wizard = self._odr_wizard(options, self.env.company)
        return self._odr_source()._build_forecast(wizard, wizard._get_periods(), items, opening, self._om_currency())

    @api.model
    def _odr_source(self):
        return self.env['report.om_account_cash_forecast.report_cash_forecast']

    @api.model
    def _odr_columns(self, options):
        """[(key, label, last day)] of the columns, as the printed report lays them out."""
        columns = [('overdue', self.env._("Overdue"), False)] if options['overdue'] == 'include' else []
        for index, (_start, end, label) in enumerate(self._odr_wizard(options, self.env.company)._get_periods()):
            columns.append(('period%s' % index, label, end))
        return columns

    @api.model
    def _om_get_columns(self, options):
        columns = [{'key': 'date', 'label': self.env._("Expected On"), 'type': 'date', 'detail_only': True}]
        columns += [{'key': key, 'label': label, 'type': 'monetary', 'drill': True}
                    for key, label, _end in self._odr_columns(options)]
        return columns + [{'key': 'total', 'label': self.env._("Total"), 'type': 'monetary', 'drill': True}]

    @api.model
    def _om_note_scope(self, options, column_key):
        # a note stays on its week or month when the first day of the forecast moves
        for key, _label, end in self._odr_columns(options):
            if key == column_key and end:
                return options['period_type'], False, fields.Date.to_string(end)
        return column_key, False, False

    @api.model
    def _odr_tree(self, options):
        forecast = self._odr_forecast(options)
        keys = [key for key, *_rest in self._odr_columns(options)]

        def values(amounts, total=None):
            result = dict(zip(keys, amounts, strict=True))
            return result if total is None else {**result, 'total': total}

        name = self.env._("Opening balance")
        nodes = [self._odr_node('opening', name, self._om_line(
            'opening', name, values(forecast['opening']), kind='opening', drill=True,
            drill_label=self.env._("Cash entries")))]
        for section in forecast['sections']:
            section_id = section['key']
            rows = [self._odr_row_node(row, section_id, values) for row in section['rows']]
            nodes.append(self._odr_node(section_id, section['name'], self._om_line(
                section_id, section['name'], values(section['totals'], section['total']), kind='group',
                has_children=bool(rows), count=len(rows), unfolded=True), rows))
        name = self.env._("Net cash flow")
        nodes.append(self._odr_node('net', name, self._om_line(
            'net', name, values(forecast['net'], forecast['net_total']), kind='group')))
        return nodes, values(forecast['closing'])

    @api.model
    def _odr_row_node(self, row, section_id, values):
        row_id = '%s|%s' % (section_id, row['key'])
        partners = []
        for partner in row['partners']:
            # the printed report groups the partners by name
            digest = hashlib.sha256(partner['name'].encode()).hexdigest()[:12]
            partner_id = '%s|partner%s' % (row_id, digest)
            documents = self._odr_document_nodes(partner, partner_id, values)
            partners.append(self._odr_node(partner_id, partner['name'], self._om_line(
                partner_id, partner['name'], values(partner['amounts'], partner['total']), parent_id=row_id, level=2,
                kind='leaf', has_children=bool(documents), drill=True, drill_label=self.env._("Documents")),
                documents))
        return self._odr_node(row_id, row['name'], self._om_line(
            row_id, row['name'], values(row['amounts'], row['total']), parent_id=section_id, level=1, kind='group',
            has_children=bool(partners), count=len(partners), drill=True, drill_label=self.env._("Documents")),
            partners)

    @api.model
    def _odr_document_nodes(self, partner, partner_id, values):
        """A line per document of a partner, its amounts in the periods they are expected in."""
        currency = self._om_currency()
        documents = {}
        for column, item in partner['items']:
            record = item.get('record')
            key = '%s-%s' % (record._name, record.id) if record else 'other'
            document = documents.setdefault(key, {
                'record': record, 'dates': set(), 'amounts': [0.0] * len(partner['amounts'])})
            document['amounts'][column] += item['amount']
            document['dates'].add(item['date'])
        nodes = []
        for key, document in sorted(documents.items(), key=lambda entry: (min(entry[1]['dates']), entry[0])):
            record = document['record']
            name = record.display_name if record else partner['name']
            amounts = [currency.round(amount) for amount in document['amounts']]
            node_id = '%s|%s' % (partner_id, key)
            line = self._om_line(
                node_id, name, {**values(amounts, currency.round(sum(amounts))),
                                'date': fields.Date.to_string(min(document['dates']))},
                parent_id=partner_id, level=3, kind='detail',
                open_record=(record._name, record.id) if record else False)
            nodes.append(self._odr_node(node_id, name, line))
        return nodes

    @api.model
    def _om_compute(self, options):
        data = super()._om_compute(options)
        data['lowest'] = min(data['total'].values())
        return data

    @api.model
    def _om_total(self, data, options):
        return self._om_line('total', self.env._("Closing balance"), data['total'], kind='total')

    # ------------------------------------------------------------------
    # Drill-down
    # ------------------------------------------------------------------

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'total')

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        """The documents of a figure; the cash entries of the opening balance."""
        if line_id == 'opening':
            domain = Domain.OR(
                self._odr_source()._get_opening_domain(self._odr_wizard(options, company))
                for company in self._odr_forecast_companies())
            return self._odr_journal_items_action(list(domain), self.env._("Opening balance"))
        node = self._om_find_node(self._om_compute_cached(options)['tree'], line_id)
        if not node:
            return False
        ids, models_found = set(), set()
        todo = [node]
        while todo:
            current = todo.pop()
            todo += current['children']
            record = current['line']['open']
            if record and (column_key == 'total' or current['line']['values'].get(column_key)):
                models_found.add(record['res_model'])
                ids.add(record['res_id'])
        if len(models_found) != 1:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': node['name'],
            'res_model': models_found.pop(),
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('id', 'in', sorted(ids))],
            'context': {'create': False, 'active_test': False},
            'target': 'current',
        }

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

from .report_uk import is_earnings
from .uk import F1_LINES, F2_LINES, FORMAT_1, FORMAT_2, MICRO_LINES, MICRO_PL, OPERATING

_lt = LazyTranslate(__name__)


class OmL10nUkProfitLoss(models.AbstractModel):
    """Profit and Loss Account Format 1 of Schedule 1 to SI 2008/409 (Section B), by function: turnover, cost
    of sales, gross profit, distribution costs, administrative expenses, other operating income, financial items,
    tax and the profit or loss for the financial year, for a period and the same period one year earlier.

    Every income or expense account has a nature (the item of Format 2) and, for the operating expenses, a
    function (cost of sales, distribution or administrative): Format 1 shows the functions, Format 2 the
    natures.
    """
    _name = 'om.l10n.uk.profit.loss'
    _inherit = 'om.l10n.uk.report'
    _description = 'UK Profit and Loss Account (Format 1)'

    _report_name = 'Profit and Loss Account (Format 1)'
    _report_description = _lt("Profit and loss account by function, Format 1 of SI 2008/409.")
    _report_sequence = 61
    _report_icon = 'monitoring'

    @api.model
    def _om_report_title(self):
        return self.env._("Profit and Loss Account (Format 1)")

    @api.model
    def _uk_rows(self, options):
        return FORMAT_1

    @api.model
    def _uk_line_of(self, nature, function):
        """The line of an income or expense account of ``nature`` and ``function``."""
        return F1_LINES[function if nature in OPERATING else nature]

    @api.model
    def _uk_periods(self, options):
        date_from = fields.Date.to_date(options['date_from'])
        date_to = fields.Date.to_date(options['date_to'])
        previous_from, previous_to = date_from - relativedelta(years=1), date_to - relativedelta(years=1)
        return [
            {'column': 'n', 'date_from': date_from, 'date_to': date_to,
             'label': self.env._("%(start)s - %(end)s", start=self._om_format_date(date_from),
                                 end=self._om_format_date(date_to))},
            {'column': 'n1', 'date_from': previous_from, 'date_to': previous_to,
             'label': self.env._("%(start)s - %(end)s", start=self._om_format_date(previous_from),
                                 end=self._om_format_date(previous_to))},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._uk_periods(options)
        subtitle = self.env._("From %(start)s to %(end)s, compared with %(previous)s",
                              start=self._om_format_date(periods[0]['date_from']),
                              end=self._om_format_date(periods[0]['date_to']), previous=periods[1]['label'])
        crn = self._uk_crn()
        return subtitle + (' - ' + self.env._("Company number %(crn)s", crn=crn) if crn else '')

    @api.model
    def _uk_period_data(self, options, period, mapping):
        date_from = fields.Date.to_string(period['date_from'])
        date_to = fields.Date.to_string(period['date_to'])
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        signs = {key: extra for kind, key, _level, extra in self._uk_rows(options) if kind == 'line'}
        amounts = {}
        parts = {}
        unknown = set()
        for account, _partner, balance in report._uk_balances(domain, flow=True):
            if not is_earnings(account):
                continue
            (nature, function), source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unknown.add(account.id)
            line = self._uk_line_of(nature, function)
            value = -balance if signs[line] > 0 else balance
            report._uk_add(amounts, parts, line, 'acc-%s' % account.id, report._odr_account_name(account), value,
                           account=account)
        return amounts, parts, unknown


class OmL10nUkProfitLossNature(models.AbstractModel):
    """Profit and Loss Account Format 2 of Schedule 1 to SI 2008/409 (Section B), by nature: change in stocks,
    own work capitalised, raw materials and other external charges, staff costs, depreciation and other
    operating expenses."""
    _name = 'om.l10n.uk.profit.loss.nature'
    _inherit = 'om.l10n.uk.profit.loss'
    _description = 'UK Profit and Loss Account (Format 2)'

    _report_name = 'Profit and Loss Account (Format 2)'
    _report_description = _lt("Profit and loss account by nature, Format 2 of SI 2008/409.")
    _report_sequence = 62

    @api.model
    def _om_report_title(self):
        return self.env._("Profit and Loss Account (Format 2)")

    @api.model
    def _uk_rows(self, options):
        return FORMAT_2

    @api.model
    def _uk_line_of(self, nature, function):
        return F2_LINES[nature]


class OmL10nUkMicroProfitLoss(models.AbstractModel):
    """The micro-entity profit and loss account (Section C of Schedule 1 to SI 2008/409): items A to H."""
    _name = 'om.l10n.uk.micro.profit.loss'
    _inherit = 'om.l10n.uk.profit.loss'
    _description = 'UK Micro-entity Profit and Loss Account'

    _report_name = 'Micro-entity Profit and Loss Account'
    _report_description = _lt("Micro-entity profit and loss account of SI 2008/409.")
    _report_sequence = 64

    @api.model
    def _om_report_title(self):
        return self.env._("Micro-entity Profit and Loss Account")

    @api.model
    def _uk_rows(self, options):
        return MICRO_PL

    @api.model
    def _uk_line_of(self, nature, function):
        return MICRO_LINES[nature]

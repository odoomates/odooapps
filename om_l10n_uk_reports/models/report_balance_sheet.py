from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import format_amount
from odoo.tools.translate import LazyTranslate

from .report_uk import is_earnings
from .uk import ASSET_CATEGORIES, BALANCE_SHEET, MICRO_BALANCE_SHEET, micro_bs_line

_lt = LazyTranslate(__name__)


class OmL10nUkBalanceSheet(models.AbstractModel):
    """Balance Sheet Format 1 of Schedule 1 to SI 2008/409 (Section B): items A to K with their Roman and arabic
    sub-items, net assets equal to the capital and reserves, at a date and at the end of the previous fiscal
    year.

    Every balance sheet account lands on its sub-item (mapping of the company, UK chart by the code prefix, else
    its type); the accounts that change side with their balance go to the debtors when in debit and to the
    creditors when in credit (customers and vendors partner by partner, a bank account in overdraft under bank
    loans and overdrafts). The income and expenses not closed yet are in the profit and loss account (K.V).
    """
    _name = 'om.l10n.uk.balance.sheet'
    _inherit = 'om.l10n.uk.report'
    _description = 'UK Balance Sheet (Format 1)'

    _report_name = 'Balance Sheet (Format 1)'
    _report_description = _lt("Balance Sheet Format 1 of the UK Small Companies Regulations (SI 2008/409).")
    _report_sequence = 60
    _report_icon = 'account_balance'
    _report_date_mode = 'as_of'

    @api.model
    def _om_report_title(self):
        return self.env._("Balance Sheet (Format 1)")

    @api.model
    def _uk_rows(self, options):
        return BALANCE_SHEET

    @api.model
    def _uk_line_of(self, category):
        """The line of the report a category of Format 1 goes to."""
        return category

    @api.model
    def _uk_periods(self, options):
        date_to = fields.Date.to_date(options['date_to'])
        fiscal_start = self._om_year_dates(date_to)[0]
        previous = fiscal_start - timedelta(days=1)
        return [
            {'column': 'n', 'date_to': date_to, 'fiscal_start': fiscal_start,
             'label': self._om_format_date(date_to)},
            {'column': 'n1', 'date_to': previous, 'fiscal_start': self._om_year_dates(previous)[0],
             'label': self._om_format_date(previous)},
        ]

    @api.model
    def _om_subtitle(self, options):
        periods = self._uk_periods(options)
        subtitle = self.env._("As at %(date)s, compared with %(previous)s",
                              date=self._om_format_date(periods[0]['date_to']),
                              previous=self._om_format_date(periods[1]['date_to']))
        crn = self._uk_crn()
        return subtitle + (' - ' + self.env._("Company number %(crn)s", crn=crn) if crn else '')

    @api.model
    def _uk_period_data(self, options, period, mapping):
        date_to = fields.Date.to_string(period['date_to'])
        fiscal_start = fields.Date.to_string(period['fiscal_start'])
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        amounts = {}
        parts = {}
        unknown = set()
        earnings = self.env['account.account']
        for account, partner_id, balance in report._uk_balances(base):
            if is_earnings(account):
                earnings |= account
                continue
            rule, source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unknown.add(account.id)
            category = report._uk_bs_category(account, rule, balance)
            value = balance if category in ASSET_CATEGORIES else -balance
            report._uk_add(amounts, parts, self._uk_line_of(category), 'acc-%s' % account.id,
                           report._odr_account_name(account), value, account=account, partner_id=partner_id)
        if earnings:
            # the income and expenses of the fiscal year are its result, those of the years before (not closed
            # by a closing entry yet) the profits brought forward: both in the profit and loss account (K.V)
            line = self._uk_line_of('k5_profit_loss')
            total = sum(balance for _a, _p, balance in report._uk_balances(
                base + [('account_id', 'in', earnings.ids)]))
            current = sum(balance for _a, _p, balance in report._uk_balances(
                base + [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]))
            for key, name, value, domain in (
                    ('earnings-current', self.env._("Profit or loss of the financial year"), -current,
                     [('account_id', 'in', earnings.ids), ('date', '>=', fiscal_start)]),
                    ('earnings-previous', self.env._("Profits or losses of earlier years, not closed yet"),
                     -(total - current), [('account_id', 'in', earnings.ids), ('date', '<', fiscal_start)])):
                if not report._om_currency().is_zero(value):
                    report._uk_add(amounts, parts, line, key, name, value, domain=domain)
        return amounts, parts, unknown

    @api.model
    def _uk_check_keys(self):
        return 'net_assets', 'k_total'

    @api.model
    def _uk_extra_notices(self, options, data):
        net_key, capital_key = self._uk_check_keys()
        currency = self._om_currency()
        for column, net in data['values'][net_key].items():
            difference = net - data['values'][capital_key][column]
            if not currency.is_zero(difference):
                return [self.env._("The net assets and the capital and reserves differ by %(amount)s.",
                                   amount=format_amount(self.env, difference, currency))]
        return []


class OmL10nUkMicroBalanceSheet(models.AbstractModel):
    """The micro-entity balance sheet (Format 1 of Section C of Schedule 1 to SI 2008/409): the letters A to K
    only, each the total of the sub-items of Format 1 under the same letter."""
    _name = 'om.l10n.uk.micro.balance.sheet'
    _inherit = 'om.l10n.uk.balance.sheet'
    _description = 'UK Micro-entity Balance Sheet'

    _report_name = 'Micro-entity Balance Sheet'
    _report_description = _lt("Micro-entity balance sheet of the UK Small Companies Regulations (SI 2008/409).")
    _report_sequence = 63

    @api.model
    def _om_report_title(self):
        return self.env._("Micro-entity Balance Sheet")

    @api.model
    def _uk_rows(self, options):
        return MICRO_BALANCE_SHEET

    @api.model
    def _uk_line_of(self, category):
        return micro_bs_line(category)

    @api.model
    def _uk_check_keys(self):
        return 'm_net_assets', 'm_k'

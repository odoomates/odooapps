from datetime import timedelta
from itertools import product

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _


class ReportCurrency(models.AbstractModel):
    """The companies an accounting report covers and how their amounts are converted to the currency of the
    report (IAS 21): the balances at the closing rate of the end date, the income, the expense and the cash
    flows month by month at the average rate of each month. The difference of the two is the currency
    translation adjustment, in the equity.

    The PDF reports and the dynamic reports share it. A report gives:

    - ``_fx_companies``: the ``company_ids`` of the context, or the company of the context, or the companies
      selected in the company switcher;
    - ``_fx_currency``: the currency of the report, the one of the company of the context by default;
    - ``_fx_rate_date``: the closing date, ``fx_rate_date`` of the context by default;
    - ``_fx_period_start``: the start of the period, ``fx_period_start`` of the context by default.
    """
    _name = 'om.report.currency'
    _description = 'Companies and Currencies of a Report'

    # ------------------------------------------------------------------
    # What the report covers
    # ------------------------------------------------------------------

    @api.model
    def _fx_companies(self):
        """The companies of the report: those of the context, or those selected in the company switcher."""
        context = self.env.context
        if context.get('company_ids'):
            return self.env['res.company'].browse(context['company_ids'])
        # a report of one company: the company of the context
        if context.get('company_id'):
            return self.env['res.company'].browse(context['company_id'])
        return self.env.companies

    @api.model
    def _fx_several_companies(self):
        """Whether the report covers more than one company."""
        return len(self._fx_companies()) > 1

    @api.model
    def _fx_company(self):
        """The company of the report, whose currency and rates it uses."""
        return self.env['res.company'].browse(self.env.context.get('company_id')) or self.env.company

    @api.model
    def _fx_currency(self):
        return self._fx_company().currency_id

    @api.model
    def _fx_rate_company(self):
        """The company whose rates convert the amounts."""
        return self._fx_company()

    @api.model
    def _fx_rate_date(self):
        return self.env.context.get('fx_rate_date') or fields.Date.context_today(self)

    @api.model
    def _fx_period_start(self):
        return self.env.context.get('fx_period_start') or False

    @api.model
    def _fx_converts(self):
        """Whether some companies of the report keep their books in another currency."""
        return bool(self._fx_companies().currency_id - self._fx_currency())

    # ------------------------------------------------------------------
    # Conversion
    # ------------------------------------------------------------------

    @api.model
    def _fx_convert(self, amount, company, date=None):
        """``amount``, in the currency of ``company``, in the currency of the report, at the rate of
        ``date`` (the end of the period by default: the closing rate), rounded to that currency: the
        converted amounts then add up to the totals printed, and the two sides of a balance sheet agree."""
        currency = self._fx_currency()
        if not amount or company.currency_id == currency:
            return amount
        date = date or self._fx_rate_date()
        return currency.round(company.currency_id._convert(amount, currency, self._fx_rate_company(), date, round=False))

    @api.model
    def _fx_average_factor(self, from_currency, start, end):
        """The average rate from ``from_currency`` to the currency of the report over the days from
        ``start`` to ``end``: each rate weighed by the days it applies."""
        to_currency = self._fx_currency()
        if from_currency == to_currency:
            return 1.0
        start, end = fields.Date.to_date(start), fields.Date.to_date(end)
        company = self._fx_rate_company()
        # kept for the transaction: the precommit data does not survive a commit or a rollback, so a rate
        # created and rolled back is not remembered
        cache = self.env.cr.precommit.data.setdefault('accounting_pdf_reports.average_rates', {})
        key = (from_currency.id, to_currency.id, company.id, start, end)
        if key not in cache:
            # a rate applies from the day after its date: the days the rates change split the period
            changes = self.env['res.currency.rate'].sudo().search([
                ('currency_id', 'in', (from_currency | to_currency).ids), ('company_id', 'in', (False, company.id)),
                ('name', '>=', start), ('name', '<', end)])
            boundaries = sorted({start} | {day + timedelta(days=1) for day in changes.mapped('name')})
            total = 0.0
            for index, first in enumerate(boundaries):
                last = boundaries[index + 1] - timedelta(days=1) if index + 1 < len(boundaries) else end
                days = (last - first).days + 1
                total += days * self.env['res.currency']._get_conversion_rate(from_currency, to_currency, company, first)
            cache[key] = total / ((end - start).days + 1)
        return cache[key]

    @api.model
    def _fx_convert_flow(self, amount, company, month):
        """An amount of the month starting on ``month``, at the average rate of the month (of its
        days in the period)."""
        if not amount or company.currency_id == self._fx_currency():
            return amount
        month = fields.Date.to_date(month)
        start = month
        end = month + relativedelta(months=1, days=-1)
        period_start = self._fx_period_start()
        period_end = self._fx_rate_date()
        if period_start:
            start = max(start, fields.Date.to_date(period_start))
        if period_end:
            end = min(end, fields.Date.to_date(period_end))
        if start > end:
            start = end
        # rounded to the currency of the report, as _fx_convert
        return self._fx_currency().round(amount * self._fx_average_factor(company.currency_id, start, end))

    @api.model
    def _fx_analytic_ids(self):
        """The ids of the analytic accounts the report is filtered on."""
        analytic_accounts = self.env.context.get('analytic_account_ids')
        return analytic_accounts.ids if analytic_accounts else ()

    @api.model
    def _fx_analytic_share(self, line):
        """The part of a journal item, from 0 to 1, that its distribution gives the analytic accounts the
        report is filtered on: the whole item without this filter."""
        analytic_ids = self._fx_analytic_ids()
        if not analytic_ids:
            return 1.0
        wanted = {str(analytic_id) for analytic_id in analytic_ids}
        percentage = sum(value for key, value in (line.analytic_distribution or {}).items()
                         if wanted.intersection(key.split(',')))
        # accounts of different plans may each hold the whole item
        return min(percentage, 100.0) / 100.0

    @api.model
    def _fx_item_amount(self, line, name):
        """The debit, credit or balance of a journal item, in the currency of its company: the part of the
        analytic accounts the report is filtered on."""
        share = self._fx_analytic_share(line)
        return line[name] if share == 1.0 else line.company_currency_id.round(line[name] * share)

    @api.model
    def _fx_grouped_sums(self, domain, groupbys, flow=False):
        """{(group values): {'debit', 'credit', 'balance'}} of the journal items of ``domain`` grouped by
        ``groupbys``, the records given by their ids (False for none), in the currency of the report: at
        the closing rate, or for a ``flow`` (income, expense, the cash of a period) month by month at the
        average rate of each month."""
        result = {}
        count = len(groupbys)

        def key_of(row):
            return tuple(row[:count])

        if not self._fx_converts():
            for row in self._fx_read_group(domain, list(groupbys)):
                debit, credit, balance = row[-3:]
                result[key_of(row)] = {'debit': debit, 'credit': credit, 'balance': balance}
            return result
        full = list(groupbys) + ([] if 'company_id' in groupbys else ['company_id'])
        company_index = full.index('company_id')
        if flow:
            full.append('date:month')
        Company = self.env['res.company']
        for row in self._fx_read_group(domain, full):
            company = Company.browse(row[company_index])
            debit, credit, balance = row[-3:]
            if flow:
                convert = lambda amount: self._fx_convert_flow(amount, company, row[len(full) - 1])  # noqa: E731
            else:
                convert = lambda amount: self._fx_convert(amount, company)  # noqa: E731
            bucket = result.setdefault(key_of(row), {'debit': 0.0, 'credit': 0.0, 'balance': 0.0})
            debit, credit = convert(debit), convert(credit)
            # the balance of the rounded debit and credit: the three columns agree to the cent
            bucket['debit'] += debit
            bucket['credit'] += credit
            bucket['balance'] += debit - credit
        return result

    @api.model
    def _fx_read_group(self, domain, groupbys):
        """[(group values..., debit, credit, balance)] of the journal items of ``domain`` grouped by
        ``groupbys``: the records by their ids (False for none), a period of a date (date:month) by its first
        day."""
        if self._fx_analytic_ids():
            return self._fx_read_analytic_group(domain, groupbys)
        rows = []
        for group in self.env['account.move.line'].read_group(
                domain, ['debit:sum', 'credit:sum', 'balance:sum'], list(groupbys), lazy=False):
            values = []
            for groupby in groupbys:
                if ':' in groupby:
                    period = (group.get('__range') or {}).get(groupby)
                    values.append(fields.Date.to_date(period['from'][:10]) if period else False)
                else:
                    value = group[groupby]
                    values.append(value[0] if isinstance(value, (list, tuple)) else value)
            rows.append(tuple(values) + (group['debit'] or 0.0, group['credit'] or 0.0, group['balance'] or 0.0))
        return rows

    @api.model
    def _fx_read_analytic_group(self, domain, groupbys):
        """_fx_read_group with the part of each journal item its distribution gives the analytic accounts the
        report is filtered on, rounded as in the journal items shown, so that they add up to the sums."""
        lines = self.env['account.move.line'].search(domain)
        names = [groupby.partition(':')[0] for groupby in groupbys]
        lines.read([*names, 'analytic_distribution', 'company_currency_id', 'debit', 'credit', 'balance'])

        def values_of(line, groupby, name):
            value = line[name]
            if groupby == 'date:month':
                return [value.replace(day=1)]
            # an item counts in the group of each of its taxes
            return (value.ids or [False]) if line._fields[name].relational else [value]

        result = {}
        for line in lines:
            amounts = [self._fx_item_amount(line, name) for name in ('debit', 'credit', 'balance')]
            values = [values_of(line, groupby, name) for groupby, name in zip(groupbys, names, strict=True)]
            for key in product(*values):
                sums = result.setdefault(key, [0.0, 0.0, 0.0])
                for index, amount in enumerate(amounts):
                    sums[index] += amount
        return [(*key, *sums) for key, sums in result.items()]

    @api.model
    def _fx_account_sums(self, domain, period=False):
        """{account id: {'debit', 'credit', 'balance'}} of the journal items of ``domain``: the flows of a
        ``period`` at the average rates of their months; the balances at a date at its rate, but for the
        earnings in them, at the rates they were earned at: the income, the expense and the unaffected
        earnings account that allocates their result (_fx_is_earnings)."""
        sums = self._fx_grouped_sums(domain, ['account_id'], flow=period)
        if not period and self._fx_converts():
            Account = self.env['account.account'].with_context(active_test=False)
            earned = [account.id for account in Account.browse({key[0] for key in sums})
                      if self._fx_is_earnings(account)]
            if earned:
                sums.update(self._fx_grouped_sums(domain + [('account_id', 'in', earned)], ['account_id'], flow=True))
        return {key[0]: values for key, values in sums.items()}

    @api.model
    def _fx_is_earnings(self, account):
        """Whether the account holds earnings not allocated yet: the income, the expense and the unaffected
        earnings account. The unaffected earnings account carries its balance forward
        (include_initial_balance), so it is named with the income and the expense."""
        return account.internal_group in ('income', 'expense') or account.account_type == 'equity_unaffected'

    @api.model
    def _fx_translation_anchor(self, root):
        """The section of a financial report the currency translation adjustment goes in: the one holding
        the profit (loss) to report or the unallocated earnings, the equity."""
        for section in root._get_children_by_order():
            if section.type in ('account_report', 'earnings') and section.parent_id:
                return section.parent_id
        return root

    @api.model
    def _fx_merge_cash_flow(self, merged, cash_flow, company, date_from, date_to):
        """Add a company's cash flow statement, converted, to the statement of the companies before it:
        the flows at the average rate of the period, the cash at the start at its rate, the cash at the
        end at the closing rate; what the rates did to the cash is a line of its own (fx_effect)."""
        factor = self._fx_average_factor(company.currency_id, date_from, date_to)
        convert = lambda amount: amount * factor  # noqa: E731
        if merged is None:
            merged = {'opening': 0.0, 'net_change': 0.0, 'closing': 0.0, 'fx_effect': 0.0, 'sections': []}
        day_before = fields.Date.to_date(date_from) - timedelta(days=1)
        opening = self._fx_convert(cash_flow['opening'], company, day_before)
        closing = self._fx_convert(cash_flow['closing'], company)
        net_change = convert(cash_flow['net_change'])
        merged['opening'] += opening
        merged['closing'] += closing
        merged['net_change'] += net_change
        merged['fx_effect'] += closing - opening - net_change
        for section in cash_flow['sections']:
            target = next((s for s in merged['sections'] if s['activity'] == section['activity']), None)
            if not target:
                target = {'activity': section['activity'], 'name': section['name'], 'total': 0.0, 'lines': []}
                merged['sections'].append(target)
            target['total'] += convert(section['total'])
            for line in section['lines']:
                target_line = next((l for l in target['lines'] if l['key'] == line['key']), None)
                if not target_line:
                    target_line = {'key': line['key'], 'name': line['name'], 'amount': 0.0, 'accounts': []}
                    target['lines'].append(target_line)
                target_line['amount'] += convert(line['amount'])
                for account in line['accounts']:
                    target_account = next((a for a in target_line['accounts'] if a['code'] == account['code']), None)
                    if not target_account:
                        target_account = {'code': account['code'], 'name': account['name'], 'amount': 0.0}
                        target_line['accounts'].append(target_account)
                    target_account['amount'] += convert(account['amount'])
        return merged

    # ------------------------------------------------------------------
    # Accounts and labels
    # ------------------------------------------------------------------

    @api.model
    def _fx_account_code(self, account):
        """The code of an account."""
        return account.code or ''

    @api.model
    def _fx_account_owner(self, account):
        """The companies an account of another company of the report belongs to, as a text; '' for an account
        of the company of the report."""
        if not account.company_id or account.company_id == self._fx_company():
            return ''
        return account.company_id.name

    @api.model
    def _fx_account_name(self, account):
        """The code and name of an account; with several companies, the accounts of the others say whose
        they are."""
        name = ' '.join(part for part in (self._fx_account_code(account), account.name) if part)
        owner = self._fx_account_owner(account)
        return '%s (%s)' % (name, owner) if owner else name

    @api.model
    def _fx_format_date(self, value):
        return value and fields.Date.to_date(value).strftime(
            self.env['res.lang']._lang_get(self.env.lang or 'en_US').date_format or '%m/%d/%Y')

    @api.model
    def _fx_rates_label(self, date, flows=False):
        """What the amounts are converted at: the closing rate of ``date``, and with ``flows``, the
        average rates of the months for the income, the expense and the cash flows."""
        if flows:
            return _(
                "%(currency)s: balances at the rates of %(date)s, income, expenses and cash flows at the average "
                "rates of their months", currency=self._fx_currency().name, date=self._fx_format_date(date))
        return _("%(currency)s, at the rates of %(date)s", currency=self._fx_currency().name,
                          date=self._fx_format_date(date))

    @api.model
    def _fx_summary(self, flows=False):
        """[(label, value)] of the companies and the currency of a report, when it covers several
        companies or converts amounts: what the header of the PDF reports prints."""
        summary = []
        companies = self._fx_companies()
        if self._fx_several_companies():
            summary.append((_("Companies"), ', '.join(companies.mapped('name'))))
        if self._fx_converts():
            summary.append((_("Currency"), self._fx_rates_label(self._fx_rate_date(), flows)))
        return summary

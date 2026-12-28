from datetime import timedelta
from itertools import product

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

# the account types of the "Accounts" choice of the General Ledger and the Trial Balance
ACCOUNT_KIND_TYPES = {
    'receivable_payable': ('asset_receivable', 'liability_payable'),
    'receivable': ('asset_receivable',),
    'payable': ('liability_payable',),
}


class ReportCurrency(models.AbstractModel):
    """The companies an accounting report covers and how their amounts are converted to the currency of the
    report (IAS 21): the balances at the closing rate of the end date, the income, the expense and the cash
    flows month by month at the average rate of each month. The difference of the two is the currency
    translation adjustment, in the equity.

    The PDF reports and the dynamic reports share it. A report gives:

    - ``_fx_companies``: the ``company_ids`` of the context, or the company of the context with its
      branches, or the companies selected in the company switcher with their branches;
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
        """The companies of the report: those of the context, or those selected in the company switcher, and
        the branches they consolidate."""
        context = self.env.context
        if context.get('company_ids'):
            return self.env['res.company'].browse(context['company_ids'])
        # a report of one company: the company of the context with its branches
        company_ids = context.get('company_id') or self.env.companies.ids
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(company_ids))

    @api.model
    def _fx_several_companies(self):
        """Whether the report covers more than one company with its branches."""
        return len(self._fx_companies().sudo().root_id) > 1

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
        ``date`` (the end of the period by default: the closing rate)."""
        currency = self._fx_currency()
        if not amount or company.currency_id == currency:
            return amount
        date = date or self._fx_rate_date()
        return company.currency_id._convert(amount, currency, self._fx_rate_company(), date, round=False)

    @api.model
    def _fx_average_factor(self, from_currency, start, end):
        """The average rate from ``from_currency`` to the currency of the report over the days from
        ``start`` to ``end``: each rate weighed by the days it applies."""
        to_currency = self._fx_currency()
        if from_currency == to_currency:
            return 1.0
        start, end = fields.Date.to_date(start), fields.Date.to_date(end)
        company = self._fx_rate_company().root_id
        cache = self.env.cr.cache.setdefault('accounting_pdf_reports.average_rates', {})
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
        return amount * self._fx_average_factor(company.currency_id, start, end)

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
        # a key holds an account per plan: it counts once, whatever the number of its accounts chosen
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
    def _fx_read_sums(self, domain, groupbys):
        """[(group values..., debit, credit, balance)] of the journal items of ``domain``, in the currency of
        their company."""
        AccountMoveLine = self.env['account.move.line']
        if not self._fx_analytic_ids():
            return AccountMoveLine._read_group(domain, groupbys, ['debit:sum', 'credit:sum', 'balance:sum'])
        # the part of each item is rounded, as in the journal items shown, so that they add up to the sums
        names = [spec.partition(':')[0] for spec in groupbys]

        def values_of(line, spec, name):
            value = line[name]
            if spec == 'date:month':
                return [value.replace(day=1)]
            # an item counts in the group of each of its taxes
            return list(value) or [value] if AccountMoveLine._fields[name].type == 'many2many' else [value]

        result = {}
        for line in AccountMoveLine.search_fetch(domain, [
                *names, 'analytic_distribution', 'company_currency_id', 'debit', 'credit', 'balance']):
            amounts = [self._fx_item_amount(line, name) for name in ('debit', 'credit', 'balance')]
            for key in product(*(values_of(line, spec, name) for spec, name in zip(groupbys, names, strict=True))):
                sums = result.setdefault(key, [0.0, 0.0, 0.0])
                for index, amount in enumerate(amounts):
                    sums[index] += amount
        return [(*key, *sums) for key, sums in result.items()]

    @api.model
    def _fx_grouped_sums(self, domain, groupbys, flow=False):
        """{(group values): {'debit', 'credit', 'balance'}} of the journal items of ``domain`` grouped by
        ``groupbys``, the records given by their ids (False for none), in the currency of the report: at
        the closing rate, or for a ``flow`` (income, expense, the cash of a period) month by month at the
        average rate of each month."""
        result = {}
        count = len(groupbys)

        def key_of(row):
            return tuple(value.id if hasattr(value, 'id') else value for value in row[:count])

        if not self._fx_converts():
            for row in self._fx_read_sums(domain, list(groupbys)):
                debit, credit, balance = row[-3:]
                result[key_of(row)] = {'debit': debit, 'credit': credit, 'balance': balance}
            return result
        full = list(groupbys) + ([] if 'company_id' in groupbys else ['company_id'])
        company_index = full.index('company_id')
        if flow:
            full.append('date:month')
        for row in self._fx_read_sums(domain, full):
            company = row[company_index]
            debit, credit, balance = row[-3:]
            if flow:
                convert = lambda amount: self._fx_convert_flow(amount, company, row[len(full) - 1])  # noqa: E731
            else:
                convert = lambda amount: self._fx_convert(amount, company)  # noqa: E731
            bucket = result.setdefault(key_of(row), {'debit': 0.0, 'credit': 0.0, 'balance': 0.0})
            bucket['debit'] += convert(debit)
            bucket['credit'] += convert(credit)
            bucket['balance'] += convert(balance)
        return result

    @api.model
    def _fx_account_sums(self, domain, period=False):
        """{account id: {'debit', 'credit', 'balance'}} of the journal items of ``domain``: the flows of a
        ``period`` at the average rates of their months; the balances at a date at its rate, but for the
        earnings in them, at the rates they were earned at: the accounts that start again at zero every
        fiscal year (income, expense, unaffected earnings)."""
        sums = self._fx_grouped_sums(domain, ['account_id'], flow=period)
        if not period and self._fx_converts():
            Account = self.env['account.account'].with_context(active_test=False)
            earned = [account.id for account in Account.browse({key[0] for key in sums})
                      if not account.include_initial_balance]
            if earned:
                sums.update(self._fx_grouped_sums(domain + [('account_id', 'in', earned)], ['account_id'], flow=True))
        return {key[0]: values for key, values in sums.items()}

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
        """The code of an account: it depends on the company, read in one of its own when the
        company of the report gives it none (an account of another company of the report)."""
        code = account.code
        if not code and account.company_ids:
            companies = account.company_ids & self._fx_companies() or account.company_ids
            code = account.with_company(companies[:1]).code
        return code or ''

    @api.model
    def _fx_code_in_range(self, code, code_from, code_to):
        """Whether an account code lies between ``code_from`` and ``code_to`` (both included, either may be
        empty), compared as text. A code that starts with ``code_to`` is included: up to 4 includes 4000 and
        4999."""
        code = code or ''
        if code_from and code < code_from:
            return False
        return not code_to or code[:len(code_to)] <= code_to

    @api.model
    def _fx_filter_accounts(self, accounts, code_from='', code_to='', kind='all'):
        """The accounts of ``accounts`` whose code, as the report shows it (the code of the company of the
        report, or of their own company for an account of another one), lies between ``code_from`` and
        ``code_to``, and whose type is the one of ``kind`` (see ACCOUNT_KIND_TYPES; 'all' keeps every type)."""
        code_from, code_to = (code_from or '').strip(), (code_to or '').strip()
        types = ACCOUNT_KIND_TYPES.get(kind)
        if types:
            accounts = accounts.filtered(lambda account: account.account_type in types)
        if code_from or code_to:
            accounts = accounts.filtered(
                lambda account: self._fx_code_in_range(self._fx_account_code(account), code_from, code_to))
        return accounts

    @api.model
    def _fx_form_accounts(self, accounts, form):
        """The accounts of a PDF report that pass the account code range and the account types of its wizard
        (``form``, with the context of the report in ``used_context``): all of them when none is set."""
        kind = form.get('account_kind') or 'all'
        if not form.get('account_code_from') and not form.get('account_code_to') and kind == 'all':
            return accounts
        return self.with_context(form.get('used_context') or {})._fx_filter_accounts(
            accounts, form.get('account_code_from'), form.get('account_code_to'), kind)

    @api.model
    def _fx_account_owner(self, account):
        """The companies an account of another company of the report belongs to, as a text; '' for an account
        of the company of the report."""
        company = self._fx_company()
        if not account.company_ids or company in account.company_ids or company.root_id in account.company_ids:
            return ''
        companies = account.company_ids & self._fx_companies() or account.company_ids
        return ', '.join(companies.mapped('name'))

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
            self.env['res.lang']._get_data(code=self.env.lang or 'en_US').date_format or '%m/%d/%Y')

    @api.model
    def _fx_rates_label(self, date, flows=False):
        """What the amounts are converted at: the closing rate of ``date``, and with ``flows``, the
        average rates of the months for the income, the expense and the cash flows."""
        if flows:
            return self.env._(
                "%(currency)s: balances at the rates of %(date)s, income, expenses and cash flows at the average "
                "rates of their months", currency=self._fx_currency().name, date=self._fx_format_date(date))
        return self.env._("%(currency)s, at the rates of %(date)s", currency=self._fx_currency().name,
                          date=self._fx_format_date(date))

    @api.model
    def _fx_summary(self, flows=False):
        """[(label, value)] of the ledger, the companies and the currency of a report, when a company keeps
        separate ledgers, it covers several companies or converts amounts: what the header of the PDF reports
        prints."""
        summary = []
        companies = self._fx_companies()
        context = self.env.context
        ledger = context.get('om_ledger') and self.env['account.journal']._om_ledger_label(
            companies.ids, context['om_ledger'], context.get('journal_ids'))
        if ledger:
            summary.append((self.env._("Ledger"), ledger))
        if self._fx_several_companies():
            roots = companies.filtered(lambda company: not (company.parent_ids - company) & companies)
            summary.append((self.env._("Companies"), ', '.join(roots.mapped('name'))))
        if self._fx_converts():
            summary.append((self.env._("Currency"), self._fx_rates_label(self._fx_rate_date(), flows)))
        return summary

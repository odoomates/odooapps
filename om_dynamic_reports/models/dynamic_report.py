from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.addons.accounting_pdf_reports.models.report_currency import ACCOUNT_KIND_TYPES
from odoo.addons.om_report_engine.models.report import PAGE_SIZE

# the most columns a horizontal group gives a report; the values past it are left out
MAX_HORIZONTAL_COLUMNS = 50

DETAIL_FIELDS = ['date', 'move_name', 'move_id', 'journal_id', 'partner_id', 'account_id', 'name', 'ref',
                 'matching_number', 'date_maturity', 'debit', 'credit', 'balance', 'amount_currency', 'currency_id']
# what the amounts of a journal item are converted and shared with
SHARE_FIELDS = ['company_id', 'company_currency_id', 'analytic_distribution']


class OmDynamicReport(models.AbstractModel):
    """What the accounting reports share: the filters on journal items, the
    fiscal year of the company, initial balances, the journal items behind a
    figure, and lines built as a tree of nodes.

    A node is {'id', 'name', 'line', 'children'}; the ids of the children start
    with the id of their parent and a '|', so the engine finds them. A node
    without children may still unfold: _odr_detail_lines gives its lines.

    A report declaring _report_group_by gives rows instead, and the engine
    groups them (see om.report).
    """
    _name = 'om.dynamic.report'
    _inherit = ['om.report', 'om.report.currency']
    _description = 'Dynamic Accounting Report'

    _report_app = 'accounting'
    _report_group = 'account.group_account_readonly,account.group_account_manager'
    _report_default_preset = 'this_year'
    _report_rounding = True
    # the report splits its amounts in the columns of a horizontal group
    _odr_horizontal = False
    # the ledger the report opens with (see _om_ledger_domain of account.journal), False for a report that is
    # not one of journal items: it has no choice of a ledger
    _odr_ledger = 'statutory'

    @api.model
    def _om_engine_choices(self):
        """ The amounts open in the unit of the company setting ("Amounts in"). """
        choices = super()._om_engine_choices()
        unit = self.env.company.om_amount_unit
        for choice in choices:
            if choice['key'] == 'rounding_unit' and unit in {value for value, _label in choice['choices']}:
                choice['default'] = unit
        return choices

    # ------------------------------------------------------------------
    # Catalog and periods
    # ------------------------------------------------------------------

    @api.model
    def _om_sections(self):
        return {
            'statements': self.env._("Statements"),
            'ledgers': self.env._("Ledgers"),
            'partners': self.env._("Partners"),
        }

    @api.model
    def _om_year_dates(self, day):
        dates = self.env.company.compute_fiscalyear_dates(day)
        return dates['date_from'], dates['date_to']

    @api.model
    def _om_date_presets(self):
        presets = super()._om_date_presets()
        labels = {
            'this_year': self.env._("This financial year"),
            'last_year': self.env._("Last financial year"),
        } if self._report_date_mode == 'range' else {
            'this_year': self.env._("End of this financial year"),
            'last_year': self.env._("End of last financial year"),
        }
        for preset in presets:
            preset['label'] = labels.get(preset['key'], preset['label'])
        return presets

    @api.model
    def _odr_fiscal_year_start(self, day):
        return self._om_year_dates(fields.Date.to_date(day))[0]

    # ------------------------------------------------------------------
    # Filters and options shared by the reports
    # ------------------------------------------------------------------

    @api.model
    def _odr_filter(self, key):
        companies = self.env.companies.ids
        filters = {
            'journal_ids': {'label': self.env._("Journals"), 'model': 'account.journal', 'icon': 'book',
                            'domain': [['company_id', 'child_of', companies]]},
            'account_ids': {'label': self.env._("Accounts"), 'model': 'account.account', 'icon': 'account_tree',
                            'domain': [['company_ids', 'parent_of', companies]]},
            'account_tag_ids': {'label': self.env._("Account Tags"), 'model': 'account.account.tag',
                                'icon': 'sell', 'domain': [['applicability', '=', 'accounts']]},
            'partner_ids': {'label': self.env._("Partners"), 'model': 'res.partner', 'icon': 'person', 'domain': []},
            'partner_category_ids': {'label': self.env._("Partner Tags"), 'model': 'res.partner.category',
                                     'icon': 'label', 'domain': []},
            'analytic_account_ids': {'label': self.env._("Analytic"), 'model': 'account.analytic.account',
                                     'icon': 'donut_small', 'domain': []},
            'aml_filter_ids': {'label': self.env._("Saved Filters"), 'model': 'ir.filters', 'icon': 'bookmark',
                               'domain': [['model_id', '=', 'account.move.line'],
                                          '|', ['user_ids', '=', False], ['user_ids', 'in', [self.env.uid]]]},
        }
        return {'key': key, **filters[key]}

    @api.model
    def _odr_filters(self, *keys):
        if 'analytic_account_ids' in keys and not self.env.user.has_group('analytic.group_analytic_accounting'):
            keys = tuple(k for k in keys if k != 'analytic_account_ids')
        return [self._odr_filter(key) for key in keys]

    @api.model
    def _odr_account_code_texts(self):
        """The text options of the account code range (General Ledger, Trial Balance)."""
        return [
            {'key': 'account_code_from', 'label': self.env._("Account code from"), 'placeholder': self.env._("e.g. 4"),
             'help': self.env._("Only the accounts whose code comes at or after this one (compared as text).")},
            {'key': 'account_code_to', 'label': self.env._("Account code to"), 'placeholder': self.env._("e.g. 4999"),
             'help': self.env._("Only the accounts whose code comes at or before this one (compared as text); the "
                                "codes starting with it are included: up to 4 includes 4000 and 4999.")},
        ]

    @api.model
    def _odr_account_kind_choice(self):
        """The account types the report is narrowed down to: all, or receivable and payable ones."""
        return {'key': 'account_kind', 'label': self.env._("Account types"), 'default': 'all', 'summary': False,
                'choices': [['all', self.env._("All accounts")],
                            ['receivable_payable', self.env._("Receivable and payable")],
                            ['receivable', self.env._("Receivable only")],
                            ['payable', self.env._("Payable only")]]}

    @api.model
    def _odr_account_scope(self, options):
        """The ids of the accounts the account code range and the account types leave, or None when neither
        is set. The codes are those the report shows: the code of the company of the report, or of their own
        company for the accounts of another one."""
        code_from = options.get('account_code_from') or ''
        code_to = options.get('account_code_to') or ''
        kind = options.get('account_kind') or 'all'
        if not code_from and not code_to and kind == 'all':
            return None
        domain = [('company_ids', 'parent_of', self._odr_company_ids())]
        if ACCOUNT_KIND_TYPES.get(kind):
            domain.append(('account_type', 'in', ACCOUNT_KIND_TYPES[kind]))
        accounts = self.env['account.account'].with_context(active_test=False).search(domain)
        return self._fx_filter_accounts(accounts, code_from, code_to, kind).ids

    @api.model
    def _odr_target_move_choice(self):
        return {'key': 'target_move', 'label': self.env._("Entries"), 'icon': 'check_circle', 'menu': 'bar',
                'default': 'posted', 'choices': [['posted', self.env._("Posted entries")],
                                                 ['all', self.env._("All entries")]]}

    # ------------------------------------------------------------------
    # Ledgers
    # ------------------------------------------------------------------

    @api.model
    def _om_all_choices(self):
        choices = super()._om_all_choices()
        ledgers = self._odr_ledger and self.env['account.journal']._om_ledger_choices(
            self.env['account.move.line']._branch_ids(self.env.companies.ids))
        if ledgers:
            choices.append({'key': 'ledger', 'label': self.env._("Ledger"), 'icon': 'receipt_long', 'menu': 'bar',
                            'default': self._odr_ledger, 'summary': False,
                            'choices': [list(ledger) for ledger in ledgers]})
        return choices

    @api.model
    def _odr_ledger_used(self, options):
        """Whether the ledger chosen selects the journal items: the journals chosen win over it."""
        return bool(options.get('ledger')) and not options.get('journal_ids')

    @api.model
    def _odr_journals_domain(self, options, field='journal_id'):
        """The journals the options select: those chosen, else those of the ledger."""
        return self.env['account.journal']._om_ledger_domain(
            options.get('ledger') or self._odr_ledger, options.get('journal_ids'), field)

    @api.model
    def om_get_report(self, options=None, expanded=None, auto_unfold=False):
        report = super().om_get_report(options, expanded, auto_unfold)
        if not self._odr_ledger_used(report['options']):
            # the ledger says nothing about the figures shown
            report['choices'] = [choice for choice in report['choices'] if choice['key'] != 'ledger']
        return report

    # ------------------------------------------------------------------
    # Companies and currencies
    # ------------------------------------------------------------------

    @api.model
    def _om_default_options(self):
        return {**super()._om_default_options(), 'presentation_currency': str(self.env.company.currency_id.id)}

    @api.model
    def _om_choices_meta(self):
        choices = super()._om_choices_meta()
        currencies = self.env['res.currency'].search([('active', '=', True)], order='name')
        if len(currencies) > 1:
            choices.append({'key': 'presentation_currency', 'label': self.env._("Currency"), 'icon': 'currency_exchange',
                            'menu': 'bar', 'summary': False,
                            'choices': [[str(currency.id), currency.name] for currency in currencies]})
        return choices

    @api.model
    def _om_prepare(self, options):
        # the amounts in another currency are converted: the balances at the rates of the end of the
        # period, the flows at the average rates of their months (_odr_sums)
        currency_id = str(options.get('presentation_currency') or '')
        currency = self.env['res.currency'].browse(int(currency_id) if currency_id.isdigit() else 0).exists()
        return self.with_context(
            odr_rate_date=options.get('date_to') or fields.Date.context_today(self),
            odr_period_start=options.get('date_from') or False,
            odr_currency_id=currency.id if currency and currency.active else False,
            odr_analytic_ids=tuple(options.get('analytic_account_ids') or ()))

    @api.model
    def _om_currency(self):
        currency = self.env['res.currency'].browse(self.env.context.get('odr_currency_id') or 0)
        return currency or self.env.company.currency_id

    # the companies and the conversion are those of om.report.currency (accounting_pdf_reports), shared with the
    # PDF reports: the companies of the switcher, the currency and the rates of the options

    @api.model
    def _fx_companies(self):
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(self.env.companies.ids))

    @api.model
    def _fx_currency(self):
        return self._om_currency()

    @api.model
    def _fx_rate_company(self):
        return self.env.company

    @api.model
    def _fx_rate_date(self):
        return self.env.context.get('odr_rate_date') or fields.Date.context_today(self)

    @api.model
    def _fx_period_start(self):
        return self.env.context.get('odr_period_start') or False

    @api.model
    def _fx_analytic_ids(self):
        return self.env.context.get('odr_analytic_ids') or ()

    @api.model
    def _odr_companies(self):
        """The companies of the report: those selected in the company switcher, and the branches
        they consolidate."""
        return self._fx_companies()

    @api.model
    def _odr_rates_label(self, options):
        return self._fx_rates_label(self.env.context.get('odr_rate_date') or options.get('date_to'))

    @api.model
    def _odr_company_ids(self):
        return self._odr_companies().ids

    @api.model
    def _odr_converts(self):
        """Whether some companies of the report keep their books in another currency."""
        return self._fx_converts()

    @api.model
    def _odr_convert(self, amount, company, date=None):
        """``amount``, in the currency of ``company``, in the currency of the report, at the rate of
        ``date`` (the end of the period by default: the closing rate)."""
        return self._fx_convert(amount, company, date)

    @api.model
    def _odr_average_factor(self, from_currency, start, end):
        """The average rate from ``from_currency`` to the currency of the report over the days from
        ``start`` to ``end``: each rate weighed by the days it applies."""
        return self._fx_average_factor(from_currency, start, end)

    @api.model
    def _odr_convert_flow(self, amount, company, month):
        """An amount of the month starting on ``month``, at the average rate of the month (of its
        days in the period)."""
        return self._fx_convert_flow(amount, company, month)

    @api.model
    def _om_filter_summary(self, options):
        summary = super()._om_filter_summary(options)
        companies = self.env.companies
        if len(companies) > 1:
            summary.insert(1, (self.env._("Companies"), ', '.join(companies.mapped('name'))))
        if self._odr_converts():
            summary.insert(2 if len(companies) > 1 else 1, (self.env._("Currency"), self._odr_rates_label(options)))
        if self._odr_ledger_used(options):
            ledgers = next(spec['choices'] for spec in self._om_all_choices() if spec['key'] == 'ledger')
            summary.append((self.env._("Ledger"), dict(ledgers)[options['ledger']]))
        # the options that print nothing at their default, so that the files of a report that does not use them
        # stay as they were
        for spec in self._om_all_choices():
            if spec['key'] in ('account_kind', 'group_items') and options.get(spec['key']) != spec['default']:
                summary.append((str(spec['label']), str(dict(spec['choices']).get(options[spec['key']], ''))))
        return summary

    @api.model
    def _odr_domain(self, options, date_from=False, date_to=False, before=False):
        """The journal items the options select, between two dates (both included) or ``before`` one."""
        domain = [
            ('company_id', 'in', self._odr_company_ids()),
            ('display_type', 'not in', ('line_section', 'line_subsection', 'line_note')),
            ('parent_state', '=', 'posted') if options.get('target_move', 'posted') == 'posted'
            else ('parent_state', 'in', ('draft', 'posted')),
        ]
        if date_from:
            domain.append(('date', '>=', date_from))
        if date_to:
            domain.append(('date', '<=', date_to))
        if before:
            domain.append(('date', '<', before))
        domain += self._odr_journals_domain(options)
        if options.get('account_ids'):
            domain.append(('account_id', 'in', options['account_ids']))
        if options.get('account_tag_ids'):
            domain.append(('account_id.tag_ids', 'in', options['account_tag_ids']))
        if options.get('partner_ids'):
            domain.append(('partner_id', 'in', options['partner_ids']))
        if options.get('partner_category_ids'):
            domain.append(('partner_id.category_id', 'in', options['partner_category_ids']))
        if options.get('analytic_account_ids'):
            domain.append(('analytic_distribution', 'in', options['analytic_account_ids']))
        if options.get('aml_filter_ids'):
            domain += self._odr_saved_filters_domain(options['aml_filter_ids'])
        account_scope = self._odr_account_scope(options)
        if account_scope is not None:
            domain.append(('account_id', 'in', account_scope))
        return domain

    @api.model
    def _odr_saved_filters_domain(self, filter_ids):
        """The journal items of the saved filters chosen (the favorites of the Journal Items list): those of any
        of them."""
        saved = self.env['ir.filters'].browse(filter_ids).exists().filtered(
            lambda saved_filter: saved_filter.model_id == 'account.move.line')
        domains = []
        for saved_filter in saved:
            try:
                domains.append(saved_filter._get_eval_domain())
            except (ValueError, SyntaxError):
                continue
        return list(Domain.OR(domains)) if domains else []

    @api.model
    def _odr_period_domain(self, options):
        """The dates of the period, as a domain; up to its end for an 'as of' report."""
        domain = [('date', '<=', options['date_to'])]
        if options.get('date_from'):
            domain.append(('date', '>=', options['date_from']))
        return domain

    @api.model
    def _odr_periods(self, options):
        """[(report, options)] of each period shown: the report with the context of its own period
        (the rates it is converted at), this period first."""
        return [(self._om_prepare(period), period) for period in self._odr_period_options(options)]

    @api.model
    def _odr_period_options(self, options):
        """The options of each period shown: this one, then the compared ones."""
        periods = [options]
        for period in self._om_compare_periods(options):
            periods.append({**options, 'date_preset': 'custom', 'date_from': period['date_from'],
                            'date_to': period['date_to'], 'compare': False})
        return periods

    @api.model
    def _odr_sums(self, domain, groupby, flow=False):
        """{group value: {'debit', 'credit', 'balance'}} of the journal items of ``domain``, in the
        currency of the report: at the closing rate, or for a ``flow`` (income, expense, the cash of
        a period) month by month at the average rate of each month."""
        return {key[0]: sums for key, sums in self._odr_grouped_sums(domain, [groupby], flow).items()}

    @api.model
    def _odr_grouped_sums(self, domain, groupbys, flow=False):
        """{(group values): {'debit', 'credit', 'balance'}}: _odr_sums by several fields at once,
        the records given by their ids (False for none)."""
        return self._fx_grouped_sums(domain, groupbys, flow)

    @api.model
    def _odr_initial_domains(self, options, domain):
        """The domains of the initial balance at the start of the period: the whole history of the
        balance sheet accounts, the income and expense since the start of the fiscal year (they start
        again at zero every year). [] without a start date."""
        date_from = options.get('date_from')
        if not date_from:
            return []
        fiscal_start = self._odr_fiscal_year_start(date_from)
        domains = [domain + [('date', '<', date_from), ('account_id.include_initial_balance', '=', True)]]
        if fiscal_start < fields.Date.to_date(date_from):
            domains.append(domain + [('date', '>=', fiscal_start), ('date', '<', date_from),
                                     ('account_id.include_initial_balance', '=', False)])
        return domains

    @api.model
    def _odr_undistributed_domain(self, options, domain):
        """The income and expense of the fiscal years before the one of the period: no account
        carries them forward, but without them the report does not balance."""
        if not options.get('date_from'):
            return False
        fiscal_start = self._odr_fiscal_year_start(options['date_from'])
        return domain + [('date', '<', fiscal_start), ('account_id.include_initial_balance', '=', False)]

    @api.model
    def _odr_add(self, target, sums):
        for key, values in sums.items():
            bucket = target.setdefault(key, {'debit': 0.0, 'credit': 0.0, 'balance': 0.0})
            for field in ('debit', 'credit', 'balance'):
                bucket[field] += values[field]
        return target

    @api.model
    def _odr_label(self, line):
        """The label of a journal item: its entry, reference and label, each said once."""
        parts = []
        for value in (line.ref, line.name):
            value = (value or '').strip()
            if value in ('', '/') or value == line.move_name or any(value in kept for kept in parts):
                continue
            parts = [kept for kept in parts if kept not in value]
            parts.append(value)
        return ' - '.join(parts)

    @api.model
    def _odr_detail_values(self, line, running):
        company_currency = line.company_currency_id
        foreign = line.currency_id and line.currency_id != company_currency
        return {
            'date': fields.Date.to_string(line.date),
            'move': line.move_name,
            'journal': line.journal_id.code,
            'partner': line.partner_id.display_name or '',
            'account': self._odr_account_code(line.account_id) or line.account_id.display_name,
            'label': self._odr_label(line),
            'date_maturity': line.date_maturity and fields.Date.to_string(line.date_maturity),
            'matching': line.matching_number or '',
            'debit': self._odr_convert(self._fx_item_amount(line, 'debit'), line.company_id),
            'credit': self._odr_convert(self._fx_item_amount(line, 'credit'), line.company_id),
            'balance': running,
            'amount_currency': line.currency_id.round(line.amount_currency * self._fx_analytic_share(line))
            if foreign else False,
            'currency': line.currency_id.name if foreign else '',
        }

    @api.model
    def _odr_item_lines(self, parent, domain, opening, order, offset, limit, opening_label=False):
        """The journal items of ``domain`` under ``parent``, with a running balance from ``opening``
        ({'debit', 'credit', 'balance'} or False for none); the opening line comes first."""
        MoveLine = self.env['account.move.line']
        lines = []
        has_opening = bool(opening)
        start = offset
        if has_opening:
            if offset == 0:
                lines.append(self._om_line(
                    '%s|opening' % parent['id'], opening_label or self.env._("Initial Balance"),
                    {'debit': opening['debit'], 'credit': opening['credit'], 'balance': opening['balance']},
                    parent_id=parent['id'], level=parent['level'] + 1, kind='opening'))
                if limit:
                    limit -= 1
            else:
                start -= 1
        count = MoveLine.search_count(domain)
        running = opening['balance'] if has_opening else 0.0
        if start:
            running += sum(
                self._odr_convert(self._fx_item_amount(line, 'balance'), line.company_id)
                for line in MoveLine.search_fetch(
                    domain, ['balance', *SHARE_FIELDS], order=order, limit=start))
        items = MoveLine.search_fetch(domain, DETAIL_FIELDS + SHARE_FIELDS, order=order,
                                      offset=start, limit=limit or None)
        currency = self._om_currency()
        for item in items:
            running = currency.round(running + self._odr_convert(
                self._fx_item_amount(item, 'balance'), item.company_id))
            lines.append(self._om_line(
                '%s|aml-%s' % (parent['id'], item.id), item.move_name or '', self._odr_detail_values(item, running),
                parent_id=parent['id'], level=parent['level'] + 1, kind='detail',
                open_record=('account.move', item.move_id.id)))
        return lines, max(count - start - len(items), 0)

    @api.model
    def _odr_cell_scope(self, options, column_key):
        """(key without its period, options of the period) of a column: 'end_debit_1' is the
        ending debit of the first period compared with."""
        periods = self._odr_period_options(options)
        base, _sep, index = column_key.rpartition('_')
        if base and index.isdigit() and 0 < int(index) < len(periods):
            return base, periods[int(index)]
        return column_key, options

    @api.model
    def _om_note_scope(self, options, column_key):
        # a note on a compared column is a note on the figure of that period
        key, period = self._odr_cell_scope(options, column_key)
        return key, period.get('date_from') or False, period.get('date_to') or False

    @api.model
    def _odr_analytic_cell_action(self, options, column_key, account, date_domain, name, extra_domain=None):
        """The analytic lines of an analytic column for an account: the share of each journal item
        its distribution gives the column."""
        columns = {'an_%s' % key: domain for key, _label, domain in self._odr_analytic_columns(options)}
        if column_key not in columns:
            return False
        domain = [('company_id', 'in', self._odr_company_ids()), ('general_account_id', '=', account.id)]
        domain += date_domain + columns[column_key] + (extra_domain or [])
        domain += self._odr_journals_domain(options)
        action = self.env['ir.actions.act_window']._for_xml_id('analytic.account_analytic_line_action_entries')
        action.update({'name': name, 'domain': domain, 'context': {'create': False}, 'target': 'current'})
        action.pop('path', None)
        return action

    @api.model
    def _odr_open_domain(self, date):
        """The journal items still open at ``date``: not reconciled yet, or reconciled after it."""
        return ['|', '|', ('reconciled', '=', False), ('matched_debit_ids.max_date', '>', date),
                ('matched_credit_ids.max_date', '>', date)]

    @api.model
    def _odr_open_amounts(self, lines, date):
        """{line id: what is open at ``date``}: its balance less what was matched with it up to the
        date, in the currency of the report."""
        if not lines:
            return {}
        Partial = self.env['account.partial.reconcile']
        matched = {}
        for side, sign in (('credit_move_id', 1), ('debit_move_id', -1)):
            for line, amount in Partial._read_group(
                    [(side, 'in', lines.ids), ('max_date', '<=', date)], [side], ['amount:sum']):
                matched[line.id] = matched.get(line.id, 0.0) + sign * amount
        return {line.id: self._odr_convert(line.balance + matched.get(line.id, 0.0), line.company_id)
                for line in lines}

    @api.model
    def _odr_journal_items_action(self, domain, name):
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_moves_all')
        action.update({
            'name': name,
            'domain': domain,
            'context': {'create': False, 'search_default_group_by_move': 0},
            'target': 'current',
        })
        action.pop('path', None)
        return action

    # ------------------------------------------------------------------
    # Tax closing from a report of the taxes
    # ------------------------------------------------------------------

    @api.model
    def _odr_tax_closing_button(self, options, company):
        """The "Close Tax Period" button of a report of the taxes of ``company`` (False: the report shows
        several companies), for the users allowed to close taxes and one period: not as of a date, nor
        compared with others."""
        if (not company or self._report_date_mode != 'range' or not options.get('date_from')
                or not options.get('date_to') or options.get('compare')
                or not self.env.user.has_group('account.group_account_manager')):
            return []
        return [{'key': 'tax_closing', 'label': self.env._("Close Tax Period"), 'help': self.env._(
            "Close the taxes of %(company)s for the period of the report: the tax due moves to the tax payable or "
            "receivable account in a draft entry, and the taxes of the period are locked.", company=company.name)}]

    @api.model
    def _odr_tax_closing_warning(self, options):
        """What the report leaves out that the closing takes: the closing covers every posted tax item of the
        period."""
        filters = [str(spec['label']) for spec in self._om_filters() if options.get(spec['key'])]
        warnings = []
        if self._odr_ledger_used(options) and options['ledger'] != 'statutory':
            warnings.append(self.env._(
                "The report does not show the statutory ledger alone: the closing covers only the statutory ledger."))
        if filters:
            warnings.append(self.env._(
                "The report is filtered (%(filters)s): the closing covers all the journals, partners and analytic "
                "accounts of the period, not only the ones the report shows.", filters=', '.join(filters)))
        if options.get('target_move') == 'all':
            warnings.append(self.env._(
                "The report also shows draft entries: the closing takes only the posted ones."))
        return ' '.join(warnings)

    @api.model
    def _odr_tax_closing_action(self, options, company):
        """The Tax Closing wizard on the period of the report, for ``company``."""
        context = {
            'default_company_id': company.id,
            'default_date_from': options['date_from'],
            'default_date_to': options['date_to'],
        }
        warning = self._odr_tax_closing_warning(options)
        if warning:
            context['default_odr_report_warning'] = warning
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Close Tax Period"),
            'res_model': 'account.tax.closing.wizard',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'new',
            'context': context,
        }

    # ------------------------------------------------------------------
    # Analytic columns
    # ------------------------------------------------------------------

    @api.model
    def _odr_analytic_column_filters(self):
        """The pickers of the analytic columns, with analytic accounting only."""
        if not self.env.user.has_group('analytic.group_analytic_accounting'):
            return []
        return [
            {'key': 'analytic_column_ids', 'label': self.env._("Analytic Columns"),
             'model': 'account.analytic.account', 'icon': 'view_column', 'domain': []},
            {'key': 'analytic_plan_column_ids', 'label': self.env._("Plan Columns"),
             'model': 'account.analytic.plan', 'icon': 'view_week', 'domain': [['parent_id', '=', False]]},
        ]

    @api.model
    def _odr_analytic_columns(self, options):
        """[(key, label, domain on the analytic lines)] of the analytic columns asked for."""
        columns = []
        for account in self.env['account.analytic.account'].browse(options.get('analytic_column_ids') or []).exists():
            columns.append(('a%s' % account.id, account.display_name,
                            [(account.plan_id._column_name(), '=', account.id)]))
        for plan in self.env['account.analytic.plan'].browse(options.get('analytic_plan_column_ids') or []).exists():
            columns.append(('p%s' % plan.id, plan.name, [(plan._column_name(), '!=', False)]))
        return columns

    @api.model
    def _odr_analytic_sums(self, options, column_domain, date_domain, flow=False, by_partner=False):
        """{account id: {'debit', 'credit', 'balance'}} of the analytic lines of a column: the share
        of each journal item that its analytic distribution gives the column. The analytic lines
        are those of the posted entries. ``by_partner``: {(account id, partner id or False): ...}."""
        domain = [('company_id', 'in', self._odr_company_ids()), ('general_account_id', '!=', False)]
        domain += date_domain + column_domain
        domain += self._odr_journals_domain(options)
        result = {}
        groupbys = ['general_account_id', 'company_id'] + (['partner_id'] if by_partner else [])
        groupbys += ['date:month'] if flow else []
        for row in self.env['account.analytic.line']._read_group(domain, groupbys, ['amount:sum']):
            account, company, amount = row[0], row[1], row[-1]
            key = (account.id, row[2].id or False) if by_partner else account.id
            bucket = result.setdefault(key, {'debit': 0.0, 'credit': 0.0, 'balance': 0.0})
            bucket['balance'] -= (self._odr_convert_flow(amount, company, row[len(groupbys) - 1]) if flow
                                  else self._odr_convert(amount, company))
        return result

    # ------------------------------------------------------------------
    # Horizontal groups
    # ------------------------------------------------------------------

    @api.model
    def _odr_horizontal_groups(self):
        """The horizontal groups the report offers."""
        groups = self.env['om.report.horizontal.group'].sudo().search(
            [('company_id', 'in', [False] + self.env.companies.ids), ('rule_ids', '!=', False)])
        return groups.filtered(lambda group: group._odr_applies_to(self._name))

    @api.model
    def _odr_horizontal_choice(self):
        """The dropdown of the horizontal groups, in a list: [] without any."""
        groups = self._odr_horizontal_groups() if self._odr_horizontal else []
        if not groups:
            return []
        return [{'key': 'horizontal_group', 'label': self.env._("Horizontal Group"), 'icon': 'view_column',
                 'menu': 'bar', 'default': 'none',
                 'choices': [['none', self.env._("No horizontal group")]]
                 + [[str(group.id), group.name] for group in groups]}]

    @api.model
    def _odr_horizontal_group(self, options):
        """The horizontal group the report is split by, or an empty recordset."""
        value = str(options.get('horizontal_group') or '')
        if not self._odr_horizontal or not value.isdigit():
            return self.env['om.report.horizontal.group']
        group = self.env['om.report.horizontal.group'].sudo().browse(int(value)).exists()
        return group if group and group.rule_ids and group._odr_applies_to(self._name) else group.browse()

    @api.model
    def _om_clean_options(self, options):
        options = super()._om_clean_options(options)
        if self._odr_horizontal_group(options):
            # one kind of split columns at a time: the horizontal group wins over the analytic columns
            options.update(analytic_column_ids=[], analytic_plan_column_ids=[])
        return options

    @api.model
    def _odr_horizontal_fields(self, group):
        """The journal item fields of the rules of ``group``, in order."""
        AccountMoveLine = self.env['account.move.line']
        return [rule for rule in group.rule_ids if rule.field_id.name in AccountMoveLine._fields]

    @api.model
    def _odr_horizontal_scope(self, options):
        """The journal items the values of the columns are taken from: those of every period shown."""
        periods = self._odr_period_options(options)
        domain = self._odr_domain(options) + [('date', '<=', max(period['date_to'] for period in periods))]
        starts = [period.get('date_from') for period in periods]
        if self._report_date_mode != 'as_of' and all(starts):
            domain.append(('date', '>=', min(starts)))
        return domain

    @api.model
    def _odr_horizontal_key(self, values):
        # no '_' and no plain number after the last one: _odr_cell_scope reads that as the period
        return 'hg_' + '-'.join('v%s' % (value or 0) for value in values)

    @api.model
    def _odr_horizontal_layout(self, options):
        """([{'key', 'label', 'values', 'domain'}], truncated) of the columns of the horizontal group:
        one per combination of values found in the journal items of the report, the values of each
        rule kept by its domain and in the order of their model."""
        group = self._odr_horizontal_group(options)
        rules = self._odr_horizontal_fields(group)
        if not rules:
            return [], False
        cache = self.env.cr.cache.setdefault('om_dynamic_reports.horizontal_layout', {})
        cache_key = (self._name, self.env.uid, tuple(self.env.companies.ids), self.env.lang, group.id,
                     str(group.write_date), str(max(rules, key=lambda r: r.write_date).write_date),
                     repr(sorted((key, str(value)) for key, value in options.items())))
        if cache_key in cache:
            return cache[cache_key]
        names = [rule.field_id.name for rule in rules]
        combinations = [tuple(value.id for value in row[:len(names)]) for row in
                        self.env['account.move.line']._read_group(self._odr_horizontal_scope(options), names)]
        orders, labels = [], {}
        for index, rule in enumerate(rules):
            Model = self.env[rule.field_id.relation].with_context(active_test=False)
            ids = {combination[index] for combination in combinations if combination[index]}
            kept = Model.search(Domain.AND([[('id', 'in', list(ids))], rule._odr_domain()])) if ids else Model
            order = {record.id: position for position, record in enumerate(kept)}
            if rule.domain in (False, '', '[]'):
                # the journal items without a value get a column of their own, so the columns add up
                order[False] = len(order)
                labels[(index, False)] = self.env._("No %s", rule.field_id.field_description)
            shown = [record.display_name for record in kept]
            for record in kept:
                label = record.display_name
                if shown.count(label) > 1 and 'company_id' in record._fields and record.company_id:
                    # the same name in several companies, such as their Sales journals
                    label = '%s (%s)' % (label, record.company_id.name)
                labels[(index, record.id)] = label
            orders.append(order)
        combinations = sorted(
            (combination for combination in combinations
             if all(value in order for value, order in zip(combination, orders))),
            key=lambda combination: [order[value] for value, order in zip(combination, orders)])
        truncated = len(combinations) > MAX_HORIZONTAL_COLUMNS
        columns = [{
            'key': self._odr_horizontal_key(combination),
            'label': ' / '.join(labels[(index, value)] for index, value in enumerate(combination)),
            'values': combination,
            'domain': [(name, '=', value) for name, value in zip(names, combination)],
        } for combination in combinations[:MAX_HORIZONTAL_COLUMNS]]
        cache[cache_key] = (columns, truncated)
        return columns, truncated

    @api.model
    def _odr_horizontal_columns(self, options):
        """[(key, label, domain on the journal items)] of the columns of the horizontal group."""
        return [(column['key'], column['label'], column['domain'])
                for column in self._odr_horizontal_layout(options)[0]]

    @api.model
    def _odr_horizontal_names(self, options):
        """The journal item fields the amounts are grouped by besides the account."""
        return [rule.field_id.name for rule in self._odr_horizontal_fields(self._odr_horizontal_group(options))]

    @api.model
    def _odr_horizontal_split(self, options, grouped):
        """{column key: {account id: sums}} of sums grouped by account and the fields of the group."""
        keys = {column['values']: column['key'] for column in self._odr_horizontal_layout(options)[0]}
        result = {key: {} for key in keys.values()}
        for (account_id, *values), sums in grouped.items():
            key = keys.get(tuple(values))
            if key:
                self._odr_add(result[key], {account_id: sums})
        return result

    @api.model
    def _odr_horizontal_cell_domain(self, options, column_key):
        """The domain of the journal items of a column of the horizontal group, or False."""
        domains = {key: domain for key, _label, domain in self._odr_horizontal_columns(options)}
        return domains.get(column_key, False)

    @api.model
    def _odr_split_columns(self, options):
        """[(key, label)] of the columns the amounts of a period are split in: those of the
        horizontal group, or the analytic columns."""
        if self._odr_horizontal_group(options):
            return [(key, label) for key, label, _domain in self._odr_horizontal_columns(options)]
        return [('an_%s' % key, label) for key, label, _domain in self._odr_analytic_columns(options)]

    @api.model
    def _odr_split_total_help(self, options):
        if self._odr_horizontal_group(options):
            return self.env._("Every entry of the period, whatever its column.")
        return self.env._("Every entry of the period, with or without analytic.")

    @api.model
    def _om_subtitle(self, options):
        subtitle = super()._om_subtitle(options)
        if self._odr_horizontal_group(options) and self._odr_horizontal_layout(options)[1]:
            note = self.env._("first %s columns of the horizontal group", MAX_HORIZONTAL_COLUMNS)
            subtitle = '%s (%s)' % (subtitle, note) if subtitle else note
        return subtitle

    # ------------------------------------------------------------------
    # Account hierarchy
    # ------------------------------------------------------------------

    @api.model
    def _odr_hierarchy_choice(self, with_type=True):
        choices = [('none', self.env._("No grouping"))]
        if with_type:
            choices.append(('type', self.env._("Account type")))
        choices += [('parent', self.env._("Parent account")), ['code', self.env._("Account code")]]
        return {'key': 'hierarchy', 'label': self.env._("Group accounts by"), 'default': 'none',
                'choices': choices}

    @api.model
    def _odr_account_path(self, account, hierarchy, parents):
        """The groups above an account, from the top: [(key, name, sort key)].

        ``parents``: the ids of the accounts that are the parent of another one shown; such an
        account is a group of its own, its own entries a line inside it.
        """
        if hierarchy == 'type':
            Account = self.env['account.account']
            groups = Account._fields['internal_group']._description_selection(self.env)
            types = Account._fields['account_type']._description_selection(self.env)
            group = account.internal_group or 'off'
            group_index = next((i for i, (key, _l) in enumerate(groups) if key == group), 99)
            type_index = next((i for i, (key, _l) in enumerate(types) if key == account.account_type), 99)
            return [('group-%s' % group, dict(groups).get(group, group), group_index),
                    ('type-%s' % account.account_type, dict(types).get(account.account_type, ''), type_index)]
        if hierarchy == 'parent':
            chain = []
            ancestor = account if account.id in parents else account.parent_id
            while ancestor:
                chain.insert(0, ancestor)
                ancestor = ancestor.parent_id
            return [('parent-%s' % a.id, self._odr_account_name(a), self._odr_account_code(a)) for a in chain]
        if hierarchy == 'code':
            code = self._odr_account_code(account)
            return [('code-%s' % code[:size], code[:size], code[:size]) for size in (1, 2) if len(code) > size]
        return []

    @api.model
    def _odr_account_code(self, account):
        """The code of an account: it depends on the company, read in one of its own when the
        company of the report gives it none (an account of another company of the report)."""
        return self._fx_account_code(account)

    @api.model
    def _odr_account_name(self, account):
        code = self._odr_account_code(account)
        name = '%s %s' % (code, account.name) if code else account.name
        if len(self.env.companies) > 1 and account.company_ids and self.env.company not in account.company_ids:
            # with several companies, the accounts of the others say whose they are
            name = '%s (%s)' % (name, ', '.join((account.company_ids & self.env.companies).mapped('name')
                                                or account.company_ids.mapped('name')))
        return name

    @api.model
    def _odr_account_sort(self, account):
        return (self._odr_account_code(account), account.name or '')

    @api.model
    def _odr_group_accounts(self, entries, options, make_leaf, sum_keys):
        """The nodes of the accounts, grouped as options['hierarchy'] says.

        ``entries``: [(account, values)] in the order of the report; ``make_leaf(account, values,
        parent_id, level)`` gives the node of an account; the groups sum the ``sum_keys`` of their
        accounts. Without grouping, the account nodes as they come.
        """
        hierarchy = options.get('hierarchy', 'none')
        if hierarchy == 'none':
            return [make_leaf(account, values, False, 0) for account, values in entries]
        parents = set()
        if hierarchy == 'parent':
            for account, _values in entries:
                ancestor = account.parent_id
                while ancestor:
                    parents.add(ancestor.id)
                    ancestor = ancestor.parent_id
        root = {'children': {}, 'leaves': []}
        for account, values in entries:
            node = root
            for key, name, sort in self._odr_account_path(account, hierarchy, parents):
                node = node['children'].setdefault(key, {'name': name, 'sort': sort, 'children': {}, 'leaves': [],
                                                         'values': dict.fromkeys(sum_keys, 0.0)})
                for value_key in sum_keys:
                    node['values'][value_key] += values.get(value_key) or 0.0
            node['leaves'].append((account, values))

        def build(group, parent_id, level):
            # the own entries of a group (a parent account) first, then its sub-groups
            nodes = [make_leaf(account, values, parent_id, level) for account, values in group['leaves']]
            for key in sorted(group['children'], key=lambda k: (group['children'][k]['sort'], k)):
                child = group['children'][key]
                node_id = '%s|%s' % (parent_id, key) if parent_id else key
                children = build(child, node_id, level + 1)
                line = self._om_line(node_id, child['name'], child['values'], parent_id=parent_id, level=level,
                                     kind='group', has_children=bool(children), count=len(children))
                nodes.append(self._odr_node(node_id, child['name'], line, children))
            return nodes

        return build(root, False, 0)

    # ------------------------------------------------------------------
    # Lines from nodes
    # ------------------------------------------------------------------

    @api.model
    def _odr_node(self, node_id, name, line, children=None):
        return {'id': node_id, 'name': name, 'line': line, 'children': children or []}

    @api.model
    def _om_lines(self, data, options, parent_id=False, offset=0, limit=PAGE_SIZE):
        if self._report_group_by:
            return super()._om_lines(data, options, parent_id, offset, limit)
        if not parent_id:
            nodes = data['tree']
        else:
            node = self._om_find_node(data['tree'], parent_id)
            if not node:
                return [], 0
            if not node['children']:
                if node['line']['has_children']:
                    return self._odr_detail_lines(data, options, node['line'], offset, limit)
                return [], 0
            nodes = node['children']
        page, more = self._om_page(nodes, offset, limit)
        return [node['line'] for node in page], more

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _om_compute(self, options):
        if self._report_group_by:
            return super()._om_compute(options)
        tree, total = self._odr_tree(options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {'tree': tree, 'total': total}

    @api.model
    def _odr_tree(self, options):
        """(nodes, total values or False)."""
        return [], False

    @api.model
    def _om_total(self, data, options):
        if self._report_group_by:
            return super()._om_total(data, options)
        if not data.get('total'):
            return False
        return self._om_line('total', self.env._("Total"), data['total'], kind='total')

    @api.model
    def _odr_line_id_part(self, line_id, prefix):
        """The id of the '<prefix>-<id>' part of a line id, or False."""
        for part in reversed((line_id or '').split('|')):
            key, _sep, value = part.rpartition('-')
            if key == prefix and value.isdigit():
                return int(value)
        return False

    @api.model
    def _odr_period_label(self, options):
        return self._om_period_label(options) or self.env._("Period")

    @api.model
    def _odr_day_before(self, day):
        return fields.Date.to_string(fields.Date.to_date(day) - timedelta(days=1))

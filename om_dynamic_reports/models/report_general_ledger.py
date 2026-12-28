from odoo import api, models
from odoo.tools import SQL
from odoo.tools.translate import LazyTranslate

from .dynamic_report import SHARE_FIELDS

_lt = LazyTranslate(__name__)

ORDERS = {
    'date': 'date, move_name, id',
    'journal_partner': 'journal_id, partner_id, date, move_name, id',
}
EMPTY = {'debit': 0.0, 'credit': 0.0, 'balance': 0.0}


class OmDynamicReportGeneralLedger(models.AbstractModel):
    """General Ledger: every account with its debit, credit and balance; an
    account unfolds into its initial balance and its journal items, with the
    running balance, page by page."""
    _name = 'om.dynamic.report.general.ledger'
    _inherit = 'om.dynamic.report'
    _description = 'Dynamic General Ledger'

    _report_name = 'General Ledger'
    _report_description = _lt("Every account with its journal items and running balance.")
    _report_section = 'ledgers'
    _report_sequence = 20
    _report_icon = 'menu_book'

    @api.model
    def _om_report_title(self):
        return self.env._("General Ledger")

    @api.model
    def _om_name_label(self, options):
        return self.env._("Account")

    @api.model
    def _om_filters(self):
        return self._odr_filters('journal_ids', 'account_ids', 'account_tag_ids', 'partner_ids',
                                 'analytic_account_ids', 'aml_filter_ids')

    @api.model
    def _om_toggles(self):
        return [{'key': 'initial_balance', 'label': self.env._("Initial balance"), 'default': True,
                 'help': self.env._("Start each account with its balance before the period.")}]

    @api.model
    def _om_texts(self):
        return self._odr_account_code_texts()

    @api.model
    def _om_choices(self):
        return [
            self._odr_target_move_choice(),
            {'key': 'display_account', 'label': self.env._("Accounts"), 'default': 'movement', 'choices': [
                ['movement', self.env._("With movements")],
                ['not_zero', self.env._("With balance not zero")],
                ['all', self.env._("All accounts")],
            ]},
            self._odr_account_kind_choice(),
            {'key': 'group_items', 'label': self.env._("Group items by"), 'default': 'none', 'summary': False,
             'choices': [
                 ['none', self.env._("No grouping")],
                 ['partner', self.env._("Partner")],
                 ['tax', self.env._("Tax")],
             ]},
            {'key': 'sortby', 'label': self.env._("Sort journal items by"), 'default': 'date', 'choices': [
                ['date', self.env._("Date")],
                ['journal_partner', self.env._("Journal and partner")],
            ]},
            self._odr_hierarchy_choice(with_type=False),
        ]

    @api.model
    def _om_get_columns(self, options):
        return [
            {'key': 'date', 'label': self.env._("Date"), 'type': 'date', 'detail_only': True},
            {'key': 'journal', 'label': self.env._("Journal"), 'type': 'char', 'detail_only': True},
            {'key': 'partner', 'label': self.env._("Partner"), 'type': 'char', 'detail_only': True},
            {'key': 'label', 'label': self.env._("Label"), 'type': 'char', 'detail_only': True},
            {'key': 'matching', 'label': self.env._("Matching"), 'type': 'char', 'detail_only': True,
             'visible': False},
            {'key': 'amount_currency', 'label': self.env._("Amount in Currency"), 'type': 'float',
             'detail_only': True, 'visible': False},
            {'key': 'currency', 'label': self.env._("Currency"), 'type': 'char', 'detail_only': True,
             'visible': False},
            {'key': 'debit', 'label': self.env._("Debit"), 'type': 'monetary', 'blank_zero': True},
            {'key': 'credit', 'label': self.env._("Credit"), 'type': 'monetary', 'blank_zero': True},
            {'key': 'balance', 'label': self.env._("Balance"), 'type': 'monetary'},
        ]

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    @api.model
    def _odr_initial(self, options, domain):
        initial = {}
        if options['initial_balance']:
            for initial_domain in self._odr_initial_domains(options, domain):
                self._odr_add(initial, self._odr_sums(initial_domain, 'account_id'))
        return initial

    @api.model
    def _odr_tree(self, options):
        empty = {'debit': 0.0, 'credit': 0.0, 'balance': 0.0}
        domain = self._odr_domain(options)
        period = self._odr_sums(domain + self._odr_period_domain(options), 'account_id')
        initial = self._odr_initial(options, domain)
        Account = self.env['account.account'].with_context(active_test=False)
        account_ids = set(period) | set(initial)
        if options['display_account'] == 'all':
            account_domain = [('company_ids', 'parent_of', self.env.companies.ids)]
            if options['account_ids']:
                account_domain.append(('id', 'in', options['account_ids']))
            account_scope = self._odr_account_scope(options)
            if account_scope is not None:
                account_domain.append(('id', 'in', account_scope))
            account_ids |= set(Account.search(account_domain).ids)
        accounts = Account.browse(account_ids).sorted(self._odr_account_sort)
        currency = self._om_currency()
        entries = []
        total = {'debit': 0.0, 'credit': 0.0, 'balance': 0.0}
        for account in accounts:
            opening = initial.get(account.id, empty)
            moves = period.get(account.id, empty)
            values = {key: opening[key] + moves[key] for key in ('debit', 'credit', 'balance')}
            if options['display_account'] == 'movement' and account.id not in period and \
                    currency.is_zero(opening['balance']):
                continue
            if options['display_account'] == 'not_zero' and currency.is_zero(values['balance']):
                continue
            values['_unfold'] = account.id in period or not currency.is_zero(opening['balance'])
            values['_opening'] = opening if account.id in initial else False
            entries.append((account, values))
            for key in total:
                total[key] += values[key]

        unfolded = [account.id for account, values in entries if values['_unfold']]
        groups = self._odr_item_groups(options, domain, unfolded)
        nodes = self._odr_group_accounts(
            entries, options, lambda account, values, parent_id, level:
            self._odr_account_leaf(account, values, parent_id, level, groups.get(account.id)),
            ('debit', 'credit', 'balance'))
        undistributed_domain = self._odr_undistributed_domain(options, domain) if options['initial_balance'] else False
        if undistributed_domain:
            sums = self._odr_sums(undistributed_domain, 'company_id')
            values = {key: sum(v[key] for v in sums.values()) for key in ('debit', 'credit', 'balance')}
            if not currency.is_zero(values['debit']) or not currency.is_zero(values['credit']):
                name = self.env._("Undistributed Profits/Losses")
                nodes.append(self._odr_node('undistributed', name, self._om_line(
                    'undistributed', name, values, kind='leaf')))
                for key in total:
                    total[key] += values[key]
        return nodes, total if nodes else False

    @api.model
    def _odr_account_leaf(self, account, values, parent_id, level, groups=None):
        values = dict(values)
        unfold, opening = values.pop('_unfold'), values.pop('_opening')
        line_id = '%s|account-%s' % (parent_id, account.id) if parent_id else 'account-%s' % account.id
        name = self._odr_account_name(account)
        children = []
        for key, group_name, group_values, group_opening, group_unfold in groups or []:
            child_id = '%s|%s' % (line_id, key)
            children.append(self._odr_node(child_id, group_name, self._om_line(
                child_id, group_name, group_values, parent_id=line_id, level=level + 1, kind='leaf',
                has_children=group_unfold, drill=True, drill_label=self.env._("Journal items of the period"),
                opening=group_opening)))
        extra = {'count': len(children)} if children else {}
        line = self._om_line(line_id, name, values, parent_id=parent_id, level=level, kind='leaf',
                             has_children=unfold, drill=True,
                             drill_label=self.env._("Journal items of the period"), opening=opening, **extra)
        return self._odr_node(line_id, name, line, children)

    # ------------------------------------------------------------------
    # Journal items grouped by partner or by tax
    # ------------------------------------------------------------------

    @api.model
    def _odr_tax_key_sql(self, table):
        """The tax group of a journal item, as text: the tax of a tax line; the ids of the taxes of
        any other item, in order, separated by commas ('' without tax). An item with several taxes
        is in the group of those taxes together, so each item is in one group only."""
        return SQL(
            "COALESCE(%s::text, (SELECT string_agg(rel.account_tax_id::text, ',' ORDER BY rel.account_tax_id)"
            " FROM account_move_line_account_tax_rel rel WHERE rel.account_move_line_id = %s), '')",
            table.tax_line_id, table.id)

    @api.model
    def _odr_tax_grouped_sums(self, domain):
        """{(account id, tax group): {'debit', 'credit', 'balance'}} of the journal items of
        ``domain``, in the currency of the report (at the closing rate, as the accounts)."""
        MoveLine = self.env['account.move.line']
        MoveLine.flush_model(['account_id', 'company_id', 'tax_line_id', 'tax_ids', 'debit', 'credit', 'balance'])
        query = MoveLine._search(domain)
        table = query.table
        if self._fx_analytic_ids():
            # the part of each item its distribution gives the analytic accounts chosen
            keys = dict(self.env.execute_query(query.select(table.id, self._odr_tax_key_sql(table))))
            sums = {}
            for line in MoveLine.search_fetch(domain, ['account_id', 'debit', 'credit', 'balance', *SHARE_FIELDS]):
                self._odr_add(sums, {(line.account_id.id, line.company_id.id, keys[line.id]): {
                    name: self._fx_item_amount(line, name) for name in ('debit', 'credit', 'balance')}})
            rows = [(*key, *amounts.values()) for key, amounts in sums.items()]
        else:
            query.groupby = SQL("1, 2, 3")
            rows = self.env.execute_query(query.select(
                table.account_id, table.company_id, self._odr_tax_key_sql(table),
                SQL("SUM(%s)", table.debit), SQL("SUM(%s)", table.credit), SQL("SUM(%s)", table.balance)))
        converts = self._odr_converts()
        companies = self.env['res.company'].browse({row[1] for row in rows})
        result = {}
        for account_id, company_id, key, debit, credit, balance in rows:
            if converts:
                company = companies.browse(company_id)
                debit, credit, balance = (self._odr_convert(amount, company) for amount in (debit, credit, balance))
            self._odr_add(result, {(account_id, key): {'debit': debit, 'credit': credit, 'balance': balance}})
        return result

    @api.model
    def _odr_group_sums(self, options, domain):
        """{(account id, group value): sums} of the journal items of ``domain``, by partner (its id
        or False) or by tax group (see _odr_tax_key_sql)."""
        if options['group_items'] == 'tax':
            return self._odr_tax_grouped_sums(domain)
        return self._odr_grouped_sums(domain, ['account_id', 'partner_id'])

    @api.model
    def _odr_item_groups(self, options, domain, account_ids):
        """{account id: [(line key, name, values, opening, unfold)]} of the groups of the journal items
        of the accounts ``account_ids``, as the account lines: the initial balance (with the initial
        balance option) and the items of the period. "No partner" or "No tax" last."""
        if options.get('group_items', 'none') == 'none' or not account_ids:
            return {}
        domain = domain + [('account_id', 'in', account_ids)]
        period = self._odr_group_sums(options, domain + self._odr_period_domain(options))
        initial = {}
        if options['initial_balance']:
            for initial_domain in self._odr_initial_domains(options, domain):
                self._odr_add(initial, self._odr_group_sums(options, initial_domain))
        currency = self._om_currency()
        names = self._odr_group_names(options, {value for _account_id, value in set(period) | set(initial)})
        result = {}
        for account_id, value in set(period) | set(initial):
            opening = initial.get((account_id, value), EMPTY)
            moves = period.get((account_id, value), EMPTY)
            values = {key: opening[key] + moves[key] for key in ('debit', 'credit', 'balance')}
            unfold = (account_id, value) in period or not currency.is_zero(opening['balance'])
            if not unfold and currency.is_zero(values['debit']) and currency.is_zero(values['credit']):
                continue
            key, name = names[value]
            result.setdefault(account_id, []).append(
                (key, name, values, opening if (account_id, value) in initial else False, unfold))
        for groups in result.values():
            groups.sort(key=lambda group: (group[0].endswith('-none'), group[1].casefold()))
        return result

    @api.model
    def _odr_group_names(self, options, values):
        """{group value: (line key, name)} of the groups of the journal items."""
        if options['group_items'] == 'tax':
            ids = {int(tax_id) for value in values if value for tax_id in value.split(',')}
            taxes = {tax.id: tax for tax in self.env['account.tax'].with_context(active_test=False).browse(ids)}
            names = {}
            for value in values:
                if not value:
                    names[value] = ('tax-none', self.env._("No tax"))
                    continue
                tax_ids = [int(tax_id) for tax_id in value.split(',')]
                label = ', '.join(self._odr_tax_name(taxes[tax_id]) for tax_id in tax_ids)
                names[value] = ('tax-%s' % '.'.join(map(str, tax_ids)), label)
            return names
        partners = self.env['res.partner'].with_context(active_test=False).browse([value for value in values if value])
        names = {partner.id: ('partner-%s' % partner.id, partner.display_name) for partner in partners}
        if False in values:
            names[False] = ('partner-none', self.env._("No partner"))
        return names

    @api.model
    def _odr_tax_name(self, tax):
        if len(self.env.companies) > 1 and tax.company_id and tax.company_id != self.env.company:
            return '%s (%s)' % (tax.name, tax.company_id.name)
        return tax.name

    @api.model
    def _odr_group_domain(self, line_id):
        """The domain of the journal items of a group line, [] for another line."""
        part = (line_id or '').rpartition('|')[2]
        kind, _sep, value = part.partition('-')
        if kind == 'partner' and (value == 'none' or value.isdigit()):
            return [('partner_id', '=', int(value) if value.isdigit() else False)]
        if kind != 'tax' or not value:
            return []
        # active_test off: an archived tax still marks the items it was applied to
        any_tax = [('active', 'in', (True, False))]
        if value == 'none':
            return [('tax_line_id', '=', False), ('tax_ids', 'not any', any_tax)]
        tax_ids = [int(tax_id) for tax_id in value.split('.') if tax_id.isdigit()]
        exact = [('tax_line_id', '=', False), ('tax_ids', 'not any', [('id', 'not in', tax_ids)] + any_tax)]
        exact += [('tax_ids', 'any', [('id', '=', tax_id)] + any_tax) for tax_id in tax_ids]
        if len(tax_ids) == 1:
            return ['|', ('tax_line_id', '=', tax_ids[0]), '&'] + ['&'] * (len(exact) - 2) + exact
        return exact

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        account_id = self._odr_line_id_part(line['id'], 'account')
        if not account_id:
            return [], 0
        domain = self._odr_domain(options) + self._odr_period_domain(options) + [('account_id', '=', account_id)]
        domain += self._odr_group_domain(line['id'])
        opening = line.get('opening') if options['initial_balance'] else False
        return self._odr_item_lines(line, domain, opening, ORDERS[options['sortby']], offset, limit)

    @api.model
    def _om_line_action(self, options, line_id):
        account_id = self._odr_line_id_part(line_id, 'account')
        if not account_id:
            return False
        account = self.env['account.account'].browse(account_id)
        domain = self._odr_domain(options) + self._odr_period_domain(options) + [('account_id', '=', account_id)]
        return self._odr_journal_items_action(domain + self._odr_group_domain(line_id), account.display_name)

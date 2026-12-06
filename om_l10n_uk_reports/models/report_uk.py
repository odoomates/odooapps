from odoo import api, models
from odoo.fields import Domain

from .uk import (
    ASSET_CATEGORIES, BS_CATEGORIES, CHART_BS, CHART_PL, DEFAULT_FUNCTION, LABELS, OTHER_SIDE, PL_CATEGORIES,
    TYPE_RULES, UK_CHARTS, longest_prefix,
)

SPLIT_TYPES = ('asset_receivable', 'liability_payable')
SWITCH_TYPES = ('asset_receivable', 'liability_payable', 'asset_cash')


def is_earnings(account):
    """The income and expense accounts: their balance starts again every fiscal year (the unaffected earnings
    too, but they sit in the capital and reserves)."""
    return not account.include_initial_balance and account.account_type != 'equity_unaffected'


class OmL10nUkMapping:
    """Where each account goes: the mapping of the company (the account, else the longest code prefix), else
    the UK chart of accounts by the prefix of its code, else its type. Built once per computation."""

    def __init__(self, env, companies):
        self.env = env
        self.companies = companies
        self.by_account = {}
        self.by_prefix = {}
        for row in env['om.l10n.uk.account.map'].sudo().search([('company_id', 'in', companies.ids)]):
            rule = (row.category, row.function or False)
            if row.account_id:
                self.by_account[row.account_id.id] = rule
            elif row.code_prefix:
                self.by_prefix.setdefault(row.company_id.id, {})[row.code_prefix.strip()] = rule
        self._cache = {}

    def _uk_chart(self, account):
        return any((company.root_id.chart_template or '') in UK_CHARTS for company in account.company_ids)

    def _mapped(self, account, code, earnings):
        allowed = PL_CATEGORIES if earnings else BS_CATEGORIES
        rule = self.by_account.get(account.id)
        if rule and rule[0] in allowed:
            return rule
        if code:
            for company in account.company_ids & self.companies:
                rules = self.by_prefix.get(company.id) or self.by_prefix.get(company.root_id.id) or {}
                rule = longest_prefix(rules, code)
                if rule and rule[0] in allowed:
                    return rule
        return None

    def rule(self, account, code=''):
        """(rule, source) of ``account``: for a balance sheet account a category or (category in debit, category
        in credit), for an income or expense account (nature, function); source 'map' (mapped by hand),
        'chart' (known from the UK chart or a definite type) or 'type' (only its type: an unmapped account)."""
        if account.id in self._cache:
            return self._cache[account.id]
        earnings = is_earnings(account)
        result = None
        mapped = self._mapped(account, code, earnings)
        if mapped:
            result = ((mapped[0], mapped[1] or DEFAULT_FUNCTION.get(mapped[0])) if earnings else mapped[0], 'map')
        if result is None and code and self._uk_chart(account):
            rule = longest_prefix(CHART_PL if earnings else CHART_BS, code)
            if rule:
                result = ((rule[0], rule[1] or DEFAULT_FUNCTION.get(rule[0])) if earnings else rule, 'chart')
        if result is None:
            rule, known = TYPE_RULES.get(account.account_type, (None, False))
            fits = rule and (isinstance(rule, tuple) and rule[0] in PL_CATEGORIES) == earnings
            if not fits:
                rule, known = (('other_operating_expenses', 'administrative') if earnings
                               else 'e4_other_creditors'), False
            result = (rule, 'chart' if known else 'type')
        self._cache[account.id] = result
        return result


class OmL10nUkReport(models.AbstractModel):
    """What the UK statements share: the UK companies among those of the company switcher, the mapping of the
    accounts, the previous year column, and the lines of a statement each unfolding into the accounts it takes,
    each account opening its journal items.

    A statement gives its rows (``_uk_rows``) and, for each period, {line: amount} and the parts of each line
    ({part key: {'name', 'amount', 'accounts': {account id: partner ids or None}, 'domains'}}).
    """
    _name = 'om.l10n.uk.report'
    _inherit = 'om.dynamic.report'
    _description = 'UK Statement'

    _report_section = 'uk'
    _report_rounding = True

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'uk': self.env._("United Kingdom")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _uk_is_uk(self, company):
        root = company.root_id
        return (root.chart_template or '') in UK_CHARTS or root.account_fiscal_country_id.code in ('GB', 'XI')

    @api.model
    def _fx_companies(self):
        return super()._fx_companies().filtered(self._uk_is_uk)

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self.env.companies.filtered(lambda company: not self._uk_is_uk(company))
        if left_out and left_out == self.env.companies:
            notices.append(self.env._(
                "This report follows the UK Companies Act formats: %(companies)s is not a UK company. Choose a UK "
                "company in the company switcher.", companies=', '.join(left_out.mapped('name'))))
        elif left_out:
            notices.append(self.env._("Left out, not UK companies: %(companies)s.",
                                      companies=', '.join(left_out.mapped('name'))))
        if not (left_out and left_out == self.env.companies):
            data = self._om_compute_cached(options)
            if data.get('unknown'):
                accounts = self.env['account.account'].browse(data['unknown'])
                notices.append(self.env._(
                    "Accounts placed by their type only (map them in Configuration > UK Statements Mapping): "
                    "%(accounts)s.", accounts=', '.join(self._odr_account_name(account) for account in accounts)))
            notices += self._uk_extra_notices(options, data)
        return ' '.join(notices)

    @api.model
    def _uk_extra_notices(self, options, data):
        return []

    @api.model
    def _uk_crn(self):
        """The Companies House registration number of the company, from its partner identifiers."""
        identifiers = self.env.company.partner_id.additional_identifiers or {}
        return identifiers.get('GB_CRN') or ''

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                 'help': self.env._("Lines without amount in any column are not shown; headings and totals are "
                                    "always shown.")}]

    @api.model
    def _om_choices(self):
        return [self._odr_target_move_choice()]

    @api.model
    def _om_name_label(self, options):
        return self.env._("Item")

    # ------------------------------------------------------------------
    # Balances
    # ------------------------------------------------------------------

    @api.model
    def _uk_mapping(self):
        return OmL10nUkMapping(self.env, self._odr_companies())

    @api.model
    def _uk_balances(self, domain, flow=False):
        """[(account, partner id or None, balance)] of the journal items of ``domain``, in the currency of the
        report; the receivable and payable accounts partner by partner."""
        self.env.flush_all()
        Account = self.env['account.account']
        rows = []
        split = Account
        sums = self._odr_grouped_sums(domain, ['account_id'], flow)
        for account in Account.browse([key[0] for key in sums if key[0]]):
            if account.account_type in SPLIT_TYPES:
                split |= account
            else:
                rows.append((account, None, sums[(account.id,)]['balance']))
        if split:
            by_partner = self._odr_grouped_sums(
                Domain.AND([domain, [('account_id', 'in', split.ids)]]), ['account_id', 'partner_id'], flow)
            for (account_id, partner_id), values in by_partner.items():
                rows.append((Account.browse(account_id), partner_id or False, values['balance']))
        return rows

    @api.model
    def _uk_bs_category(self, account, rule, balance):
        """The category of a balance sheet account for its balance: a rule with two sides by the sign of the
        balance; a customer in credit, a vendor in debit or a bank account in overdraft on the other side."""
        if isinstance(rule, tuple):
            return rule[0] if balance >= 0 else rule[1]
        if account.account_type in SWITCH_TYPES and rule in OTHER_SIDE:
            debit_side = rule in ASSET_CATEGORIES
            if (balance < 0) == debit_side:
                return OTHER_SIDE[rule]
        return rule

    @api.model
    def _uk_add(self, amounts, parts, line, key, name, value, account=None, partner_id=None, domain=None):
        """Add ``value`` to ``line`` and to its part ``key`` (an account, or a group of journal items)."""
        amounts[line] = amounts.get(line, 0.0) + value
        part = parts.setdefault(line, {}).setdefault(key, {'name': name, 'amount': 0.0, 'accounts': {},
                                                           'domains': []})
        part['amount'] += value
        if account is not None:
            partners = part['accounts'].get(account.id, set())
            if partner_id is None or partners is None:
                part['accounts'][account.id] = None
            else:
                partners.add(partner_id)
                part['accounts'][account.id] = partners
        if domain:
            part['domains'].append(domain)

    @api.model
    def _uk_part_domain(self, part):
        domains = [Domain(domain) for domain in part['domains']]
        for account_id, partners in part['accounts'].items():
            leaf = Domain('account_id', '=', account_id)
            if partners is not None:
                ids = [partner for partner in partners if partner]
                partner_domain = Domain('partner_id', 'in', ids) if ids else Domain.FALSE
                if False in partners:
                    partner_domain |= Domain('partner_id', '=', False)
                leaf &= partner_domain
            domains.append(leaf)
        return Domain.OR(domains) if domains else Domain.FALSE

    # ------------------------------------------------------------------
    # Statement
    # ------------------------------------------------------------------

    @api.model
    def _uk_rows(self, options):
        return []

    @api.model
    def _uk_periods(self, options):
        """[{'date_from', 'date_to', 'column', 'label', ...}]: the current period and the previous one."""
        return []

    @api.model
    def _uk_period_data(self, options, period, mapping):
        """({line: amount}, {line: {part key: part}}, {unmapped account ids}) of ``period``."""
        return {}, {}, set()

    @api.model
    def _uk_period_domain(self, options, period):
        return Domain.AND([self._odr_domain(options), [('date', '<=', str(period['date_to']))]] + (
            [[('date', '>=', str(period['date_from']))]] if period.get('date_from') else []))

    @api.model
    def _om_get_columns(self, options):
        columns = [{'key': period['column'], 'label': period['label'], 'type': 'monetary', 'drill': True}
                   for period in self._uk_periods(options)]
        if columns:
            columns[0]['optional'] = False
        return columns

    @api.model
    def _uk_compute(self, options):
        periods = self._uk_periods(options)
        mapping = self._uk_mapping()
        computed = [self._uk_period_data(options, period, mapping) for period in periods]
        rows = self._uk_rows(options)
        values = {}
        for kind, key, _level, extra in rows:
            if kind == 'line':
                values[key] = {period['column']: computed[index][0].get(key, 0.0)
                               for index, period in enumerate(periods)}
            elif kind == 'total':
                values[key] = {period['column']: sum(sign * values[item][period['column']] for sign, item in extra)
                               for period in periods}
        return {
            'values': values,
            'names': {key: str(LABELS[key]) for _kind, key, _level, _extra in rows},
            'periods': [{'column': period['column'], 'parts': parts, 'domain': list(self._uk_period_domain(
                options, period))} for period, (_amounts, parts, _unknown) in zip(periods, computed)],
            'unknown': sorted({account_id for _a, _p, unknown in computed for account_id in unknown}),
        }

    @api.model
    def _om_compute(self, options):
        data = self._uk_compute(options)
        tree = self._uk_tree(self._uk_rows(options), data, options)
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {**data, 'tree': tree, 'total': False}

    @api.model
    def _uk_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values())

    @api.model
    def _uk_tree(self, rows, data, options):
        hide_zero = options.get('hide_zero')
        nodes = []
        for kind, key, level, _extra in rows:
            name = data['names'][key]
            node_id = 'l-%s' % key
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            values = data['values'][key]
            if kind == 'total':
                line = self._om_line(node_id, name, values, level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            children = self._uk_part_nodes(key, node_id, level, data)
            if hide_zero and not children and self._uk_is_zero(values):
                continue
            line = self._om_line(node_id, name, values, level=level, kind='leaf', has_children=bool(children),
                                 count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
        return nodes

    @api.model
    def _uk_part_nodes(self, key, parent_id, level, data):
        merged = {}
        for period in data['periods']:
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'][period['column']] = entry['values'].get(period['column'], 0.0) + part['amount']
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._uk_is_zero(entry['values']):
                continue
            node_id = '%s|p-%s' % (parent_id, part_key)
            line = self._om_line(node_id, entry['name'], entry['values'], parent_id=parent_id, level=level + 1,
                                 kind='detail', drill=True)
            nodes.append(self._odr_node(node_id, entry['name'], line))
        return nodes

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        period = next((period for period in data['periods'] if period['column'] == column_key), None)
        return period and self._uk_items_action(data, line_id, period)

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return data['periods'] and self._uk_items_action(data, line_id, data['periods'][0])

    @api.model
    def _uk_items_action(self, data, line_id, period):
        """The journal items behind a line (all its parts) or a part of a line, in ``period``."""
        line_key, _sep, part_key = (line_id or '').partition('|')
        line_key = line_key[2:] if line_key.startswith('l-') else line_key
        parts = period['parts'].get(line_key) or {}
        if part_key:
            part_key = part_key[2:] if part_key.startswith('p-') else part_key
            parts = {part_key: parts[part_key]} if part_key in parts else {}
        if not parts:
            return False
        domain = Domain.AND([Domain(period['domain']),
                             Domain.OR([self._uk_part_domain(part) for part in parts.values()])])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _om_export_extra(self, options):
        note = self.env._("Format of Schedule 1 to the Small Companies and Groups (Accounts and Directors' Report) "
                          "Regulations 2008 (SI 2008/409). Amounts in %(currency)s.",
                          currency=self._om_currency().name)
        crn = self._uk_crn()
        if crn:
            note += ' ' + self.env._("Company registration number: %(crn)s.", crn=crn)
        return {'note': note}

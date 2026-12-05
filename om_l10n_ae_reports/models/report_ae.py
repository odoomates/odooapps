from odoo import api, models
from odoo.fields import Domain

from .ifrs import (
    BS_CATEGORIES, FUNCTION_DEFAULTS, FUNCTION_TEMPLATES, NON_TRADE_RULE, OCI_CATEGORIES, PL_CATEGORIES,
    TEMPLATE_RULES, TRADE_CATEGORIES, TYPE_RULES, category_side,
)

UAE_CHARTS = ('ae',)

# the units the amounts can be printed in: (key, divisor, decimals)
AMOUNT_UNITS = (
    ('decimals', 1, 2),
    ('units', 1, 0),
    ('thousands', 1000, 0),
    ('millions', 1000000, 2),
)


class OmL10nAeMapping:
    """Where each account goes: the mapping of the company (an account, or the longest code prefix), else the
    account of the UAE chart it comes from, the head (parent account) it sits under, and last its type. Built once
    per computation."""

    def __init__(self, env, companies):
        self.env = env
        Map = env['om.l10n.ae.account.map'].sudo()
        rows = Map.search([('company_id', 'in', companies.ids)])
        self.by_account = {}
        self.by_prefix = {}
        self.function_by_account = {}
        self.function_by_prefix = {}
        for row in rows:
            if row.account_id:
                self.by_account[row.account_id.id] = row.category
                if row.function:
                    self.function_by_account[row.account_id.id] = row.function
            elif row.code_prefix:
                prefix = row.code_prefix.strip()
                self.by_prefix.setdefault(row.company_id.id, {})[prefix] = row.category
                if row.function:
                    self.function_by_prefix.setdefault(row.company_id.id, {})[prefix] = row.function
        self.companies = companies
        self._templates = {}
        self._cache = {}

    def _template_names(self, accounts):
        """{account id: template id} of the accounts created from a chart template (xml id
        account.<company id>_<template id>)."""
        todo = [account_id for account_id in accounts.ids if account_id not in self._templates]
        if todo:
            for data in self.env['ir.model.data'].sudo().search_fetch(
                    [('model', '=', 'account.account'), ('module', '=', 'account'), ('res_id', 'in', todo)],
                    ['name', 'res_id']):
                prefix, _sep, template = data.name.partition('_')
                if prefix.isdigit() and template:
                    self._templates.setdefault(data.res_id, template)
            for account_id in todo:
                self._templates.setdefault(account_id, False)
        return self._templates

    @staticmethod
    def _fits(rule, earnings):
        """Whether a rule suits the account: an income or expense category for the accounts whose balance starts
        again every year, a balance sheet category for the others."""
        categories = rule if isinstance(rule, tuple) else (rule,)
        allowed = PL_CATEGORIES if earnings else BS_CATEGORIES
        return all(category in allowed for category in categories)

    @staticmethod
    def is_earnings(account):
        """The income and expense accounts: their balance starts again every year (the unaffected earnings too,
        but those sit in the equity)."""
        return not account.include_initial_balance and account.account_type != 'equity_unaffected'

    def _prefix_value(self, table, account, code):
        for company in account.company_ids & self.companies:
            values = table.get(company.root_id.id, {}) or table.get(company.id, {})
            for size in range(len(code), 0, -1):
                if code[:size] in values:
                    yield values[code[:size]]
                    break

    def rule(self, account, code=''):
        """(rule, source) of ``account``: source 'map' (mapped by hand), 'chart' (known from the UAE chart or a
        definite type) or 'type' (only its type: an unmapped account)."""
        if account.id in self._cache:
            return self._cache[account.id]
        earnings = self.is_earnings(account)
        result = None
        if account.id in self.by_account and self._fits(self.by_account[account.id], earnings):
            result = (self.by_account[account.id], 'map')
        if result is None and code:
            for rule in self._prefix_value(self.by_prefix, account, code):
                if self._fits(rule, earnings):
                    result = (rule, 'map')
                    break
        if result is None:
            result = self._chart_rule(account, earnings)
        self._cache[account.id] = result
        return result

    def function(self, account, code, category):
        """The function of an expense of ``category`` (Statement of Profit or Loss by function): the mapping of
        the company, the UAE chart, else the default of the category; False for the categories that keep their
        own line."""
        if category not in FUNCTION_DEFAULTS:
            return False
        if account.id in self.function_by_account:
            return self.function_by_account[account.id]
        if code:
            for function in self._prefix_value(self.function_by_prefix, account, code):
                return function
        template = self._template_names(account).get(account.id)
        return FUNCTION_TEMPLATES.get(template) or FUNCTION_DEFAULTS[category]

    def _chart_rule(self, account, earnings):
        templates = self._template_names(account)
        template = templates.get(account.id)
        if template in TEMPLATE_RULES and self._fits(TEMPLATE_RULES[template], earnings):
            return TEMPLATE_RULES[template], 'chart'
        parent = account.parent_id
        while parent:
            parent_template = self._template_names(parent).get(parent.id)
            if parent_template in TEMPLATE_RULES and self._fits(TEMPLATE_RULES[parent_template], earnings):
                return TEMPLATE_RULES[parent_template], 'chart'
            parent = parent.parent_id
        if account.account_type in ('asset_receivable', 'liability_payable') and account.non_trade:
            return NON_TRADE_RULE, 'chart'
        rule, known = TYPE_RULES.get(account.account_type, (False, False))
        if not rule or not self._fits(rule, earnings):
            rule, known = ('other_expenses' if earnings else NON_TRADE_RULE), False
        return rule, 'chart' if known else 'type'


class OmL10nAeReport(models.AbstractModel):
    """What the UAE statements share: the companies with UAE books among those of the company switcher, the
    mapping of the accounts to the IFRS lines, the unit of the amounts, and the lines of a statement each
    unfolding into the accounts it takes, each account opening its journal items.

    A statement computes, for each period, {line key: {column: amount}} and the parts of each line
    ({part key: {'name', 'amount', 'domains'}}): the accounts behind the amounts.
    """
    _name = 'om.l10n.ae.report'
    _inherit = 'om.dynamic.report'
    _description = 'UAE Financial Statement'

    _report_section = 'uae'
    # the unit of the amounts is a setting of the company, printed in the title of the statements
    _report_rounding = False

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'uae': self.env._("United Arab Emirates")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _ae_is_uae(self, company):
        root = company.root_id
        return (root.chart_template or '') in UAE_CHARTS or root.account_fiscal_country_id.code == 'AE'

    @api.model
    def _fx_companies(self):
        # only the companies keeping UAE books: the mapping follows the UAE chart of accounts
        return super()._fx_companies().filtered(self._ae_is_uae)

    @api.model
    def _ae_left_out(self):
        return self.env.companies.filtered(lambda company: not self._ae_is_uae(company))

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self._ae_left_out()
        if left_out and left_out == self.env.companies:
            notices.append(self.env._(
                "These statements are made for companies keeping UAE books: %(companies)s does not. Choose a UAE "
                "company in the company switcher.", companies=', '.join(left_out.mapped('name'))))
        elif left_out:
            notices.append(self.env._(
                "Left out, not UAE companies: %(companies)s.", companies=', '.join(left_out.mapped('name'))))
        notices += self._ae_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _ae_extra_notices(self, options):
        return []

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _ae_unit_choice(self):
        return {'key': 'amount_unit', 'label': self.env._("Amounts"), 'icon': 'payments', 'menu': 'bar',
                'default': self.env.company.om_amount_unit or 'decimals',
                'choices': [['decimals', self.env._("With fils")], ['units', self.env._("In units")],
                            ['thousands', self.env._("In thousands")], ['millions', self.env._("In millions")]]}

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                 'help': self.env._("Lines without amount in any column are not shown; headings and totals are "
                                    "always shown.")}]

    @api.model
    def _om_choices(self):
        return [self._ae_unit_choice(), self._odr_target_move_choice()]

    @api.model
    def _om_name_label(self, options):
        return ''

    # ------------------------------------------------------------------
    # Units
    # ------------------------------------------------------------------

    @api.model
    def _ae_unit(self, options):
        """(divisor, decimals) of the unit of the amounts."""
        unit = options.get('amount_unit') or 'decimals'
        return next(((divisor, digits) for key, divisor, digits in AMOUNT_UNITS if key == unit), (1, 2))

    @api.model
    def _ae_scale(self, options, values):
        """The amounts of ``values`` in the unit of the report, rounded to its decimals."""
        divisor, digits = self._ae_unit(options)
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return values
        return {key: round(value / divisor, digits) if isinstance(value, float) else value
                for key, value in values.items()}

    @api.model
    def _ae_amount_column(self, options, key, label, **extra):
        """A column of amounts in the unit of the report: monetary with fils, else a number."""
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return {'key': key, 'label': label, 'type': 'monetary', 'drill': True, **extra}
        return {'key': key, 'label': label, 'type': 'float', 'digits': self._ae_unit(options)[1], 'drill': True,
                **extra}

    @api.model
    def _ae_unit_label(self, options):
        labels = {
            'decimals': self.env._("Amounts in %(currency)s"),
            'units': self.env._("Amounts in %(currency)s, rounded to the unit"),
            'thousands': self.env._("Amounts in %(currency)s thousands"),
            'millions': self.env._("Amounts in %(currency)s millions"),
        }
        return labels[options.get('amount_unit') or 'decimals'] % {'currency': self._om_currency().name}

    @api.model
    def _ae_rounding_note(self, options):
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return self._ae_unit_label(options) + '.'
        return self.env._(
            "%(unit)s. Each figure is rounded on its own from the exact amount: a total may differ from the sum of "
            "the rounded figures above it.", unit=self._ae_unit_label(options))

    @api.model
    def _ae_standard_label(self):
        if self.env.company.om_ae_framework == 'ifrs_sme':
            return self.env._("IFRS for SMEs")
        return self.env._("IFRS")

    # ------------------------------------------------------------------
    # Mapping and balances
    # ------------------------------------------------------------------

    @api.model
    def _ae_mapping(self):
        return OmL10nAeMapping(self.env, self._odr_companies())

    @api.model
    def _ae_is_earnings(self, account):
        """The accounts whose balance starts again at zero every fiscal year: income, expenses and the
        unaffected earnings."""
        return not account.include_initial_balance

    @api.model
    def _ae_partner_split(self, account, rule):
        """Whether the balances of ``account`` are read partner by partner: the receivables and payables, a
        customer in credit being an advance received, a vendor in debit an advance paid."""
        if account.account_type in ('asset_receivable', 'liability_payable'):
            return True
        return not isinstance(rule, tuple) and rule in TRADE_CATEGORIES

    @api.model
    def _ae_balances(self, domain, mapping, flow=False):
        """[(account, partner id or None, balance)] of the journal items of ``domain``, in the currency of the
        report; receivables and payables partner by partner."""
        self.env.flush_all()
        Account = self.env['account.account']
        rows = []
        split = Account
        sums = self._odr_grouped_sums(domain, ['account_id'], flow)
        accounts = Account.browse([key[0] for key in sums if key[0]])
        for account in accounts:
            rule, _source = mapping.rule(account, self._odr_account_code(account))
            if not self._ae_is_earnings(account) and self._ae_partner_split(account, rule):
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
    def _ae_add_part(self, parts, category, key, name, balance, domain):
        """Add ``balance`` to the part ``key`` of ``category``."""
        part = parts.setdefault(category, {}).setdefault(key, {'name': name, 'balance': 0.0, 'domains': []})
        part['balance'] += balance
        part['domains'].append(domain)

    @api.model
    def _ae_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _ae_bs_balances(self, options, date_to, fiscal_start, mapping, with_earnings=True):
        """({category: balance}, {category: {part key: part}}, [unmapped accounts]) of the statement of financial
        position at ``date_to``; balances as debit - credit, in the currency of the report (at the closing rate of
        that date). The income and expenses are in the equity unless ``with_earnings`` is False: those of the
        fiscal year starting on ``fiscal_start`` as the profit for the year and the earlier ones as earnings
        brought forward, both in the retained earnings; the other comprehensive income of all years in the other
        reserves."""
        date_to = str(date_to)
        fiscal_start = str(fiscal_start)
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        rows = report._ae_balances(base, mapping)
        balances = {}
        parts = {}
        unmapped = []
        earnings = self.env['account.account']
        for account, partner_id, balance in rows:
            if report._ae_is_earnings(account):
                earnings |= account
                continue
            if report._om_currency().is_zero(balance):
                continue
            rule, source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unmapped.append(account)
            category = category_side(rule, balance)
            balances[category] = balances.get(category, 0.0) + balance
            key, domain = report._ae_account_part(account, partner_id)
            report._ae_add_part(parts, category, key, report._odr_account_name(account), balance, domain)
        if earnings and with_earnings:
            unaffected = earnings.filtered(lambda account: account.account_type == 'equity_unaffected')
            oci = earnings.filtered(lambda account: account not in unaffected and mapping.rule(
                account, report._odr_account_code(account))[0] in OCI_CATEGORIES)
            pl_accounts = earnings - unaffected - oci
            current = sum(balance for _a, _p, balance in report._ae_balances(
                base + [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)], mapping))
            total = sum(balance for _a, _p, balance in report._ae_balances(
                base + [('account_id', 'in', (pl_accounts | unaffected).ids)], mapping))
            oci_total = sum(balance for _a, _p, balance in report._ae_balances(
                base + [('account_id', 'in', oci.ids)], mapping)) if oci else 0.0
            for category, key, name, balance, domain in (
                    ('retained_earnings', 'earnings-current', self.env._("Profit for the year"), current,
                     [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)]),
                    ('retained_earnings', 'earnings-previous', self.env._("Earnings brought forward"),
                     total - current,
                     ['|', ('account_id', 'in', unaffected.ids),
                      '&', ('account_id', 'in', pl_accounts.ids), ('date', '<', fiscal_start)]),
                    ('other_reserves', 'earnings-oci', self.env._("Accumulated other comprehensive income"),
                     oci_total, [('account_id', 'in', oci.ids)])):
                if report._om_currency().is_zero(balance):
                    continue
                balances[category] = balances.get(category, 0.0) + balance
                report._ae_add_part(parts, category, key, name, balance, domain)
        return balances, parts, unmapped

    @api.model
    def _ae_pl_balances(self, options, date_from, date_to, mapping):
        """({category: balance}, {category: {part key: part}}, [unmapped accounts]) of the income and expenses
        from ``date_from`` to ``date_to``, debit - credit, in the currency of the report (month by month at the
        average rate). The expenses split by function are also under 'fn_<function>'."""
        date_from, date_to = str(date_from), str(date_to)
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        balances = {}
        parts = {}
        unmapped = []
        for account, _partner, balance in report._ae_balances(domain, mapping, flow=True):
            if not report._ae_is_earnings(account) or account.account_type == 'equity_unaffected':
                continue
            code = report._odr_account_code(account)
            rule, source = mapping.rule(account, code)
            if source == 'type':
                unmapped.append(account)
            category = category_side(rule, balance)
            key, part_domain = report._ae_account_part(account, None)
            name = report._odr_account_name(account)
            targets = [category]
            function = mapping.function(account, code, category)
            if function:
                targets.append('fn_%s' % function)
            for target in targets:
                balances[target] = balances.get(target, 0.0) + balance
                report._ae_add_part(parts, target, key, name, balance, part_domain)
        return balances, parts, unmapped

    @api.model
    def _ae_line_parts(self, parts, categories, sign):
        """The parts of a line made of ``categories``: {part key: {'name', 'amount', 'domains'}}, the amounts
        with the sign of the line."""
        merged = {}
        for category in categories:
            for key, part in (parts.get(category) or {}).items():
                entry = merged.setdefault(key, {'name': part['name'], 'amount': 0.0, 'domains': []})
                entry['amount'] += sign * part['balance']
                entry['domains'] += part['domains']
        return merged

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    @api.model
    def _ae_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _ae_part_domain(self, part):
        """The journal items of a part: those of its accounts (and partners), merged into one domain."""
        by_account = {}
        others = []
        for domain in part['domains']:
            if len(domain) == 2 and domain[0][0] == 'account_id' and domain[1][0] == 'partner_id':
                by_account.setdefault(domain[0], []).append(domain[1][2])
            else:
                others.append(domain)
        merged = [Domain.AND([[account_leaf], [('partner_id', 'in', [p for p in partners if p])]])
                  if all(partners) else
                  Domain.AND([[account_leaf], Domain.OR([[('partner_id', 'in', [p for p in partners if p])],
                                                         [('partner_id', '=', False)]])])
                  for account_leaf, partners in by_account.items()]
        return Domain.OR(merged + [Domain(domain) for domain in others]) if merged or others else Domain.FALSE

    @api.model
    def _ae_period_domain(self, options, period):
        return Domain.AND([self._odr_domain(options), period['domain']])

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        if column_key not in data['column_periods']:
            return False
        return self._ae_items_action(options, data, line_id, data['column_periods'][column_key])

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._ae_items_action(options, data, line_id, 0)

    @api.model
    def _ae_items_action(self, options, data, line_id, index):
        """The journal items behind a line (all its parts) or a part of a line, in the period ``index``."""
        line_key, _sep, part_key = (line_id or '').partition('|')
        line_key = line_key[2:] if line_key.startswith('l-') else line_key
        period = data['periods'][index]
        parts = period['parts'].get(line_key) or {}
        if part_key:
            part_key = part_key[2:] if part_key.startswith('p-') else part_key
            parts = {part_key: parts[part_key]} if part_key in parts else {}
        if not parts:
            return False
        domain = Domain.OR([self._ae_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._ae_period_domain(options, period), domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _ae_tree(self, rows, data, options):
        """The nodes of the statement: one per row (heading, line, total), the lines unfolding into their parts.
        ``data['values']``: {key: {column: amount}}; ``data['periods'][i]['parts']`` the parts of the lines,
        period by period; ``data['columns']`` the column of each period."""
        hide_zero = options.get('hide_zero')
        nodes = []
        kinds = []
        for row in rows:
            kind, key, label, level = row[:4]
            name = str(label)
            node_id = 'l-%s' % key
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                kinds.append((kind, level))
                continue
            values = data['values'].get(key) or {}
            if kind == 'total':
                line = self._om_line(node_id, name, self._ae_scale(options, values), level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                kinds.append((kind, level))
                continue
            children = self._ae_part_nodes(key, node_id, level, data, options)
            if hide_zero and not children and self._ae_is_zero(values):
                continue
            line = self._om_line(node_id, name, self._ae_scale(options, values), level=level, kind='leaf',
                                 has_children=bool(children), count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
            kinds.append((kind, level))
        if hide_zero:
            nodes = [node for index, node in enumerate(nodes) if self._ae_heading_filled(kinds, index)]
        return nodes

    @api.model
    def _ae_heading_filled(self, kinds, index):
        """Whether the row at ``index`` is not a heading, or a heading with a line under it (up to the next row
        of its level or above)."""
        kind, level = kinds[index]
        if kind != 'title':
            return True
        for next_kind, next_level in kinds[index + 1:]:
            if next_level <= level:
                return False
            if next_kind == 'line':
                return True
        return False

    @api.model
    def _ae_part_nodes(self, key, parent_id, level, data, options):
        merged = {}
        for index, period in enumerate(data['periods']):
            column = data['columns'][index]
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'][column] = entry['values'].get(column, 0.0) + part['amount']
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._ae_is_zero(entry['values']):
                continue
            node_id = '%s|p-%s' % (parent_id, part_key)
            line = self._om_line(node_id, entry['name'], self._ae_scale(options, entry['values']),
                                 parent_id=parent_id, level=level + 1, kind='detail', drill=True)
            nodes.append(self._odr_node(node_id, entry['name'], line))
        return nodes

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _ae_unmapped_notice(self, data):
        if not data.get('unmapped'):
            return []
        accounts = self.env['account.account'].browse(data['unmapped'])
        return [self.env._(
            "Accounts not mapped to the IFRS statements, placed by their type: %(accounts)s. Map them in "
            "Accounting > Configuration > UAE > Statement Mapping.",
            accounts=', '.join(self._odr_account_name(account) for account in accounts))]

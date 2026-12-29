from odoo import api, models
from odoo.fields import Domain

from .syscohada import (
    BILAN_UNKNOWN,
    NOTES,
    OHADA_CHARTS,
    PARTNER_PREFIXES,
    code_rule,
    is_ref,
    is_syscebnl,
)

# where an account goes when nothing else places it: by its type
TYPE_RULES = {
    'asset_receivable': ('BI', 'DI'),
    'asset_cash': ('BS', 'DR'),
    'asset_current': ('BJ', 'DM'),
    'asset_prepayments': 'BJ',
    'asset_non_current': 'AS',
    'asset_fixed': 'AM',
    'liability_payable': ('BH', 'DJ'),
    'liability_credit_card': ('BS', 'DR'),
    'liability_current': ('BJ', 'DM'),
    'liability_non_current': 'DA',
    'equity': 'CG',
    'equity_retained': 'CH',
    'income': 'TH',
    'income_other': 'TH',
    'expense': 'RJ',
    'expense_depreciation': 'RL',
    'expense_direct_cost': 'RE',
}


class OmOhadaMapping:
    """Where each account goes: the mapping of the company (an account, or the longest code prefix), else the
    SYSCOHADA account of the chart it was created from, else its own code in the SYSCOHADA numbering, and last its
    type. Built once per computation."""

    def __init__(self, env, companies):
        self.env = env
        rows = env['om.l10n.ohada.account.map'].sudo().search([('company_id', 'in', companies.ids)])
        self.by_account = {}
        self.by_prefix = {}
        for row in rows:
            if row.account_id:
                self.by_account[row.account_id.id] = row.line
            elif row.code_prefix:
                self.by_prefix.setdefault(row.company_id.id, {})[row.code_prefix.strip()] = row.line
        self.companies = companies
        self._templates = {}
        self._cache = {}

    def _template_codes(self, accounts):
        """{account id: SYSCOHADA code} of the accounts created from the chart (xml id
        account.<company id>_pcg_<code>)."""
        todo = [account_id for account_id in accounts.ids if account_id not in self._templates]
        if todo:
            for data in self.env['ir.model.data'].sudo().search_fetch(
                    [('model', '=', 'account.account'), ('module', '=', 'account'), ('res_id', 'in', todo)],
                    ['name', 'res_id']):
                prefix, _sep, template = data.name.partition('_')
                if prefix.isdigit() and template.startswith('pcg_'):
                    self._templates.setdefault(data.res_id, template[4:])
            for account_id in todo:
                self._templates.setdefault(account_id, False)
        return self._templates

    @staticmethod
    def is_earnings(account):
        """The accounts whose balance starts again at zero every fiscal year: income and expenses (the
        unaffected earnings are kept apart by the reports)."""
        return not account.include_initial_balance

    @staticmethod
    def fits(rule, earnings):
        """Whether a rule suits the account: a Compte de resultat line for an income or expense account, a Bilan
        rule for the others."""
        first = rule[0] if isinstance(rule, tuple) else rule
        key = first.partition(':')[0]
        return key[:1] in ('T', 'R') if earnings else key[:1] in ('A', 'B', 'C', 'D')

    def rule(self, account, code=''):
        """(rule, source) of ``account``: source 'map' (mapped by hand), 'chart' (known from the SYSCOHADA
        numbering) or 'type' (only its type: an unmapped account)."""
        if account.id in self._cache:
            return self._cache[account.id]
        earnings = self.is_earnings(account)
        result = None
        if account.id in self.by_account and self.fits(self.by_account[account.id], earnings):
            result = (self.by_account[account.id], 'map')
        if result is None and code:
            for company in account.company_ids & self.companies:
                rules = self.by_prefix.get(company.root_id.id, {}) or self.by_prefix.get(company.id, {})
                for size in range(len(code), 0, -1):
                    rule = rules.get(code[:size])
                    if rule and self.fits(rule, earnings):
                        result = (rule, 'map')
                        break
                if result:
                    break
        if result is None:
            for source_code in (self._template_codes(account).get(account.id), code):
                rule, known = code_rule(source_code or '', earnings)
                if rule and known:
                    result = (rule, 'chart')
                    break
        if result is None:
            rule = TYPE_RULES.get(account.account_type)
            if not rule or not self.fits(rule, earnings):
                rule = ('RJ' if account.internal_group == 'expense' else 'TH') if earnings else BILAN_UNKNOWN
            result = (rule, 'type')
        self._cache[account.id] = result
        return result


class OmL10nOhadaReport(models.AbstractModel):
    """What the SYSCOHADA statements share: the companies keeping their books on a SYSCOHADA chart among those of
    the company switcher, the notice for the others (SYSCEBNL entities included), the mapping of the accounts, and
    the lines of a statement each unfolding into the accounts it takes, each account opening its journal items.

    A statement computes, for each period, {line key: {column: amount}} and the parts of each line
    ({part key: {'name', 'values', 'domains'}}): the accounts, or a group of accounts, behind the amounts.
    """
    _name = 'om.l10n.ohada.report'
    _inherit = 'om.dynamic.report'
    _description = 'SYSCOHADA Statement'

    _report_section = 'ohada'
    _report_rounding = True

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'ohada': self.env._("OHADA")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _ohada_chart(self, company):
        return company.root_id.chart_template or ''

    @api.model
    def _ohada_is_ohada(self, company):
        return self._ohada_chart(company) in OHADA_CHARTS

    @api.model
    def _fx_companies(self):
        # only the companies keeping their books on a SYSCOHADA chart: the statements place the accounts by the
        # SYSCOHADA numbering
        return super()._fx_companies().filtered(self._ohada_is_ohada)

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self.env.companies.filtered(lambda company: not self._ohada_is_ohada(company))
        syscebnl = left_out.filtered(lambda company: is_syscebnl(self._ohada_chart(company)))
        others = left_out - syscebnl
        if syscebnl:
            notices.append(self.env._(
                "%(companies)s keeps its books on the SYSCEBNL chart of the non-profit entities: its statements "
                "are not supported in this version, the report leaves it out.",
                companies=', '.join(syscebnl.mapped('name'))))
        if others and left_out == self.env.companies:
            notices.append(self.env._(
                "This report follows the SYSCOHADA chart of accounts: %(companies)s does not use it. Choose a "
                "company with a SYSCOHADA chart of accounts in the company switcher.",
                companies=', '.join(others.mapped('name'))))
        elif others:
            notices.append(self.env._(
                "Left out, not on the SYSCOHADA chart of accounts: %(companies)s.",
                companies=', '.join(others.mapped('name'))))
        notices += self._ohada_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _ohada_extra_notices(self, options):
        return []

    @api.model
    def _ohada_unmapped_notice(self, data):
        if not data.get('unmapped'):
            return []
        accounts = self.env['account.account'].browse(data['unmapped'])
        return [self.env._(
            "Accounts out of the SYSCOHADA numbering, placed by their type: %(accounts)s. Map them in Accounting > "
            "Configuration > OHADA > Statement Mapping.",
            accounts=', '.join(self._odr_account_name(account) for account in accounts))]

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

    @api.model
    def _ohada_ref_columns(self):
        return [{'key': 'ref', 'label': self.env._("REF"), 'type': 'char'},
                {'key': 'note', 'label': self.env._("Note"), 'type': 'char'}]

    # ------------------------------------------------------------------
    # Mapping and balances
    # ------------------------------------------------------------------

    @api.model
    def _ohada_mapping(self):
        return OmOhadaMapping(self.env, self._odr_companies())

    @api.model
    def _ohada_mapping_for(self, companies):
        return OmOhadaMapping(self.env, companies)

    @api.model
    def _ohada_balances(self, domain, mapping, flow=False, split=True):
        """[(account, partner id or None, balance)] of the journal items of ``domain``, in the currency of the
        report; the receivables and payables partner by partner when ``split``."""
        self.env.flush_all()
        Account = self.env['account.account']
        rows = []
        by_partner = Account
        sums = self._odr_grouped_sums(domain, ['account_id'], flow)
        accounts = Account.browse([key[0] for key in sums if key[0]])
        for account in accounts:
            if account.account_type == 'off_balance':
                continue
            code = self._odr_account_code(account)
            if split and not mapping.is_earnings(account) and (
                    code.startswith(PARTNER_PREFIXES)
                    or account.account_type in ('asset_receivable', 'liability_payable')):
                by_partner |= account
            else:
                rows.append((account, None, sums[(account.id,)]['balance']))
        if by_partner:
            grouped = self._odr_grouped_sums(
                Domain.AND([domain, [('account_id', 'in', by_partner.ids)]]), ['account_id', 'partner_id'], flow)
            for (account_id, partner_id), values in grouped.items():
                rows.append((Account.browse(account_id), partner_id or False, values['balance']))
        return rows

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    @api.model
    def _ohada_add_part(self, parts, line, key, name, values, domain):
        """Add ``values`` to the part ``key`` of ``line`` (an account, or a group of accounts)."""
        part = parts.setdefault(line, {}).setdefault(key, {'name': name, 'values': {}, 'domains': []})
        for column, amount in values.items():
            part['values'][column] = part['values'].get(column, 0.0) + amount
        part['domains'].append(domain)

    @api.model
    def _ohada_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _ohada_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _ohada_part_domain(self, part):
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
    def _ohada_period_domain(self, options, period):
        """The journal items the options select in ``period`` (up to its end for a balance)."""
        return Domain.AND([self._odr_domain(options), period['domain']])

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        if column_key not in data['column_periods']:
            return False
        return self._ohada_items_action(options, data, line_id, data['column_periods'][column_key])

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._ohada_items_action(options, data, line_id, 0)

    @api.model
    def _ohada_items_action(self, options, data, line_id, index):
        """The journal items behind a line (all its parts) or a part of a line, in the period ``index``."""
        line_key, _sep, part_key = (line_id or '').partition('|')
        line_key = line_key[2:] if line_key.startswith('l-') else line_key
        if index is None or index >= len(data['periods']):
            return False
        period = data['periods'][index]
        parts = period['parts'].get(line_key) or {}
        if part_key:
            part_key = part_key[2:] if part_key.startswith('p-') else part_key
            parts = {part_key: parts[part_key]} if part_key in parts else {}
        if not parts:
            return False
        domain = Domain.OR([self._ohada_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._ohada_period_domain(options, period), domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _ohada_totals(self, rows, values, columns):
        """Fill in ``values`` the totals of ``rows`` (a total may add up totals that come after it)."""
        totals = {row[1]: row[4] for row in rows if row[0] == 'total'}

        def total(key):
            if key in values:
                return values[key]
            if key not in totals:
                return {}
            result = {}
            for column in columns:
                amounts = [amount for amount in (total(item).get(column, False) for item in totals[key])
                           if amount is not False]
                result[column] = sum(amounts) if amounts else False
            values[key] = result
            return result

        for key in totals:
            total(key)
        return values

    @api.model
    def _ohada_tree(self, rows, data, options, notes=None):
        """The nodes of the statement: one per row (heading, line, total), the lines unfolding into their parts,
        each with its REF and note."""
        hide_zero = options.get('hide_zero')
        notes = NOTES if notes is None else notes
        nodes = []
        for row in rows:
            kind, key, label, level = row[:4]
            name = str(label)
            node_id = 'l-%s' % key
            marks = {'ref': key if is_ref(key) else '', 'note': notes.get(key, '')}
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            values = data['values'].get(key) or {}
            if kind == 'total':
                line = self._om_line(node_id, name, {**values, **marks}, level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            children = self._ohada_part_nodes(key, node_id, level, data)
            if hide_zero and not children and self._ohada_is_zero(values):
                continue
            line = self._om_line(node_id, name, {**values, **marks}, level=level, kind='leaf',
                                 has_children=bool(children), count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
        return nodes

    @api.model
    def _ohada_part_nodes(self, key, parent_id, level, data):
        merged = {}
        for index, period in enumerate(data['periods']):
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                for column, amount in self._ohada_part_values(index, key, part).items():
                    entry['values'][column] = entry['values'].get(column, 0.0) + amount
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._ohada_is_zero(entry['values']):
                continue
            node_id = '%s|p-%s' % (parent_id, part_key)
            line = self._om_line(node_id, entry['name'], entry['values'], parent_id=parent_id, level=level + 1,
                                 kind='detail', drill=True)
            nodes.append(self._odr_node(node_id, entry['name'], line))
        return nodes

    @api.model
    def _ohada_part_values(self, index, line_key, part):
        """The values of a part of a line in the period ``index``, under the columns of that period."""
        return {}

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _ohada_layout_note(self):
        return self.env._("Layout of the revised SYSCOHADA (Uniform Act on accounting law and financial reporting), "
                          "normal system.")

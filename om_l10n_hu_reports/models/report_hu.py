from odoo import api, models
from odoo.fields import Domain

from .act_c import LABELS

CHART = 'hu'


class OmL10nHuReport(models.AbstractModel):
    """What the Hungarian statements share: the companies with the Hungarian chart of accounts among those of the
    company switcher, the notice for the others, and the lines of a statement, each unfolding into the accounts it
    takes, each account opening its journal items.

    A statement computes, for each period, {line key: amount} and the parts of each line ({part key: {'name',
    'values', 'domains'}}): the accounts behind the amounts.
    """
    _name = 'om.l10n.hu.report'
    _inherit = 'om.dynamic.report'
    _description = 'Hungarian Statement'

    _report_section = 'hungary'
    _report_rounding = True

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'hungary': self.env._("Hungary")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _hu_is_hungarian(self, company):
        return (company.root_id.chart_template or '') == CHART

    @api.model
    def _fx_companies(self):
        # the accounts are placed by their codes on the Hungarian chart of accounts
        return super()._fx_companies().filtered(self._hu_is_hungarian)

    @api.model
    def _hu_left_out(self):
        return self.env.companies.filtered(lambda company: not self._hu_is_hungarian(company))

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self._hu_left_out()
        if left_out and left_out == self.env.companies:
            notices.append(self.env._(
                "This report follows the Hungarian chart of accounts: %(companies)s does not use it. Choose a company "
                "with the Hungarian chart of accounts in the company switcher.",
                companies=', '.join(left_out.mapped('name'))))
        elif left_out:
            notices.append(self.env._(
                "Left out, not on the Hungarian chart of accounts: %(companies)s.",
                companies=', '.join(left_out.mapped('name'))))
        notices += self._hu_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _hu_extra_notices(self, options):
        return []

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _hu_form_choice(self):
        return {'key': 'form', 'label': self.env._("Report"), 'icon': 'description', 'menu': 'bar',
                'default': 'annual',
                'choices': [['annual', self.env._("Annual report")],
                            ['simplified', self.env._("Simplified annual report")]]}

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                 'help': self.env._("Lines without amount in any column are not shown; headings and totals are "
                                    "always shown.")}]

    @api.model
    def _om_choices(self):
        return [self._hu_form_choice(), self._odr_target_move_choice()]

    @api.model
    def _om_name_label(self, options):
        return self.env._("Item")

    @api.model
    def _hu_label(self, key):
        return str(LABELS[key])

    @api.model
    def _hu_is_earnings(self, account):
        """The income and expense accounts, and the other accounts whose balance starts again at zero every
        fiscal year (the unaffected earnings)."""
        return account.internal_group in ('income', 'expense') or not account.include_initial_balance

    # ------------------------------------------------------------------
    # Balances
    # ------------------------------------------------------------------

    @api.model
    def _hu_balances(self, domain, flow=False):
        """[(account, partner id or None, balance)] of the journal items of ``domain``, in the currency of the
        report; the receivable and payable accounts partner by partner."""
        self.env.flush_all()
        Account = self.env['account.account']
        rows = []
        split = Account
        sums = self._odr_grouped_sums(domain, ['account_id'], flow)
        for account in Account.browse([key[0] for key in sums if key[0]]):
            if account.account_type in ('asset_receivable', 'liability_payable'):
                split |= account
            else:
                rows.append((account, None, sums[(account.id,)]['balance']))
        if split:
            by_partner = self._odr_grouped_sums(
                Domain.AND([domain, [('account_id', 'in', split.ids)]]), ['account_id', 'partner_id'], flow)
            for (account_id, partner_id), values in by_partner.items():
                rows.append((Account.browse(account_id), partner_id or False, values['balance']))
        return rows

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    @api.model
    def _hu_add_part(self, parts, line, key, name, value, domain):
        """Add ``value`` to the part ``key`` of ``line`` (an account, of one partner or not)."""
        part = parts.setdefault(line, {}).setdefault(key, {'name': name, 'value': 0.0, 'domains': []})
        part['value'] += value
        part['domains'].append(domain)

    @api.model
    def _hu_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _hu_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _hu_part_domain(self, part):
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
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        index = data['column_periods'].get(column_key, 0)
        return self._hu_items_action(options, data, line_id, index)

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._hu_items_action(options, data, line_id, 0)

    @api.model
    def _hu_items_action(self, options, data, line_id, index):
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
        domain = Domain.OR([self._hu_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._odr_domain(options), period['domain'], domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _hu_tree(self, rows, data, options):
        """The nodes of the statement: one per row; the lines unfold into their accounts.

        ``rows``: [(kind, key, level)] with kind 'title', 'group', 'line', 'memo' (an "of which" line) or 'total';
        ``data['values']``: {key: {column: amount}};
        ``data['periods'][i]['parts']`` the accounts of the lines, period by period.
        """
        hide_zero = options.get('hide_zero')
        columns = data['columns']
        nodes = []
        for kind, key, level in rows:
            name = data['names'][key]
            node_id = 'l-%s' % key
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            values = data['values'].get(key) or {}
            if kind in ('group', 'total'):
                if kind == 'group' and hide_zero and self._hu_is_zero(values):
                    continue
                line = self._om_line(node_id, name, values, level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            children = self._hu_part_nodes(key, node_id, level, data, columns)
            if (hide_zero or kind == 'memo') and not children and self._hu_is_zero(values):
                continue
            line = self._om_line(node_id, name, values, level=level, kind='leaf', has_children=bool(children),
                                 count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
        return nodes

    @api.model
    def _hu_part_nodes(self, key, parent_id, level, data, columns):
        merged = {}
        for index, period in enumerate(data['periods']):
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'][columns[index]] = entry['values'].get(columns[index], 0.0) + part['value']
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._hu_is_zero(entry['values']):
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
    def _hu_unknown_notice(self, data):
        if not data['unknown']:
            return []
        accounts = self.env['account.account'].browse(data['unknown'])
        return [self.env._(
            "Accounts whose code is not on the Hungarian chart of accounts, placed by their type: %(accounts)s.",
            accounts=', '.join(self._odr_account_name(account) for account in accounts))]

from odoo import api, models
from odoo.fields import Domain

from .pcg import FRENCH_CHARTS


class OmL10nFrReport(models.AbstractModel):
    """What the French statements share: the companies with a French chart of accounts among those of the
    company switcher, the notice for the others, and the lines of a statement, each unfolding into the accounts
    it takes, each account opening its journal items.

    A statement computes, for each period, {line key: {column: amount}} and the parts of each line
    ({part key: {'name', 'values', 'domain'}}): the accounts, or a group of accounts, behind the amounts.
    """
    _name = 'om.l10n.fr.report'
    _inherit = 'om.dynamic.report'
    _description = 'French Statement'

    _report_section = 'france'
    _report_rounding = True

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'france': self.env._("France")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _fr_is_french(self, company):
        return (company.root_id.chart_template or '') in FRENCH_CHARTS

    @api.model
    def _fx_companies(self):
        # only the companies keeping their books on the French chart of accounts: the statements place the
        # accounts by the prefix of their code
        return super()._fx_companies().filtered(self._fr_is_french)

    @api.model
    def _fr_left_out(self):
        """The companies of the switcher the report leaves out: not on a French chart of accounts."""
        return self.env.companies.filtered(lambda company: not self._fr_is_french(company))

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self._fr_left_out()
        if left_out and left_out == self.env.companies:
            notices.append(self.env._(
                "This report follows the French chart of accounts (Plan Comptable Général): %(companies)s "
                "does not use it. Choose a company with a French chart of accounts in the company switcher.",
                companies=', '.join(left_out.mapped('name'))))
        elif left_out:
            notices.append(self.env._(
                "Left out, not on the French chart of accounts: %(companies)s.",
                companies=', '.join(left_out.mapped('name'))))
        notices += self._fr_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _fr_extra_notices(self, options):
        return []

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
    def _fr_balances(self, domain, partner_prefixes=(), flow=False):
        """[(account, partner id or None, balance)] of the journal items of ``domain``, in the currency of the
        report; the accounts whose code starts with one of ``partner_prefixes`` partner by partner."""
        self.env.flush_all()
        Account = self.env['account.account']
        rows = []
        split = Account
        sums = self._odr_grouped_sums(domain, ['account_id'], flow)
        accounts = Account.browse([key[0] for key in sums if key[0]])
        for account in accounts:
            if partner_prefixes and self._odr_account_code(account).startswith(partner_prefixes):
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
    def _fr_is_earnings(self, account):
        """The income and expense accounts (classes 6 and 7), and the other accounts whose balance starts again
        at zero every fiscal year (the unaffected earnings)."""
        return self._odr_account_code(account)[:1] in ('6', '7') or not account.include_initial_balance

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    @api.model
    def _fr_add_part(self, parts, line, key, name, values, domain):
        """Add ``values`` to the part ``key`` of ``line`` (an account, or a group of accounts)."""
        part = parts.setdefault(line, {}).setdefault(key, {'name': name, 'values': {}, 'domains': []})
        for column, amount in values.items():
            part['values'][column] = part['values'].get(column, 0.0) + amount
        part['domains'].append(domain)

    @api.model
    def _fr_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _fr_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _fr_part_domain(self, part):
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
    def _fr_period_domain(self, options, period):
        """The journal items the options select up to the end of ``period`` (from its start for a flow)."""
        return Domain.AND([self._odr_domain(options), period['domain']])

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        index = data['column_periods'].get(column_key, 0)
        return self._fr_items_action(options, data, line_id, index)

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._fr_items_action(options, data, line_id, 0)

    @api.model
    def _fr_items_action(self, options, data, line_id, index):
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
        domain = Domain.OR([self._fr_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._fr_period_domain(options, period), domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _fr_tree(self, rows, data, options, columns):
        """The nodes of the statement: one per row (heading, line, total), the lines unfolding into their parts.

        ``rows``: [(kind, key, label, level, ...)]; ``data['values']``: {key: {column: amount}} for the lines
        and the totals; ``data['periods'][i]['parts']`` the parts of the lines, period by period, their values
        under the columns of that period.
        """
        hide_zero = options.get('hide_zero')
        nodes = []
        for row in rows:
            kind, key, label, level = row[:4]
            name = str(label)
            node_id = 'l-%s' % key
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            values = data['values'].get(key) or {}
            if kind == 'total':
                line = self._om_line(node_id, name, values, level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            children = self._fr_part_nodes(key, node_id, level, data, columns)
            if hide_zero and not children and self._fr_is_zero(values):
                continue
            line = self._om_line(node_id, name, values, level=level, kind='leaf', has_children=bool(children),
                                 count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
        return nodes

    @api.model
    def _fr_part_nodes(self, key, parent_id, level, data, columns):
        merged = {}
        for index, period in enumerate(data['periods']):
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'].update(self._fr_part_values(index, key, part))
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._fr_is_zero(entry['values']):
                continue
            node_id = '%s|p-%s' % (parent_id, part_key)
            line = self._om_line(node_id, entry['name'], entry['values'], parent_id=parent_id, level=level + 1,
                                 kind='detail', drill=True)
            nodes.append(self._odr_node(node_id, entry['name'], line))
        return nodes

    @api.model
    def _fr_part_values(self, index, line_key, part):
        """The values of a part of a line in the period ``index``, under the columns of that period."""
        return {}

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

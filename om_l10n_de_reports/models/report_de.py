import bisect

from odoo import api, models
from odoo.fields import Domain

from .hgb import ASSET_TAG, GERMAN_CHARTS, LABELS, LIABILITY_TAG, PL_TAG, PL_TYPE_ITEMS, SIZES, TYPE_ITEMS


class OmL10nDeReport(models.AbstractModel):
    """What the German statements share: the companies with a German chart of accounts (SKR03, SKR04) among
    those of the company switcher, the notice for the others, the HGB account tags of the German localization
    that place every account on its item, and the lines of a statement, each unfolding into the accounts it
    takes, each account opening its journal items.

    A statement computes, for each period, {line key: amount} and the parts of each line ({part key: {'name',
    'values', 'domains'}}): the accounts behind the amounts.
    """
    _name = 'om.l10n.de.report'
    _inherit = 'om.dynamic.report'
    _description = 'German Statement'

    _report_section = 'germany'
    _report_rounding = True

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'germany': self.env._("Germany")}

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _de_is_german(self, company):
        return (company.root_id.chart_template or '') in GERMAN_CHARTS

    @api.model
    def _fx_companies(self):
        # only the companies keeping their books on a German chart of accounts: the accounts are placed by the
        # HGB tags of that chart
        return super()._fx_companies().filtered(self._de_is_german)

    @api.model
    def _de_left_out(self):
        return self.env.companies.filtered(lambda company: not self._de_is_german(company))

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self._de_left_out()
        if left_out and left_out == self.env.companies:
            notices.append(self.env._(
                "This report follows the German charts of accounts (SKR03, SKR04): %(companies)s does not use "
                "them. Choose a company with a German chart of accounts in the company switcher.",
                companies=', '.join(left_out.mapped('name'))))
        elif left_out:
            notices.append(self.env._(
                "Left out, not on a German chart of accounts: %(companies)s.",
                companies=', '.join(left_out.mapped('name'))))
        notices += self._de_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _de_extra_notices(self, options):
        return []

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _de_size_choice(self):
        labels = dict(self.env['res.company']._fields['om_de_company_size']._description_selection(self.env))
        return {'key': 'size', 'label': self.env._("Size of company"), 'icon': 'domain', 'menu': 'bar',
                'default': self.env.company.om_de_company_size or 'large',
                'choices': [[size, labels[size]] for size in SIZES]}

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                 'help': self.env._("Lines without amount in any column are not shown; headings and totals are "
                                    "always shown.")}]

    @api.model
    def _om_choices(self):
        return [self._de_size_choice(), self._odr_target_move_choice()]

    @api.model
    def _om_name_label(self, options):
        return self.env._("Item")

    @api.model
    def _de_label(self, key):
        return str(LABELS[key])

    # ------------------------------------------------------------------
    # The HGB tags of the German localization
    # ------------------------------------------------------------------

    @api.model
    def _de_tags(self):
        """{tag id: ('bs', item) or ('pl', item)}: the balance sheet and income statement tags of l10n_de."""
        tags = {}
        for data in self.env['ir.model.data'].sudo().search_fetch(
                [('module', '=', 'l10n_de'), ('model', '=', 'account.account.tag')], ['name', 'res_id']):
            if data.name.startswith(ASSET_TAG):
                tags[data.res_id] = ('bs', data.name[len(ASSET_TAG):])
            elif data.name.startswith(LIABILITY_TAG):
                tags[data.res_id] = ('bs', 'P_' + data.name[len(LIABILITY_TAG):])
            elif data.name.startswith(PL_TAG):
                tags[data.res_id] = ('pl', data.name[len(PL_TAG):])
        return tags

    @api.model
    def _de_account_tag(self, account, kind, tags):
        """The item of ``account`` by its HGB tag of the given kind ('bs' or 'pl'), or False."""
        for tag_id in account.tag_ids.ids:
            found = tags.get(tag_id)
            if found and found[0] == kind:
                return found[1]
        return False

    @api.model
    def _de_neighbours(self, accounts, tags):
        """[(code, item)] sorted by code, of the accounts of the companies of the report that carry a balance
        sheet tag: an account without a tag takes the item of the account with the closest lower code."""
        bs_tags = [tag_id for tag_id, (kind, _item) in tags.items() if kind == 'bs']
        tagged = self.env['account.account'].search([
            ('company_ids', 'in', self._odr_company_ids()), ('tag_ids', 'in', bs_tags)])
        return sorted((self._odr_account_code(account), self._de_account_tag(account, 'bs', tags))
                      for account in tagged | accounts if self._de_account_tag(account, 'bs', tags))

    @api.model
    def _de_balance_item(self, account, tags, neighbours):
        """(item, known) of a balance sheet account: its HGB tag, else the tag of the account with the closest
        lower code, else its type; ``known`` False when the account has no tag of its own."""
        item = self._de_account_tag(account, 'bs', tags)
        if item:
            return item, True
        code = self._odr_account_code(account)
        index = bisect.bisect_left(neighbours, (code, '')) - 1
        if code and index >= 0:
            return neighbours[index][1], False
        if account.account_type.startswith('liability'):
            return TYPE_ITEMS.get(account.account_type, 'P_C_8'), False
        return TYPE_ITEMS.get(account.account_type, 'B_II_4'), False

    @api.model
    def _de_income_item(self, account, tags):
        """(item, known) of an income or expense account: its HGB tag, else its type."""
        item = self._de_account_tag(account, 'pl', tags)
        if item:
            return item, True
        return PL_TYPE_ITEMS.get(account.account_type) or (
            '04' if account.internal_group == 'income' else '08_7'), False

    @api.model
    def _de_is_earnings(self, account):
        """The income and expense accounts, and the other accounts whose balance starts again at zero every
        fiscal year (the unaffected earnings)."""
        return account.internal_group in ('income', 'expense') or not account.include_initial_balance

    # ------------------------------------------------------------------
    # Balances
    # ------------------------------------------------------------------

    @api.model
    def _de_balances(self, domain, flow=False):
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
    def _de_add_part(self, parts, line, key, name, value, domain):
        """Add ``value`` to the part ``key`` of ``line`` (an account, of one partner or not)."""
        part = parts.setdefault(line, {}).setdefault(key, {'name': name, 'value': 0.0, 'domains': []})
        part['value'] += value
        part['domains'].append(domain)

    @api.model
    def _de_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _de_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _de_part_domain(self, part):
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
        return self._de_items_action(options, data, line_id, index)

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._de_items_action(options, data, line_id, 0)

    @api.model
    def _de_items_action(self, options, data, line_id, index):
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
        domain = Domain.OR([self._de_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._odr_domain(options), period['domain'], domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _de_tree(self, rows, data, options):
        """The nodes of the statement: one per row; the lines unfold into their accounts.

        ``rows``: [(kind, key, level)] with kind 'title', 'group', 'line' or 'total'; ``data['values']``: {key:
        {column: amount}}; ``data['periods'][i]['parts']`` the accounts of the lines, period by period.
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
                if kind == 'group' and hide_zero and self._de_is_zero(values):
                    continue
                line = self._om_line(node_id, name, values, level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                continue
            children = self._de_part_nodes(key, node_id, level, data, columns)
            if hide_zero and not children and self._de_is_zero(values):
                continue
            line = self._om_line(node_id, name, values, level=level, kind='leaf', has_children=bool(children),
                                 count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
        return nodes

    @api.model
    def _de_part_nodes(self, key, parent_id, level, data, columns):
        merged = {}
        for index, period in enumerate(data['periods']):
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'][columns[index]] = entry['values'].get(columns[index], 0.0) + part['value']
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._de_is_zero(entry['values']):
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
    def _de_unknown_notice(self, data):
        if not data['unknown']:
            return []
        accounts = self.env['account.account'].browse(data['unknown'])
        return [self.env._(
            "Accounts without an HGB tag of the German localization, placed by the account with the closest lower "
            "code or by their type: %(accounts)s. Add the right tag to these accounts to place them yourself.",
            accounts=', '.join(self._odr_account_name(account) for account in accounts))]

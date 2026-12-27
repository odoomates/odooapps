from odoo import api, models
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate, code_translations

from .ifrs import IfrsLayout
from .mapping import IfrsMapping

_lt = LazyTranslate(__name__)

# the units the amounts can be printed in: (key, divisor, decimals)
AMOUNT_UNITS = (
    ('decimals', 1, 2),
    ('units', 1, 0),
    ('thousands', 1000, 0),
    ('millions', 1000000, 2),
)


class OmIfrsReport(models.AbstractModel):
    """What the IFRS statements share: the layout of the companies (generic, or the one a country module registers
    for its chart of accounts), the companies of the company switcher that share it, the mapping of the accounts to
    the IFRS lines, the unit of the amounts, the labels in one or two languages, and the lines of a statement each
    unfolding into the accounts it takes, each account opening its journal items.

    A statement computes, for each period, {line key: {column: amount}} and the parts of each line
    ({part key: {'name', 'amount', 'domains'}}): the accounts behind the amounts.

    A country module registers its layout (a subclass of ``ifrs.IfrsLayout``) by extending ``_ifrs_layouts``.
    """
    _name = 'om.ifrs.report'
    _inherit = 'om.dynamic.report'
    _description = 'IFRS Financial Statement'

    _report_section = 'ifrs'
    # the unit of the amounts is a setting of the company, printed in the title of the statements
    _report_rounding = False
    # the adjustments booked in a ledger of their own (the IFRS ledger) are part of the statements
    _odr_ledger = 'all'

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'ifrs': self.env._("IFRS Statements")}

    # ------------------------------------------------------------------
    # Layouts
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_layouts(self):
        """The layouts of the country modules (subclasses of ``IfrsLayout``), each used for the companies on one of
        its ``CHARTS`` or with one of its ``COUNTRIES`` as fiscal country. Extended by the country modules."""
        return []

    @api.model
    def _ifrs_all_layouts(self):
        return [IfrsLayout, *self._ifrs_layouts()]

    @api.model
    def _ifrs_layout_of(self, company):
        """The layout of ``company``: the one of its chart of accounts, else of its fiscal country, else the
        generic layout. The layouts registered last win."""
        root = company.root_id
        layouts = list(reversed(self._ifrs_layouts()))
        chart = root.chart_template or ''
        for layout in layouts:
            if chart and chart in layout.CHARTS:
                return layout
        country = (root.account_fiscal_country_id.code or '').lower()
        for layout in layouts:
            if country and country in layout.COUNTRIES:
                return layout
        return IfrsLayout

    @api.model
    def _ifrs_layout(self):
        """The layout of the statements: the one of the active company."""
        return self._ifrs_layout_of(self.env.company)

    @api.model
    def _ifrs_mapping_of(self, company):
        return IfrsMapping(self.env, company, self._ifrs_layout_of(company))

    @api.model
    def _ifrs_mapping(self):
        return IfrsMapping(self.env, self._odr_companies(), self._ifrs_layout())

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_same_layout(self, company):
        return self._ifrs_layout_of(company).key == self._ifrs_layout().key

    @api.model
    def _fx_companies(self):
        # only the companies whose accounts the layout of the active company places
        return super()._fx_companies().filtered(self._ifrs_same_layout)

    @api.model
    def _ifrs_left_out(self):
        return self.env.companies.filtered(lambda company: not self._ifrs_same_layout(company))

    @api.model
    def _om_notice(self, options):
        notices = []
        left_out = self._ifrs_left_out()
        if left_out:
            notices.append(self.env._(
                "Left out, companies whose chart of accounts these statements do not follow: %(companies)s. Show "
                "them with one of those companies active.", companies=', '.join(left_out.mapped('name'))))
        notices += self._ifrs_extra_notices(options)
        return ' '.join(notices)

    @api.model
    def _ifrs_extra_notices(self, options):
        return []

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_unit_labels(self):
        """{unit: label} of the choice of the unit of the amounts; a country module may name its currency."""
        return {
            'decimals': self.env._("With decimals"),
            'units': self.env._("In units"),
            'thousands': self.env._("In thousands"),
            'millions': self.env._("In millions"),
        }

    @api.model
    def _ifrs_unit_choice(self):
        labels = self._ifrs_unit_labels()
        return {'key': 'amount_unit', 'label': self.env._("Amounts"), 'icon': 'payments', 'menu': 'bar',
                'default': self.env.company.om_amount_unit if self.env.company.om_amount_unit in labels
                else 'decimals',
                'choices': [[key, label] for key, label in labels.items()]}

    @api.model
    def _ifrs_labels_choice(self):
        second = self._ifrs_second_lang()
        if not second:
            return None
        language = self.env['res.lang']._lang_get(second)
        return {'key': 'labels', 'label': self.env._("Labels"), 'icon': 'translate', 'menu': 'bar',
                'default': self.env.company.om_ifrs_labels or 'user',
                'choices': [['user', self.env._("Language of the user")],
                            ['bilingual', self.env._("English and %(language)s",
                                                     language=language.name if language else second)]]}

    @api.model
    def _om_toggles(self):
        return [{'key': 'hide_zero', 'label': self.env._("Hide empty lines"), 'default': True,
                 'help': self.env._("Lines without amount in any column are not shown; headings and totals are "
                                    "always shown.")}]

    @api.model
    def _om_choices(self):
        return [choice for choice in (self._ifrs_unit_choice(), self._ifrs_labels_choice(),
                                      self._odr_target_move_choice()) if choice]

    @api.model
    def _om_name_label(self, options):
        if (options or {}).get('labels') == 'bilingual':
            return self._ifrs_label(options, _lt("Description"))
        return ''

    # ------------------------------------------------------------------
    # Labels: in the language of the user, or in English and a second language side by side
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_second_lang(self):
        """The second language of the statements printed in two languages: the one of the layout, else the
        language of the active company when it is not English; False when there is none."""
        layout = self._ifrs_layout()
        lang = getattr(layout, 'SECOND_LANGUAGE', None) or self.env.company.partner_id.lang
        if not lang or lang.startswith('en'):
            return False
        return lang

    @api.model
    def _ifrs_translate(self, english, lang, module=None):
        """``english`` in ``lang``: the wording of the layout, else the translation of the module of the label
        (``module``) or of the modules of the statements; ``english`` itself when there is none."""
        layout = self._ifrs_layout()
        for language in (lang, lang.split('_')[0]):
            text = (layout.TRANSLATIONS.get(language) or {}).get(english)
            if text:
                return text
        for module in ([module] if module else []) + self._ifrs_label_modules():
            text = code_translations.get_python_translations(module, lang).get(english)
            if text:
                return text
        return english

    @api.model
    def _ifrs_label_modules(self):
        """The modules whose translations give the labels in the second language."""
        return ['om_account_ifrs']

    @api.model
    def _ifrs_label(self, options, label, source=None):
        """A label in the language of the user, or in English and the second language side by side. ``label`` is
        a lazy translation (its source is the English) or a string with ``source`` its English."""
        if (options or {}).get('labels') != 'bilingual':
            return str(label)
        english = source or getattr(label, '_source', None) or str(label)
        second = self._ifrs_second_lang()
        other = self._ifrs_translate(english, second, getattr(label, '_module', None)) if second else english
        return english if other == english else '%s / %s' % (english, other)

    @api.model
    def _ifrs_title_source(self):
        """The English title of the statement."""
        return self.with_context(lang='en_US')._om_report_title()

    @api.model
    def _ifrs_subtitle(self, options, text):
        """The subtitle ``text``, after the title of the statement in the second language when the labels are in
        two languages."""
        if (options or {}).get('labels') != 'bilingual' or not self._ifrs_second_lang():
            return text
        english = self._ifrs_title_source()
        other = self._ifrs_translate(english, self._ifrs_second_lang())
        return text if other == english else '%s. %s' % (other, text)

    # ------------------------------------------------------------------
    # Units
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_amount_units(self):
        """(key, divisor, decimals) of the units; a country module may add its own (lakhs, crores)."""
        return AMOUNT_UNITS

    @api.model
    def _ifrs_unit(self, options):
        """(divisor, decimals) of the unit of the amounts."""
        unit = options.get('amount_unit') or 'decimals'
        return next(((divisor, digits) for key, divisor, digits in self._ifrs_amount_units() if key == unit), (1, 2))

    @api.model
    def _ifrs_scale(self, options, values):
        """The amounts of ``values`` in the unit of the report, rounded to its decimals."""
        divisor, digits = self._ifrs_unit(options)
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return values
        return {key: round(value / divisor, digits) if isinstance(value, float) else value
                for key, value in values.items()}

    @api.model
    def _ifrs_amount_column(self, options, key, label, **extra):
        """A column of amounts in the unit of the report: monetary with decimals, else a number."""
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return {'key': key, 'label': label, 'type': 'monetary', 'drill': True, **extra}
        return {'key': key, 'label': label, 'type': 'float', 'digits': self._ifrs_unit(options)[1], 'drill': True,
                **extra}

    @api.model
    def _ifrs_unit_label(self, options):
        labels = {
            'decimals': self.env._("Amounts in %(currency)s"),
            'units': self.env._("Amounts in %(currency)s, rounded to the unit"),
            'thousands': self.env._("Amounts in %(currency)s thousands"),
            'millions': self.env._("Amounts in %(currency)s millions"),
        }
        unit = options.get('amount_unit') or 'decimals'
        label = labels.get(unit) or self.env._("Amounts in %(currency)s (%(unit)s)", unit=unit)
        return label % {'currency': self._om_currency().name, 'unit': unit}

    @api.model
    def _ifrs_rounding_note(self, options):
        if (options.get('amount_unit') or 'decimals') == 'decimals':
            return self._ifrs_unit_label(options) + '.'
        return self.env._(
            "%(unit)s. Each figure is rounded on its own from the exact amount: a total may differ from the sum of "
            "the rounded figures above it.", unit=self._ifrs_unit_label(options))

    @api.model
    def _ifrs_standard_label(self):
        """The financial reporting framework of the company, printed in the title of the statements."""
        layout = self._ifrs_layout()
        framework = self.env.company.om_ifrs_framework or 'ifrs'
        labels = getattr(layout, 'FRAMEWORK_LABELS', None) or {}
        if framework in labels:
            return str(labels[framework])
        if framework == 'ifrs_sme':
            return self.env._("IFRS for SMEs")
        return self.env._("IFRS")

    # ------------------------------------------------------------------
    # Balances
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_is_earnings(self, account):
        """The accounts whose balance starts again at zero every fiscal year: income, expenses and the
        unaffected earnings."""
        return not account.include_initial_balance

    @api.model
    def _ifrs_partner_split(self, account, rule, layout):
        """Whether the balances of ``account`` are read partner by partner: the receivables and payables, a
        customer in credit being an advance received, a vendor in debit an advance paid."""
        if account.account_type in ('asset_receivable', 'liability_payable'):
            return True
        return not isinstance(rule, tuple) and rule in layout.TRADE_CATEGORIES

    @api.model
    def _ifrs_balances(self, domain, mapping, flow=False):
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
            if not self._ifrs_is_earnings(account) and self._ifrs_partner_split(account, rule, mapping.layout):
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
    def _ifrs_add_part(self, parts, category, key, name, balance, domain):
        """Add ``balance`` to the part ``key`` of ``category``."""
        part = parts.setdefault(category, {}).setdefault(key, {'name': name, 'balance': 0.0, 'domains': []})
        part['balance'] += balance
        part['domains'].append(domain)

    @api.model
    def _ifrs_account_part(self, account, partner_id):
        """(part key, domain) of the journal items of ``account``, of one partner when given."""
        if partner_id is None:
            return 'acc-%s' % account.id, [('account_id', '=', account.id)]
        return 'acc-%s' % account.id, [('account_id', '=', account.id), ('partner_id', '=', partner_id)]

    @api.model
    def _ifrs_bs_balances(self, options, date_to, fiscal_start, mapping, with_earnings=True):
        """({category: balance}, {category: {part key: part}}, [unmapped accounts]) of the statement of financial
        position at ``date_to``; balances as debit - credit, in the currency of the report (at the closing rate of
        that date). The income and expenses are in the equity unless ``with_earnings`` is False: those of the
        fiscal year starting on ``fiscal_start`` as the profit for the year and the earlier ones as earnings
        brought forward, both in the retained earnings; the other comprehensive income of all years in the other
        reserves."""
        layout = mapping.layout
        date_to = str(date_to)
        fiscal_start = str(fiscal_start)
        report = self._om_prepare({**options, 'date_from': False, 'date_to': date_to})
        base = report._odr_domain(options) + [('date', '<=', date_to)]
        rows = report._ifrs_balances(base, mapping)
        balances = {}
        parts = {}
        unmapped = []
        earnings = self.env['account.account']
        for account, partner_id, balance in rows:
            if report._ifrs_is_earnings(account):
                earnings |= account
                continue
            if report._om_currency().is_zero(balance):
                continue
            rule, source = mapping.rule(account, report._odr_account_code(account))
            if source == 'type':
                unmapped.append(account)
            category = layout.category_side(rule, balance)
            balances[category] = balances.get(category, 0.0) + balance
            key, domain = report._ifrs_account_part(account, partner_id)
            report._ifrs_add_part(parts, category, key, report._odr_account_name(account), balance, domain)
        if earnings and with_earnings:
            unaffected = earnings.filtered(lambda account: account.account_type == 'equity_unaffected')
            oci = earnings.filtered(lambda account: layout.OCI_RESERVE and account not in unaffected and mapping.rule(
                account, report._odr_account_code(account))[0] in layout.OCI_CATEGORIES)
            pl_accounts = earnings - unaffected - oci
            current = sum(balance for _a, _p, balance in report._ifrs_balances(
                base + [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)], mapping))
            total = sum(balance for _a, _p, balance in report._ifrs_balances(
                base + [('account_id', 'in', (pl_accounts | unaffected).ids)], mapping))
            oci_total = sum(balance for _a, _p, balance in report._ifrs_balances(
                base + [('account_id', 'in', oci.ids)], mapping)) if oci else 0.0
            for category, key, label_key, balance, domain in (
                    (layout.EARNINGS_CATEGORY, 'earnings-current', 'part_profit', current,
                     [('account_id', 'in', pl_accounts.ids), ('date', '>=', fiscal_start)]),
                    (layout.EARNINGS_CATEGORY, 'earnings-previous', 'part_brought_forward', total - current,
                     ['|', ('account_id', 'in', unaffected.ids),
                      '&', ('account_id', 'in', pl_accounts.ids), ('date', '<', fiscal_start)]),
                    (layout.OCI_RESERVE, 'earnings-oci', 'part_oci', oci_total, [('account_id', 'in', oci.ids)])):
                if not category or report._om_currency().is_zero(balance):
                    continue
                name = report._ifrs_label(options, layout.LABELS[label_key])
                balances[category] = balances.get(category, 0.0) + balance
                report._ifrs_add_part(parts, category, key, name, balance, domain)
        return balances, parts, unmapped

    @api.model
    def _ifrs_pl_balances(self, options, date_from, date_to, mapping):
        """({category: balance}, {category: {part key: part}}, [unmapped accounts]) of the income and expenses
        from ``date_from`` to ``date_to``, debit - credit, in the currency of the report (month by month at the
        average rate). The expenses split by function are also under 'fn_<function>'."""
        layout = mapping.layout
        date_from, date_to = str(date_from), str(date_to)
        report = self._om_prepare({**options, 'date_from': date_from, 'date_to': date_to})
        domain = report._odr_domain(options, date_from=date_from, date_to=date_to)
        balances = {}
        parts = {}
        unmapped = []
        for account, _partner, balance in report._ifrs_balances(domain, mapping, flow=True):
            if not report._ifrs_is_earnings(account) or account.account_type == 'equity_unaffected':
                continue
            code = report._odr_account_code(account)
            rule, source = mapping.rule(account, code)
            if source == 'type':
                unmapped.append(account)
            category = layout.category_side(rule, balance)
            key, part_domain = report._ifrs_account_part(account, None)
            name = report._odr_account_name(account)
            targets = [category]
            function = mapping.function(account, code, category)
            if function:
                targets.append('fn_%s' % function)
            for target in targets:
                balances[target] = balances.get(target, 0.0) + balance
                report._ifrs_add_part(parts, target, key, name, balance, part_domain)
        return balances, parts, unmapped

    @api.model
    def _ifrs_line_parts(self, parts, categories, sign):
        """The parts of a line made of ``categories``: {part key: {'name', 'amount', 'domains'}}, the amounts
        with the sign of the line."""
        merged = {}
        for category in categories:
            for key, part in (parts.get(category) or {}).items():
                entry = merged.setdefault(key, {'name': part['name'], 'amount': 0.0, 'domains': []})
                entry['amount'] += sign * part['balance']
                entry['domains'] += part['domains']
        return merged

    @api.model
    def _ifrs_total(self, values, members, columns):
        """{column: amount} of a total: its members are keys (added) or (sign, key)."""
        result = {}
        for column in columns:
            amount = 0.0
            for member in members:
                sign, key = member if isinstance(member, tuple) else (1, member)
                amount += sign * values[key][column]
            result[column] = amount + 0.0
        return result

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    @api.model
    def _ifrs_is_zero(self, values):
        currency = self._om_currency()
        return all(currency.is_zero(value or 0.0) for value in values.values() if isinstance(value, float))

    @api.model
    def _ifrs_part_domain(self, part):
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
    def _ifrs_period_domain(self, options, period):
        return Domain.AND([self._odr_domain(options), period['domain']])

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        data = self._om_compute_cached(options)
        if column_key not in data['column_periods']:
            return False
        return self._ifrs_items_action(options, data, line_id, data['column_periods'][column_key])

    @api.model
    def _om_line_action(self, options, line_id):
        data = self._om_compute_cached(options)
        return self._ifrs_items_action(options, data, line_id, 0)

    @api.model
    def _ifrs_items_action(self, options, data, line_id, index):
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
        domain = Domain.OR([self._ifrs_part_domain(part) for part in parts.values()])
        domain = Domain.AND([self._ifrs_period_domain(options, period), domain])
        return self._odr_journal_items_action(list(domain), data['names'].get(line_key, ''))

    @api.model
    def _ifrs_tree(self, rows, data, options):
        """The nodes of the statement: one per row (heading, line, total), the lines unfolding into their parts.
        ``data['values']``: {key: {column: amount}}; ``data['periods'][i]['parts']`` the parts of the lines,
        period by period; ``data['columns']`` the column of each period."""
        layout = self._ifrs_layout()
        hide_zero = options.get('hide_zero')
        nodes = []
        kinds = []
        for row in rows:
            kind, key, _label, level = row[:4]
            name = self._ifrs_label(options, layout.label(row))
            node_id = 'l-%s' % key
            if kind == 'title':
                line = self._om_line(node_id, name, {}, level=level, kind='section')
                nodes.append(self._odr_node(node_id, name, line))
                kinds.append((kind, level))
                continue
            values = data['values'].get(key) or {}
            if kind == 'total':
                line = self._om_line(node_id, name, self._ifrs_scale(options, values), level=level, kind='group')
                nodes.append(self._odr_node(node_id, name, line))
                kinds.append((kind, level))
                continue
            children = self._ifrs_part_nodes(key, node_id, level, data, options)
            if hide_zero and not children and self._ifrs_is_zero(values):
                continue
            line = self._om_line(node_id, name, self._ifrs_scale(options, values), level=level, kind='leaf',
                                 has_children=bool(children), count=len(children), drill=bool(children))
            nodes.append(self._odr_node(node_id, name, line, children))
            kinds.append((kind, level))
        if hide_zero:
            nodes = [node for index, node in enumerate(nodes) if self._ifrs_heading_filled(kinds, index)]
        return nodes

    @api.model
    def _ifrs_heading_filled(self, kinds, index):
        """Whether the row at ``index`` is not a heading, or a heading with a line under it before the next row of
        its level or above (for a heading followed by headings of its own level, up to the next row above it)."""
        kind, level = kinds[index]
        if kind != 'title':
            return True
        following = kinds[index + 1:]
        umbrella = bool(following) and following[0] == ('title', level)
        for next_kind, next_level in following:
            if next_level < level or (next_level == level and not umbrella):
                return False
            if next_kind == 'line':
                return True
        return False

    @api.model
    def _ifrs_part_nodes(self, key, parent_id, level, data, options):
        merged = {}
        for index, period in enumerate(data['periods']):
            column = data['columns'][index]
            for part_key, part in (period['parts'].get(key) or {}).items():
                entry = merged.setdefault(part_key, {'name': part['name'], 'values': {}})
                entry['values'][column] = entry['values'].get(column, 0.0) + part['amount']
        nodes = []
        for part_key, entry in sorted(merged.items(), key=lambda item: item[1]['name']):
            if self._ifrs_is_zero(entry['values']):
                continue
            node_id = '%s|p-%s' % (parent_id, part_key)
            line = self._om_line(node_id, entry['name'], self._ifrs_scale(options, entry['values']),
                                 parent_id=parent_id, level=level + 1, kind='detail', drill=True)
            nodes.append(self._odr_node(node_id, entry['name'], line))
        return nodes

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _ifrs_unmapped_notice(self, data):
        if not data.get('unmapped'):
            return []
        accounts = self.env['account.account'].browse(data['unmapped'])
        return [self.env._(
            "Accounts not mapped to the IFRS statements, placed by their type: %(accounts)s. Map them in "
            "Accounting > Configuration > IFRS Statement Mapping.",
            accounts=', '.join(self._odr_account_name(account) for account in accounts))]

    # ------------------------------------------------------------------
    # Figures for the returns of the country modules
    # ------------------------------------------------------------------

    @api.model
    def _om_ifrs_figures(self, company, date_from, date_to):
        """The figures of ``company`` (and its branches) a return starts from (zakat, corporate tax), in the
        company currency:

        - 'balances': {category: debit - credit} of the statement of financial position at ``date_to``, the income
          and expenses left out; 'parts': the accounts behind them ({category: {part key: part}});
        - 'brought_forward': debit - credit of the income and expenses before ``date_from`` (and the unaffected
          earnings);
        - 'pl': {category: debit - credit} of the income and expenses from ``date_from`` to ``date_to``,
          'pl_parts' the accounts behind them;
        - 'profit_before_tax': the profit before the TAX_CATEGORIES of the layout (a profit is positive), the OCI
          left out; 'net_profit': the profit after them;
        - 'unmapped': the accounts only their type places.
        """
        companies = self.env['res.company'].search([('id', 'child_of', company.id)])
        report = self.with_context(allowed_company_ids=companies.ids).with_company(company)
        options = report._om_normalize_options({'date_preset': 'custom', 'date_from': str(date_from),
                                                'date_to': str(date_to), 'target_move': 'posted'})
        mapping = report._ifrs_mapping()
        layout = mapping.layout
        balances, parts, unmapped_bs = report._ifrs_bs_balances(options, date_to, date_from, mapping,
                                                                with_earnings=False)
        prepared = report._om_prepare({**options, 'date_from': False, 'date_to': str(date_to)})
        earnings = prepared._odr_grouped_sums(
            prepared._odr_domain(options) + [('date', '<', str(date_from)),
                                             ('account_id.include_initial_balance', '=', False)], ['account_id'])
        brought_forward = sum(values['balance'] for values in earnings.values())
        pl, pl_parts, unmapped_pl = report._ifrs_pl_balances(options, date_from, date_to, mapping)
        excluded = set(layout.TAX_CATEGORIES) | set(layout.OCI_CATEGORIES)
        before = -sum(balance for category, balance in pl.items()
                      if category not in excluded and not category.startswith('fn_'))
        net = before - sum(pl.get(category, 0.0) for category in layout.TAX_CATEGORIES)
        return {
            'balances': balances,
            'parts': parts,
            'pl_parts': pl_parts,
            'brought_forward': brought_forward,
            'pl': pl,
            'profit_before_tax': before,
            'net_profit': net,
            'unmapped': unmapped_bs + unmapped_pl,
        }

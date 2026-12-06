class IfrsMapping:
    """Where each account goes under a layout (see ``ifrs.IfrsLayout``): the mapping of the company (an account,
    or the longest code prefix), else the account of the chart template it comes from, the parent accounts it sits
    under, the first digits of its code for a company on one of the charts of the layout, and last its type. Built
    once per computation."""

    def __init__(self, env, companies, layout):
        self.env = env
        self.layout = layout
        rows = env['om.ifrs.account.map'].sudo().search([('company_id', 'in', companies.ids)])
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
        """(rule, source) of ``account``: source 'map' (mapped by hand), 'chart' (known from the chart of accounts
        or a definite type) or 'type' (only its type: an unmapped account)."""
        if account.id in self._cache:
            return self._cache[account.id]
        earnings = self.is_earnings(account)
        result = None
        if account.id in self.by_account and self.layout.fits(self.by_account[account.id], earnings):
            result = (self.by_account[account.id], 'map')
        if result is None and code:
            for rule in self._prefix_value(self.by_prefix, account, code):
                if self.layout.fits(rule, earnings):
                    result = (rule, 'map')
                    break
        if result is None:
            result = self._chart_rule(account, code, earnings)
        self._cache[account.id] = result
        return result

    def function(self, account, code, category):
        """The function of an expense of ``category`` (Statement of Profit or Loss by function): the mapping of
        the company, the chart of accounts, else the default of the category; False for the categories that keep
        their own line."""
        if category not in self.layout.FUNCTION_DEFAULTS:
            return False
        if account.id in self.function_by_account:
            return self.function_by_account[account.id]
        if code:
            for function in self._prefix_value(self.function_by_prefix, account, code):
                return function
        template = self._template_names(account).get(account.id)
        return self.layout.FUNCTION_TEMPLATES.get(template) or self.layout.FUNCTION_DEFAULTS[category]

    def _longest(self, rules, code, earnings):
        for size in range(len(code), 0, -1):
            rule = rules.get(code[:size])
            if rule and self.layout.fits(rule, earnings):
                return rule
        return False

    def _chart_rule(self, account, code, earnings):
        layout = self.layout
        template = self._template_names(account).get(account.id)
        if template in layout.TEMPLATE_RULES and layout.fits(layout.TEMPLATE_RULES[template], earnings):
            return layout.TEMPLATE_RULES[template], 'chart'
        parent = account.parent_id
        while parent:
            parent_template = self._template_names(parent).get(parent.id)
            if parent_template in layout.TEMPLATE_RULES and layout.fits(layout.TEMPLATE_RULES[parent_template],
                                                                         earnings):
                return layout.TEMPLATE_RULES[parent_template], 'chart'
            parent = parent.parent_id
        if code and layout.CODE_RULES and any(
                (company.root_id.chart_template or '') in layout.CHARTS for company in account.company_ids):
            rule = self._longest(layout.CODE_RULES, code, earnings)
            if rule:
                return rule, 'chart'
        if account.account_type in ('asset_receivable', 'liability_payable') and account.non_trade:
            return layout.NON_TRADE_RULE, 'chart'
        rule, known = layout.TYPE_RULES.get(account.account_type, (False, False))
        if not rule or not layout.fits(rule, earnings):
            rule, known = (layout.EARNINGS_FALLBACK if earnings else layout.NON_TRADE_RULE), False
        return rule, 'chart' if known else 'type'

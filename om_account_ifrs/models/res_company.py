from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_ifrs_framework = fields.Selection(
        [('ifrs', 'IFRS'), ('ifrs_sme', 'IFRS for SMEs')], string="Financial Reporting Framework", default='ifrs',
        help="The standards the financial statements follow, printed in their title. IFRS for SMEs uses the same "
             "layout of the statements.")
    om_ifrs_expense_method = fields.Selection(
        [('nature', 'By nature'), ('function', 'By function')], string="Expenses Presented", default='nature',
        help="How the Statement of Profit or Loss presents the expenses when it opens: by their nature (employees, "
             "depreciation...) or by their function (cost of sales, selling, administration); each report can "
             "change it.")
    om_ifrs_labels = fields.Selection(
        [('user', 'Language of the user'), ('bilingual', 'English and a second language')],
        string="Statement Labels", default='user',
        help="The labels of the statements: in the language of the user, or in English and a second language side "
             "by side (the language of the country module, else the language of the company); each report can "
             "change it.")

    def _om_ifrs_financial_data(self, date_from, date_to):
        """The figures of the financial statements of the company (and its branches) for the period from
        ``date_from`` to ``date_to``, in the currency of the company, as the statements show them: for the
        returns that start from the accounts (corporate tax).

        Income and expenses are positive amounts ('expenses' is the total of the operating expenses); the
        profit figures are signed. 'categories' gives the balance (debit - credit) of each category of the
        income and expenses of the period. The keys are those of the lines of the generic layout.
        """
        self.ensure_one()
        env = self.env(context={**self.env.context, 'allowed_company_ids': [self.id]})
        date_from = fields.Date.to_string(fields.Date.to_date(date_from))
        date_to = fields.Date.to_string(fields.Date.to_date(date_to))
        Position = env['om.ifrs.financial.position']
        position_options = Position._om_normalize_options({
            'date_preset': 'custom', 'date_to': date_to, 'amount_unit': 'decimals', 'target_move': 'posted'})
        position = Position._om_prepare(position_options)._ifrs_compute(position_options)['values']
        ProfitLoss = env['om.ifrs.profit.loss']
        pl_options = ProfitLoss._om_normalize_options({
            'date_preset': 'custom', 'date_from': date_from, 'date_to': date_to, 'amount_unit': 'decimals',
            'expense_method': 'nature', 'target_move': 'posted'})
        pl_data = ProfitLoss._om_prepare(pl_options)._ifrs_compute(pl_options)
        pl = pl_data['values']

        def figure(values, key):
            return (values.get(key) or {}).get('n', 0.0)

        expenses = ('cost_of_sales', 'employee', 'depreciation', 'impairment', 'other_expenses')
        return {
            'currency': self.currency_id,
            'revenue': figure(pl, 'revenue'),
            'other_income': figure(pl, 'other_income'),
            'finance_income': figure(pl, 'finance_income'),
            'expenses': -sum(figure(pl, key) for key in expenses),
            'cost_of_sales': -figure(pl, 'cost_of_sales'),
            'depreciation': -figure(pl, 'depreciation'),
            'finance_costs': -figure(pl, 'finance_costs'),
            'share_associates': figure(pl, 'share_associates'),
            'operating_profit': figure(pl, 'operating_profit'),
            'profit_before_tax': figure(pl, 'pbt'),
            'income_tax': -figure(pl, 'income_tax'),
            'net_profit': figure(pl, 'profit'),
            'oci': figure(pl, 'total_oci'),
            'total_comprehensive_income': figure(pl, 'tci'),
            'non_current_assets': figure(position, 'total_nca'),
            'current_assets': figure(position, 'total_ca'),
            'total_assets': figure(position, 'total_assets'),
            'non_current_liabilities': figure(position, 'total_ncl'),
            'current_liabilities': figure(position, 'total_cl'),
            'total_liabilities': figure(position, 'total_liabilities'),
            'total_equity': figure(position, 'total_equity'),
            'categories': dict(pl_data['categories'][0].items()),
        }

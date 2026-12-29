from odoo import api, fields, models

from .account_report_common import ALL_COMPANIES_JOURNAL_DOMAIN


class AccountingReport(models.TransientModel):
    _name = "accounting.report"
    _inherit = "account.common.report"
    _description = "Accounting Report"
    _report_all_companies = True

    def _get_dynamic_report_title(self):
        return self.account_report_id.name or super()._get_dynamic_report_title()

    @api.model
    def _get_account_report(self):
        reports = []
        if self.env.context.get('active_id'):
            menu = self.env['ir.ui.menu'].browse(self.env.context.get('active_id')).name
            reports = self.env['account.financial.report'].search([('name', 'ilike', menu)])
        return reports and reports[0] or False

    journal_ids = fields.Many2many(domain=ALL_COMPANIES_JOURNAL_DOMAIN)
    enable_filter = fields.Boolean(string='Enable Comparison')
    account_report_id = fields.Many2one('account.financial.report', string='Account Reports',
                                        required=True, default=_get_account_report)
    label_filter = fields.Char(string='Column Label', help="This label will be displayed on report to "
                                                           "show the balance computed for the given comparison filter.")
    filter_cmp = fields.Selection([('filter_no', 'No Filters'), ('filter_date', 'Date')],
                                  string='Filter by', required=True, default='filter_no')
    date_from_cmp = fields.Date(string='Date From')
    date_to_cmp = fields.Date(string='Date To')
    is_balance_sheet = fields.Boolean(compute='_compute_is_balance_sheet')
    missing_accounts_notice = fields.Char(compute='_compute_missing_accounts_notice')
    debit_credit = fields.Boolean(string='Display Debit/Credit Columns',
                                  help="This option allows you to get more details about "
                                       "the way your balances are computed."
                                       " Because it is space consuming, we do not allow to"
                                       " use it while doing a comparison.")

    @api.depends('account_report_id')
    def _compute_is_balance_sheet(self):
        balance_sheet = self.env.ref('accounting_pdf_reports.account_financial_report_balancesheet0',
                                     raise_if_not_found=False)
        for wizard in self:
            wizard.is_balance_sheet = bool(balance_sheet) and wizard.account_report_id == balance_sheet

    @api.depends('account_report_id', 'company_id', 'date_from', 'date_to', 'journal_ids', 'ledger', 'target_move')
    def _compute_missing_accounts_notice(self):
        for wizard in self:
            report = wizard.account_report_id
            if not report._shows_missing_accounts():
                wizard.missing_accounts_notice = False
                continue
            context = wizard._build_contexts({'form': {
                'company_id': (wizard.company_id.id, wizard.company_id.name),
                'date_from': wizard.date_from,
                'date_to': wizard.date_to,
                'journal_ids': wizard.journal_ids._origin.ids,
                'ledger': wizard.ledger,
                'target_move': wizard.target_move,
            }})
            MoveLine = self.env['account.move.line'].with_context(**context)
            groups = MoveLine._read_group(MoveLine._query_get_domain(), ['account_id'], ['balance:sum'])
            wizard.missing_accounts_notice = report._get_missing_accounts_notice(
                {account.id: balance for account, balance in groups})

    def _build_contexts(self, data):
        result = super()._build_contexts(data)
        if self.is_balance_sheet:
            # a balance sheet shows the balances at the end date, not the movements of a period
            result = self.env['report.accounting_pdf_reports.report_financial']._get_as_of_context(result)
        return result

    def _build_comparison_context(self, data):
        result = {}
        result['journal_ids'] = 'journal_ids' in data['form'] and data['form']['journal_ids'] or False
        result['om_ledger'] = data['form'].get('ledger') or 'statutory'
        result['state'] = 'target_move' in data['form'] and data['form']['target_move'] or ''
        # the comparison context replaces the main one, so it must carry the companies too
        result['company_id'] = self.company_id.id or False
        if data['form']['filter_cmp'] == 'filter_date':
            result['date_from'] = data['form']['date_from_cmp']
            result['date_to'] = data['form']['date_to_cmp']
            result['strict_range'] = True
            if self.is_balance_sheet:
                result = self.env['report.accounting_pdf_reports.report_financial']._get_as_of_context(result)
        result.update(self._get_currency_context(result.get('date_from'), result.get('date_to')))
        return result

    def check_report(self):
        res = super().check_report()
        data = {}
        data['form'] = self.read(['account_report_id', 'date_from_cmp', 'date_to_cmp', 'journal_ids',
                                  'filter_cmp', 'target_move', 'ledger'])[0]
        for field in ['account_report_id']:
            if isinstance(data['form'][field], tuple):
                data['form'][field] = data['form'][field][0]
        comparison_context = self._build_comparison_context(data)
        res['data']['form']['comparison_context'] = comparison_context
        return res

    def _print_report(self, data):
        data['form'].update(self.read(['date_from_cmp', 'debit_credit', 'date_to_cmp', 'filter_cmp',
                                       'account_report_id', 'enable_filter', 'label_filter', 'target_move'])[0])
        if self.is_balance_sheet:
            # computed at the end date: the start date of the wizard, hidden, is not printed either
            data['form'].update(date_from=False, is_balance_sheet=True)
        return self.env.ref('accounting_pdf_reports.action_report_financial').report_action(
            self, data=data, config=False)

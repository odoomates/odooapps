from odoo import api, fields, models


class AccountDayBookReport(models.TransientModel):
    _name = "account.daybook.report"
    _inherit = ["om.report.company.notice", "om.report.ledger"]
    _description = "Day Book Report"

    date_from = fields.Date(string='Start Date', default=fields.Date.context_today, required=True)
    date_to = fields.Date(string='End Date', default=fields.Date.context_today, required=True)
    target_move = fields.Selection([('posted', 'Posted Entries'),
                                    ('all', 'All Entries')], string='Target Moves', required=True,
                                   default='posted')
    journal_ids = fields.Many2many('account.journal', string='Journals', required=True,
                                   default=lambda self: self._default_journal_ids())
    account_ids = fields.Many2many('account.account', 'account_account_daybook_report', 'report_line_id',
                                   'account_id', 'Accounts')

    def _get_ledger_company_ids(self):
        return self.env.company.ids

    def _default_journal_ids(self):
        return self.env['account.journal'].search(
            [('company_id', '=', self.env.company.id)] + self._get_ledger_journal_domain())

    @api.onchange('ledger')
    def _onchange_ledger(self):
        self.journal_ids = self._default_journal_ids()

    def _build_comparison_context(self, data):
        result = {}
        result['om_ledger'] = data['form'].get('ledger') or 'statutory'
        result['journal_ids'] = 'journal_ids' in data['form'] and data['form']['journal_ids'] or False
        result['state'] = 'target_move' in data['form'] and data['form']['target_move'] or ''
        result['date_from'] = data['form']['date_from']
        result['date_to'] = data['form']['date_to']
        return result

    def check_report(self):
        data = {}
        data['form'] = self.read(['target_move', 'date_from', 'date_to', 'journal_ids', 'ledger', 'account_ids'])[0]
        comparison_context = self._build_comparison_context(data)
        data['form']['comparison_context'] = comparison_context
        return self.env.ref(
            'om_account_daily_reports.action_report_day_book').report_action(self,
                                                                     data=data, config=False)





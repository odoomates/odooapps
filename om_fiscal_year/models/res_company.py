from datetime import timedelta

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    retained_earnings_account_id = fields.Many2one(
        'account.account', string='Retained Earnings Account', check_company=True,
        domain=[('account_type', 'in', ('equity', 'equity_retained'))],
        help='Account receiving the earnings of the fiscal years when they are closed.')

    def _get_unreconciled_statement_lines_redirect_action(self, unreconciled_statement_lines):
        """ The action of the warning shown when a period with unreconciled bank transactions is locked. Core gives
        it no views, which the web client needs to open it from the warning: they are the views of its mode. """
        action = super()._get_unreconciled_statement_lines_redirect_action(unreconciled_statement_lines)
        if not action.get('views'):
            action['views'] = [(False, mode) for mode in action['view_mode'].split(',')]
        return action

    def compute_fiscalyear_dates(self, current_date):
        """ The dates of the fiscal year record of the root company that contains the date. Without such a record, the
        fiscal year of the fiscal year end setting, shortened so that it doesn't overlap the records around it. """
        current_date = fields.Date.to_date(current_date)
        dates = super().compute_fiscalyear_dates(current_date)
        fiscal_years = self.env['account.fiscal.year'].sudo().search([
            ('company_id', '=', self.root_id.id),
            ('date_from', '<=', dates['date_to']),
            ('date_to', '>=', dates['date_from']),
        ])
        for fiscal_year in fiscal_years:
            if fiscal_year.date_to < current_date:
                dates['date_from'] = max(dates['date_from'], fiscal_year.date_to + timedelta(days=1))
            elif fiscal_year.date_from > current_date:
                dates['date_to'] = min(dates['date_to'], fiscal_year.date_from - timedelta(days=1))
            else:
                return {'date_from': fiscal_year.date_from, 'date_to': fiscal_year.date_to}
        return dates

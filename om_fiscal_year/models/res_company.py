# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    retained_earnings_account_id = fields.Many2one(
        'account.account', string='Retained Earnings Account', check_company=True,
        domain=[('account_type', '=', 'equity')],
        help='Account receiving the earnings of the fiscal years when they are closed.')

    def _get_unreconciled_statement_lines_domain(self, last_date):
        # the domain of Odoo 17 and later
        return [
            ('company_id', 'child_of', self.ids),
            ('is_reconciled', '=', False),
            ('date', '<=', last_date),
            ('move_id.state', 'in', ('draft', 'posted')),
        ]

    # RedirectWarning is changed with validation error to remove error of missing reconciliation view
    def _validate_fiscalyear_lock(self, values):
        if values.get('fiscalyear_lock_date'):
            draft_entries = self.env['account.move'].search([
                ('company_id', 'in', self.ids),
                ('state', '=', 'draft'),
                ('date', '<=', values['fiscalyear_lock_date'])])
            if draft_entries:
                error_msg = _(
                    'There are still unposted entries in the period you want to lock. You should either post or delete them.')
                action_error = {
                    'view_mode': 'tree',
                    'name': 'Unposted Entries',
                    'res_model': 'account.move',
                    'type': 'ir.actions.act_window',
                    'domain': [('id', 'in', draft_entries.ids)],
                    'search_view_id': [self.env.ref('account.view_account_move_filter').id, 'search'],
                    'views': [[self.env.ref('account.view_move_tree').id, 'list'],
                              [self.env.ref('account.view_move_form').id, 'form']],
                }
                raise RedirectWarning(error_msg, action_error, _('Show unposted entries'))

            unreconciled_statement_lines = self.env['account.bank.statement.line'].search([
                ('company_id', 'in', self.ids),
                ('is_reconciled', '=', False),
                ('date', '<=', values['fiscalyear_lock_date']),
                ('move_id.state', 'in', ('draft', 'posted')),
            ])
            if unreconciled_statement_lines:
                error_msg = _("There are still unreconciled bank statement lines in the period you want to lock."
                              "You should either reconcile or delete them.")
                raise ValidationError(error_msg)

    def compute_fiscalyear_dates(self, current_date):
        """ The dates of the fiscal year record of the company that contains the date. Without such a record, the
        fiscal year of the fiscal year end setting, shortened so that it doesn't overlap the records around it. """
        current_date = fields.Date.to_date(current_date)
        dates = super().compute_fiscalyear_dates(current_date)
        fiscal_years = self.env['account.fiscal.year'].sudo().search([
            ('company_id', '=', self.id),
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

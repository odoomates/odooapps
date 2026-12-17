from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, release, _
from odoo.exceptions import UserError


class AccountCashForecastReport(models.TransientModel):
    _name = 'account.cash.forecast.report'
    _description = 'Cash Forecast'
    # this app works without the PDF reports: the same message as om.dynamic.report.hint there
    _dynamic_report_modules = {
        'om_dynamic_reports': 'om.dynamic.report',
        'om_dynamic_reports_cash_forecast': 'om.dynamic.report.cash.forecast',
    }

    company_id = fields.Many2one('res.company', required=True, readonly=True, default=lambda self: self.env.company)
    date_from = fields.Date(string='From', required=True, default=fields.Date.context_today)
    period_type = fields.Selection([('week', 'Weeks'), ('month', 'Months')], string='By', required=True,
                                   default='month')
    period_count = fields.Integer(string='Number of Periods', required=True, default=12)
    overdue = fields.Selection(
        [('include', 'Expected now, in an Overdue column'), ('exclude', 'Left out')],
        string='Overdue Invoices and Bills', required=True, default='include',
        help="The invoices and bills already due: expected at once, or left out of the forecast.")
    include_drafts = fields.Boolean(
        string='Include Draft Invoices and Bills',
        help="The draft invoices and bills are expected on their due date like the posted ones.")
    display_partners = fields.Boolean(string='Detail by Partner')
    excel_report_available = fields.Boolean(compute='_compute_excel_report_available')

    # a default and not a compute: the pop-up opens on a new record
    dynamic_report_url = fields.Char(
        string='Dynamic Report', readonly=True, default=lambda self: self._get_dynamic_report_url())

    @api.model
    def _get_missing_dynamic_module(self):
        return next((module for module, model in self._dynamic_report_modules.items()
                     if model not in self.env), False)

    @api.model
    def _get_dynamic_report_url(self):
        """The store page of the app that shows this report on screen: for the administrators who did not ignore
        the message, in a database where the app is not installed."""
        if not self.env.user.has_group('base.group_system'):
            return False
        module = self._get_missing_dynamic_module()
        if not module:
            return False
        ignored = self.env['ir.config_parameter'].sudo().get_str('om_dynamic_reports.hint_ignored.%s' % module)
        if str(self.env.uid) in (ignored or '').split(','):
            return False
        return 'https://apps.odoo.com/apps/modules/%s/%s' % (release.major_version, module)

    def action_open_dynamic_report(self):
        return {'type': 'ir.actions.act_url', 'url': self._get_dynamic_report_url(), 'target': 'new'}

    def action_ignore_dynamic_report(self):
        """Never show the message again to this user, in any report of the same app. The pop-up opens again with
        its values."""
        module = self._get_missing_dynamic_module()
        if module and self.env.user.has_group('base.group_system'):
            Parameter = self.env['ir.config_parameter'].sudo()
            key = 'om_dynamic_reports.hint_ignored.%s' % module
            users = {user for user in (Parameter.get_str(key) or '').split(',') if user} | {str(self.env.uid)}
            Parameter.set_str(key, ','.join(sorted(users, key=int)))
        self.dynamic_report_url = False
        action = self.env['ir.actions.act_window'].sudo().search(
            [('res_model', '=', self._name)], order='id', limit=1)
        return {
            'type': 'ir.actions.act_window',
            'name': action.name,
            'res_model': self._name,
            'res_id': self.id,
            'views': [(action.view_id.id, 'form')],
            'target': 'new',
        }

    def _compute_excel_report_available(self):
        self.excel_report_available = bool(self._get_excel_report())

    def _get_excel_report(self):
        # the Excel export comes with the Accounting Excel Reports module
        return self.env.ref('accounting_excel_reports.action_report_cash_forecast_excel', raise_if_not_found=False)

    @api.constrains('period_count')
    def _check_period_count(self):
        for report in self:
            if not 1 <= report.period_count <= 60:
                raise UserError(_('The forecast covers between 1 and 60 periods.'))

    def _get_periods(self):
        """ :return: list of (start, end, label) """
        self.ensure_one()
        periods = []
        start = self.date_from
        for index in range(self.period_count):
            if self.period_type == 'week':
                end = start + relativedelta(days=6)
                label = _('Week of %s', fields.Date.to_string(start))
            else:
                end = start + relativedelta(day=31)
                label = start.strftime('%b %Y')
            periods.append((start, end, label))
            start = end + relativedelta(days=1)
        return periods

    def action_print(self):
        self.ensure_one()
        return self.env.ref('om_account_cash_forecast.action_report_cash_forecast').report_action(self, config=False)

    def action_print_excel(self):
        self.ensure_one()
        report = self._get_excel_report()
        if not report:
            raise UserError(_('Install the Accounting Excel Reports module to export the forecast to Excel.'))
        return report.report_action(self, config=False)

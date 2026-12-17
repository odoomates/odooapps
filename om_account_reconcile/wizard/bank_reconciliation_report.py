from odoo import api, fields, models, release


class OmBankReconciliationReport(models.TransientModel):
    _name = 'om.bank.reconciliation.report'
    _description = 'Bank Reconciliation Statement'
    # this app works without the PDF reports: the same message as om.dynamic.report.hint there
    _dynamic_report_modules = {'om_dynamic_reports': 'om.dynamic.report'}
    _check_company_auto = True

    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True,
                                 default=lambda self: self.env.company)
    date = fields.Date(string='As at', required=True, default=fields.Date.context_today,
                       help='The reconciliation is drawn up as at the close of this day.')
    journal_ids = fields.Many2many('account.journal', string='Journals', required=True,
                                   check_company=True,
                                   domain="[('type', 'in', ('bank', 'cash', 'credit')), ('company_id', '=', company_id)]",
                                   default=lambda self: self._default_journal_ids())
    target_move = fields.Selection([('posted', 'All Posted Entries'),
                                    ('all', 'All Entries')],
                                   string='Target Moves', required=True, default='posted')
    show_details = fields.Boolean(string='Detail the Uncleared Items', default=True,
                                  help='List the items behind each total. On a busy account '
                                       'this can run to several pages.')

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

    @api.model
    def _default_journal_ids(self):
        """ Bank and credit card journals: both are reconciled against a statement.

        A cash journal has no third party to reconcile against - cash in hand is
        counted, not matched to a statement - so its section would only restate the
        ledger balance back at you. It stays selectable for the setups that do run a
        cash account against a statement, but it is not the default.
        """
        return self.env['account.journal'].search([
            ('type', 'in', ('bank', 'credit')),
            ('company_id', '=', self.env.company.id),
        ])

    @api.onchange('company_id')
    def _onchange_company_id(self):
        self.journal_ids = self._default_journal_ids()

    def action_print(self):
        self.ensure_one()
        data = {
            'form': self.read(['date', 'journal_ids', 'target_move', 'show_details', 'company_id'])[0],
        }
        # config=False: without it report_action can hand back the print-settings
        # window instead of the report itself
        return self.env.ref('om_account_reconcile.action_report_bank_reconciliation').report_action(
            self, data=data, config=False)

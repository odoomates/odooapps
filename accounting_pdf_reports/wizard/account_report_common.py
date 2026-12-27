from odoo import api, fields, models, _
from odoo.tools.misc import get_lang

# the journals of the companies selected in the company switcher and of their branches
ALL_COMPANIES_JOURNAL_DOMAIN = "[('company_id', 'child_of', allowed_company_ids)]"


class ReportCompanyNotice(models.AbstractModel):
    _name = "om.report.company.notice"
    _inherit = "om.dynamic.report.hint"
    _description = "Notice of the company a report covers"

    # a default and not a compute: the form opens a new record with the fields it has no dependency for left empty
    company_notice = fields.Char(string='Company Notice', readonly=True,
                                 default=lambda self: self._get_company_notice())

    # the report covers the companies selected in the company switcher with their branches, converted to the
    # currency of the active company; otherwise the active company with its branches only
    _report_all_companies = False

    def _get_report_companies(self):
        """ :return: the companies the report covers: the active one with its branches, whatever else the switcher
        has selected; or the companies of the switcher with their branches (_report_all_companies) """
        if self._report_all_companies:
            return self.env['om.report.currency'].with_context(company_ids=False, company_id=False)._fx_companies()
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(self.env.company.id))

    def _get_company_notice(self):
        if not self.env.companies - self._get_report_companies():
            return False
        return _(
            'Several companies are selected, but this report only covers %(company)s, the active company. '
            'To report on another company, make it the active company.',
            company=self.env.company.name,
        )


class ReportLedger(models.AbstractModel):
    _name = "om.report.ledger"
    _description = "Ledger a report shows"

    ledger = fields.Selection(
        selection='_get_ledger_selection', required=True, default='statutory',
        help="Statutory ledger: the journals without a ledger. A ledger: its journals alone. All ledgers: every "
             "journal. The journals can be changed afterwards.")
    has_ledgers = fields.Boolean(readonly=True, default=lambda self: self._has_ledgers())

    def _get_ledger_company_ids(self):
        """ :return: the ids of the companies whose ledgers the user chooses from """
        return self._get_report_companies().ids

    @api.model
    def _get_ledger_choices(self):
        return self.env['account.journal']._om_ledger_choices(self._get_ledger_company_ids())

    @api.model
    def _get_ledger_selection(self):
        return self._get_ledger_choices() or [('statutory', self.env._("Statutory ledger"))]

    @api.model
    def _has_ledgers(self):
        return bool(self._get_ledger_choices())

    def _get_ledger_journal_domain(self):
        """ :return: the domain of the journals of the ledger chosen """
        return self.env['account.journal']._om_ledger_domain(
            self.ledger or self.env.context.get('default_ledger'), field='id')

    def _add_missing_default_values(self, values):
        # the default journals are those of the ledger given
        if values.get('ledger'):
            self = self.with_context(default_ledger=values['ledger'])
        return super()._add_missing_default_values(values)


class AccountCommonReport(models.TransientModel):
    _name = "account.common.report"
    _inherit = ["om.report.company.notice", "om.report.ledger"]
    _description = "Account Common Report"

    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True,
                                 default=lambda self: self.env.company)
    journal_ids = fields.Many2many(
        comodel_name='account.journal',
        string='Journals',
        required=True,
        # the journals of the companies of the report: the company and the branches it consolidates
        default=lambda self: self._default_journal_ids(),
        domain="[('company_id', 'child_of', company_id)]",
    )
    date_from = fields.Date(string='Start Date')
    date_to = fields.Date(string='End Date')
    target_move = fields.Selection([('posted', 'All Posted Entries'),
                                    ('all', 'All Entries'),
                                    ], string='Target Moves', required=True, default='posted')

    @api.model
    def _default_journal_ids(self):
        return self.env['account.journal'].search(
            [('company_id', 'in', self._get_report_companies().ids)] + self._get_ledger_journal_domain())

    @api.onchange('company_id', 'ledger')
    def _onchange_company_id(self):
        if self._report_all_companies:
            self.journal_ids = self._default_journal_ids()
        elif self.company_id:
            self.journal_ids = self.env['account.journal'].search(
                [('company_id', 'child_of', self.company_id.id)] + self._get_ledger_journal_domain())
        else:
            self.journal_ids = self.env['account.journal'].search(self._get_ledger_journal_domain())

    def _build_contexts(self, data):
        result = {}
        result['journal_ids'] = 'journal_ids' in data['form'] and data['form']['journal_ids'] or False
        result['om_ledger'] = data['form'].get('ledger') or 'statutory'
        result['state'] = 'target_move' in data['form'] and data['form']['target_move'] or ''
        result['date_from'] = data['form']['date_from'] or False
        result['date_to'] = data['form']['date_to'] or False
        result['strict_range'] = True if result['date_from'] else False
        result['company_id'] = data['form']['company_id'][0] or False
        if self._report_all_companies:
            result.update(self._get_currency_context(result['date_from'], result['date_to']))
        return result

    def _get_currency_context(self, date_from, date_to):
        """ The context of a report that covers the companies of the switcher: the companies, and the dates of
        the rates their amounts are converted at (om.report.currency) """
        return {
            'company_ids': self._get_report_companies().ids,
            'fx_rate_date': date_to or fields.Date.context_today(self),
            'fx_period_start': date_from or False,
        }

    def _print_report(self, data):
        raise NotImplementedError()

    def check_report(self):
        self.ensure_one()
        data = {}
        data['ids'] = self.env.context.get('active_ids', [])
        data['model'] = self.env.context.get('active_model', 'ir.ui.menu')
        data['form'] = self.read(['date_from', 'date_to', 'journal_ids', 'target_move', 'company_id', 'ledger'])[0]
        used_context = self._build_contexts(data)
        data['form']['used_context'] = dict(used_context, lang=get_lang(self.env).code)
        return self.with_context(discard_logo_check=True)._print_report(data)

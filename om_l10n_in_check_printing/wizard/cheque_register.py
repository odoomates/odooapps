from odoo import api, fields, models, _
from odoo.exceptions import UserError

from ..models.account_payment import CHEQUE_STATUSES


class OmL10nInChequeRegister(models.TransientModel):
    _name = 'om.l10n.in.cheque.register'
    _description = 'Cheque Register'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    journal_ids = fields.Many2many(
        'account.journal', string='Bank Journals',
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]",
        help="Leave empty for all the bank journals.")
    date_from = fields.Date(
        string='From', required=True, default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string='To', required=True, default=fields.Date.context_today)
    status = fields.Selection(
        [('all', 'All')] + [status for status in CHEQUE_STATUSES if status[0] != 'draft'],
        string='Status', required=True, default='all')

    @api.model
    def _cheque_domain(self, company, journals=None):
        domain = [
            ('company_id', '=', company.id),
            ('payment_type', '=', 'outbound'),
            ('payment_method_line_id.code', '=', 'check_printing'),
            ('check_number', '!=', False),
        ]
        if journals:
            domain.append(('journal_id', 'in', journals.ids))
        return domain

    def _get_payments(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('The start date of the cheque register is after its end date.'))
        payments = self.env['account.payment'].search(
            self._cheque_domain(self.company_id, self.journal_ids)
            + [('date', '>=', self.date_from), ('date', '<=', self.date_to)],
            order='journal_id, date, check_number, id')
        if self.status != 'all':
            payments = payments.filtered(lambda payment: payment.om_in_cheque_status == self.status)
        return payments

    def action_print(self):
        if not self._get_payments():
            raise UserError(_('No cheque matches these choices.'))
        return self.env.ref('om_l10n_in_check_printing.action_report_cheque_register').report_action(self, config=False)

    def action_open(self):
        payments = self._get_payments()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_in_check_printing.action_cheque_register')
        action['domain'] = [('id', 'in', payments.ids)]
        return action


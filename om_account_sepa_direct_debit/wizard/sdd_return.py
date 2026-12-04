from odoo import api, fields, models
from odoo.tools.misc import clean_context

from .. import sepa_dd


class SddReturn(models.TransientModel):
    _name = 'om.sdd.return'
    _description = 'Register a Return of a SEPA Direct Debit'

    payment_ids = fields.Many2many('account.payment', string='Collections', required=True)
    reason = fields.Selection(sepa_dd.RETURN_REASONS, string='Reason', required=True,
                              help="The reason code given by the bank (R-transaction).")
    return_date = fields.Date(string='Return Date', required=True, default=fields.Date.context_today,
                              help="The date of the reversal entry, usually the date of the debit on the statement.")
    revoke_mandate = fields.Boolean(
        string='Revoke the Mandate', compute='_compute_revoke_mandate', store=True, readonly=False,
        help="No more collections under the mandate (closed account, no mandate, debtor deceased...).")

    @api.depends('reason')
    def _compute_revoke_mandate(self):
        for wizard in self:
            wizard.revoke_mandate = wizard.reason in sepa_dd.REVOKING_REASONS

    def action_confirm(self):
        # the default_payment_ids of the wizard must not reach the reversal entries
        self.payment_ids.with_context(clean_context(self.env.context))._om_sdd_register_return(
            self.reason, self.return_date, self.revoke_mandate)
        return {'type': 'ir.actions.act_window_close'}

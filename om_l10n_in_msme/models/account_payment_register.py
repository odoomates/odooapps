from odoo import api, fields, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    om_msme_warning = fields.Text(string="MSME Warning", compute='_compute_om_msme_warning')

    @api.depends('line_ids', 'payment_date')
    def _compute_om_msme_warning(self):
        for wizard in self:
            bills = wizard.line_ids.move_id.filtered(
                lambda move: move.move_type == 'in_invoice' and move.om_msme_covered)
            texts = [text for text in (bill._om_msme_warning_text(wizard.payment_date) for bill in bills) if text]
            wizard.om_msme_warning = '\n'.join(texts) or False

from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _compute_withholding_line_ids(self):
        # the ATL status and the exemption certificates are read on the payment date
        for wizard in self:
            super(AccountPaymentRegister, wizard.with_context(om_pk_wht_date=wizard.payment_date)) \
                ._compute_withholding_line_ids()

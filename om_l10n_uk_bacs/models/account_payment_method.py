from odoo import api, models


class AccountPaymentMethod(models.Model):
    _inherit = 'account.payment.method'

    @api.model
    def _get_payment_method_information(self):
        res = super()._get_payment_method_information()
        pound = self.env.ref('base.GBP', raise_if_not_found=False)
        res['om_bacs_ct'] = {'mode': 'multi', 'type': ('bank',), 'currency_ids': pound.ids if pound else []}
        return res

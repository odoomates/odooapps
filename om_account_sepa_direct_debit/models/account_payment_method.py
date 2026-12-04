from odoo import api, models


class AccountPaymentMethod(models.Model):
    _inherit = 'account.payment.method'

    @api.model
    def _get_payment_method_information(self):
        res = super()._get_payment_method_information()
        euro = self.env.ref('base.EUR', raise_if_not_found=False)
        res['sepa_dd'] = {'mode': 'multi', 'type': ('bank',), 'currency_ids': euro.ids if euro else []}
        return res

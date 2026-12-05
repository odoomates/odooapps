from odoo import api, fields, models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    om_sepa_end_to_end_id = fields.Char(
        string='SEPA End-to-End Reference', readonly=True, copy=False, index='btree_not_null',
        help="The reference of the payment in the last SEPA file of its batch, returned by the bank on the "
             "statement.")

    @api.model
    def _get_method_codes_using_bank_account(self):
        return super()._get_method_codes_using_bank_account() + ['sepa_ct']

    @api.model
    def _get_method_codes_needing_bank_account(self):
        return super()._get_method_codes_needing_bank_account() + ['sepa_ct']

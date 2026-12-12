from odoo import fields, models


class AccountPaymentWithholdingLine(models.Model):
    _inherit = 'account.payment.withholding.line'

    om_ke_partner_id = fields.Many2one(related='payment_id.partner_id', string='Withholdee')
    om_ke_wht_type = fields.Selection(related='tax_id.om_ke_wht_type', store=True)

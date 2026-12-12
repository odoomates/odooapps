from odoo import fields, models


class AccountPaymentWithholdingLine(models.Model):
    _inherit = 'account.payment.withholding.line'

    om_qa_wht_type = fields.Selection(related='tax_id.om_qa_wht_type', store=True)
    om_qa_partner_id = fields.Many2one(related='payment_id.partner_id', string='Qatar Payee')
    om_qa_country_id = fields.Many2one(related='payment_id.partner_id.country_id', string='Qatar Payee Country')

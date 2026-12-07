from odoo import fields, models


class AccountPaymentWithholdingLine(models.Model):
    _inherit = 'account.payment.withholding.line'

    om_id_bupot_ids = fields.One2many('om.l10n.id.bupot', 'withholding_line_id', string='Bukti Potong')
    # Customer side: the slip (bukti potong) the customer issues for the tax it withheld from us.
    om_id_partner_id = fields.Many2one(related='payment_id.partner_id', string='Partner')
    om_id_payment_date = fields.Date(related='payment_id.date', string='Payment Date')
    om_id_payment_state = fields.Selection(related='payment_id.state', string='Payment Status')
    om_id_slip_received = fields.Boolean(
        string='Slip Received', copy=False,
        help="The customer's bukti potong for this withholding is received (checked in Coretax), so the prepaid "
             "tax can be credited.")
    om_id_slip_date = fields.Date(string='Slip Date', copy=False)

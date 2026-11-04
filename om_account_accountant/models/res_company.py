from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_invoice_signature = fields.Boolean(
        string='Signature on Invoices',
        help='Print the name and the signature of the signing user at the bottom of the customer invoices.')
    om_invoice_signer_id = fields.Many2one(
        'res.users', string='Signing User',
        help='Who signs the invoices; leave empty for the salesperson of each invoice.')

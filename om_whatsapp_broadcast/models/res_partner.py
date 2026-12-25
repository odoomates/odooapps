from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_whatsapp_optin_date = fields.Date(
        'WhatsApp Opt-in', copy=False, help="When the contact agreed to get offers and news on WhatsApp.")
    om_whatsapp_optin_source = fields.Char(
        'Opt-in Source', copy=False, help="Where they agreed: a form of the website, a paper signed in the shop...")

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_pk_strn = fields.Char(
        string='STRN', help="Sales tax registration number given by the FBR, printed on the sales tax returns.")

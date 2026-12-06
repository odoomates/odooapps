from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_de_ustva_extension = fields.Boolean(
        string='Permanent Extension (Dauerfristverlängerung)',
        help="The German VAT advance returns are due one month later. Monthly filers pay a special advance payment "
             "every year, deducted in the December return (§§ 46 to 48 UStDV).")

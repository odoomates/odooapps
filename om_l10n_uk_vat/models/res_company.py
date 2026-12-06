from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_uk_vat_flat_rate = fields.Boolean(
        string="Flat Rate Scheme",
        help="VAT due is a flat percentage of the VAT-inclusive turnover (VAT Notice 733); only the VAT on capital "
             "goods of 2,000 GBP or more (VAT included) is reclaimed.")
    om_uk_vat_flat_rate_percent = fields.Float(
        string="Flat Rate (%)", digits=(5, 2),
        help="The flat rate percentage of the business sector, less the 1 % discount in the first year of VAT "
             "registration when it applies.")

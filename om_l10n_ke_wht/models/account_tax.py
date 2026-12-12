from odoo import fields, models

WHT_TYPES = [
    ('professional', 'Management, professional or training fees'),
    ('contractual', 'Contractual fees'),
    ('rent_commercial', 'Rent of immovable property (other than residential)'),
    ('rent_residential', 'Residential rental income'),
    ('non_resident', 'Payments to non-residents'),
]


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_ke_wht_type = fields.Selection(
        WHT_TYPES, string='Kenya Withholding Type',
        help="Kenya: the nature of the payment the income tax is withheld from, written in the iTax withholding "
             "sheet.")

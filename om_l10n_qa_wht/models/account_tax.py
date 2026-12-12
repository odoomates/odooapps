from odoo import fields, models

WHT_TYPES = [
    ('royalties', 'Royalties'),
    ('technical', 'Technical fees'),
    ('interest', 'Interest'),
    ('commissions', 'Commissions'),
    ('brokerage', 'Brokerage fees'),
    ('directors', "Directors' fees"),
    ('attendance', 'Attendance fees'),
    ('services', 'Other services used in Qatar'),
]


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_qa_wht_type = fields.Selection(
        WHT_TYPES, string='Qatar Withholding Type',
        help="Qatar: the type of the payment to a non-resident the tax is withheld from, used to group the monthly "
             "withholding tax statement.")

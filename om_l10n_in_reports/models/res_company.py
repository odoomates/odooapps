from odoo import fields, models

AMOUNT_UNIT_SELECTION = [
    ('exact', 'Rupees and paise'),
    ('rupees', 'Rupees'),
    ('thousands', 'Thousands'),
    ('lakhs', 'Lakhs'),
    ('millions', 'Millions'),
    ('crores', 'Crores'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_in_division = fields.Selection(
        [('div1', 'Division I (Accounting Standards)'), ('div2', 'Division II (Ind AS)')],
        string="Schedule III Division", default='div1',
        help="The layout of the financial statements: Division I for companies under the Accounting Standards, "
             "Division II for companies under Ind AS.")
    om_in_amount_unit = fields.Selection(
        AMOUNT_UNIT_SELECTION, string="Amounts in", default='exact',
        help="The unit of the amounts of the Schedule III statements; each report can change it.")

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_amount_unit = fields.Selection(
        [('decimals', 'With decimals'), ('units', 'Units'), ('thousands', 'Thousands'), ('millions', 'Millions')],
        string="Amounts in", default='decimals',
        help="How the dynamic reports show the amounts when they open; each report can change it. The country "
             "statements can add their own units (lakhs and crores for India).")

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_de_company_size = fields.Selection(
        [('large', 'Large (§ 267 (3) HGB)'),
         ('medium', 'Medium-sized (§ 267 (2) HGB)'),
         ('small', 'Small (§ 267 (1) HGB)'),
         ('micro', 'Micro (§ 267a HGB)')],
        string='Size of Company (HGB)', default='large', required=True,
        help="How detailed the German balance sheet and income statement are: all items for large and "
             "medium-sized companies, letters and Roman numerals for small companies (§ 266 (1) HGB), letters "
             "only and the eight items of § 275 (5) HGB for micro companies.")
    om_de_pl_method = fields.Selection(
        [('nature', 'Nature of Expense Method (Gesamtkostenverfahren)'),
         ('cost_of_sales', 'Cost of Sales Method (Umsatzkostenverfahren)')],
        string='Income Statement Method', default='nature', required=True,
        help="§ 275 (2) HGB: the expenses by their nature (materials, personnel, depreciation...). § 275 (3) HGB: "
             "the expenses by function (cost of sales, selling, administration), as the Cost of Sales Mapping "
             "spreads them.")

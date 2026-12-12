from odoo import fields, models


class AccountTaxClosingWizard(models.TransientModel):
    _inherit = 'account.tax.closing.wizard'

    # opened from a dynamic report: what the report left out that the closing takes
    odr_report_warning = fields.Char(string='Report Warning', readonly=True)

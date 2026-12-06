from odoo import fields, models

# Reasons for exemption of the PINT AE code list (articles of the UAE VAT executive regulation).
AE_TAX_EXEMPTION_CODES = [
    ('DL8.46.1', "DL8.46.1 - UAE: certain financial services"),
    ('DL8.46.2', "DL8.46.2 - UAE: supply of residential units (lease or sale)"),
    ('DL8.46.3', "DL8.46.3 - UAE: bare land"),
    ('DL8.46.4', "DL8.46.4 - UAE: local passenger transport"),
]


class AccountTax(models.Model):
    _inherit = 'account.tax'

    ubl_cii_tax_exemption_reason_code = fields.Selection(
        selection_add=AE_TAX_EXEMPTION_CODES,
        ondelete={code: 'set null' for code, _label in AE_TAX_EXEMPTION_CODES},
    )

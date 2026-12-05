from odoo import models
from odoo.addons.account.models.chart_template import template

# PINT AE VAT category of the taxes of the UAE chart (codes S, Z, E, O, AE of the PINT AE code list). The UAE chart
# has no out of scope tax: one created by the user gets the category O on the tax form.
AE_TAX_CATEGORY_CODES = {
    'uae_sale_tax_5_dubai': 'S',
    'uae_sale_tax_5_abu_dhabi': 'S',
    'uae_sale_tax_5_sharjah': 'S',
    'uae_sale_tax_5_ajman': 'S',
    'uae_sale_tax_5_umm_al_quwain': 'S',
    'uae_sale_tax_5_ras_al_khaima': 'S',
    'uae_sale_tax_5_fujairah': 'S',
    'uae_sale_tax_tourist_refund': 'S',
    'uae_sale_tax_0': 'Z',
    'uae_export_tax': 'Z',
    'uae_sale_tax_exempted': 'E',
    'uae_sale_tax_reverse_charge_dubai': 'AE',
    'uae_sale_tax_reverse_charge_abu_dhabi': 'AE',
    'uae_sale_tax_reverse_charge_sharjah': 'AE',
    'uae_sale_tax_reverse_charge_ajman': 'AE',
    'uae_sale_tax_reverse_charge_umm_al_quwain': 'AE',
    'uae_sale_tax_reverse_charge_ras_al_khaima': 'AE',
    'uae_sale_tax_reverse_charge_fujairah': 'AE',
    'uae_purchase_tax_5': 'S',
    'uae_purchase_tax_0': 'Z',
    'uae_purchase_tax_exempted': 'E',
    'uae_purchase_tax_reverse_charge': 'AE',
}


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    @template('ae', 'account.tax')
    def _get_ae_einvoice_account_tax(self):
        return {
            xmlid: {'ubl_cii_tax_category_code': code}
            for xmlid, code in AE_TAX_CATEGORY_CODES.items()
        }

    def _om_ae_set_tax_category_codes(self):
        """Fill the PINT AE VAT category of the UAE taxes of the companies already using the UAE chart.
        A category already chosen by the user is kept."""
        companies = self.env['res.company'].sudo().search([('chart_template', '=', 'ae')])
        for company in companies:
            chart = self.sudo().with_company(company)
            for xmlid, code in AE_TAX_CATEGORY_CODES.items():
                tax = chart.ref(xmlid, raise_if_not_found=False)
                if tax and not tax.ubl_cii_tax_category_code:
                    tax.ubl_cii_tax_category_code = code

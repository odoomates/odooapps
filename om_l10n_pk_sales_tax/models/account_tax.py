from odoo import api, fields, models

# the boxes of the sales tax return a tax can go to
BOXES = [
    ('out_standard', 'Sales at the standard rate'),
    ('out_reduced', 'Sales at reduced rates'),
    ('out_other', 'Sales at other rates (SRO)'),
    ('out_retail', 'Sales at retail price (Third Schedule)'),
    ('out_zero', 'Zero-rated sales'),
    ('out_exempt', 'Exempt sales'),
    ('out_further', 'Further tax'),
    ('out_extra', 'Extra tax'),
    ('swht_customer', 'Sales tax withheld by buyers'),
    ('in_standard', 'Purchases with input tax'),
    ('in_retail', 'Purchases at retail price (Third Schedule)'),
    ('in_capital', 'Input tax on capital goods'),
    ('in_exempt', 'Zero-rated and exempt purchases'),
    ('wh_agent', 'Sales tax withheld as withholding agent'),
]
# the taxes of the Pakistani chart of accounts of Odoo, by their template id (the part of the xml id after the
# company); the income tax withheld by customers (ITWHT) is no sales tax: in no box
TEMPLATE_BOXES = {
    'pk_sales_tax_gst_18': 'out_standard',
    'pk_sales_tax_gst_5_rr': 'out_reduced',
    'pk_sales_tax_gst_25': 'out_other',
    'pk_sales_tax_gst_18_3rd': 'out_retail',
    'pk_sales_tax_0': 'out_zero',
    'pk_sales_tax_0_ext': 'out_exempt',
    'pk_sales_tax_gst_ft_4': 'out_further',
    'pk_sales_tax_swht_1_10th': 'swht_customer',
    'pk_sales_tax_itwht_5': False,
    'pk_purchase_tax_gst_18': 'in_standard',
    'pk_purchase_tax_gst_18_3rd': 'in_retail',
    'pk_purchase_tax_0': 'in_exempt',
    'pk_purchase_tax_0_ext': 'in_exempt',
}
STANDARD_RATE = 18.0


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_pk_st_box = fields.Selection(
        BOXES, string='Sales Tax Return Box (Pakistan)', compute='_compute_om_pk_st_box', store=True, readonly=False,
        help="Where the tax goes in the Pakistani sales tax return. Set from the tax of the chart of accounts it comes "
             "from, else from its type, rate and the further tax flag; change it for taxes of your own. Empty: the "
             "tax is not in the return (income tax withholding).")

    @api.depends('type_tax_use', 'amount', 'amount_type', 'is_withholding_tax', 'l10n_pk_is_further_tax',
                 'country_id')
    def _compute_om_pk_st_box(self):
        templates = self._om_pk_template_names()
        for tax in self:
            tax.om_pk_st_box = tax._om_pk_default_box(templates.get(tax.id))

    def _om_pk_template_names(self):
        """{tax id: template id} of the taxes created from a chart template (xml id account.<company>_<template>)."""
        names = {}
        ids = [tax_id for tax_id in self.ids if isinstance(tax_id, int)]
        if ids:
            for data in self.env['ir.model.data'].sudo().search_fetch(
                    [('model', '=', 'account.tax'), ('module', '=', 'account'), ('res_id', 'in', ids)],
                    ['name', 'res_id']):
                prefix, _sep, template = data.name.partition('_')
                if prefix.isdigit() and template:
                    names[data.res_id] = template
        return names

    def _om_pk_default_box(self, template=None):
        """The box of a tax: the one of its template, else by its type, rate and the further tax flag."""
        self.ensure_one()
        if self.country_id.code != 'PK':
            return False
        if template in TEMPLATE_BOXES:
            return TEMPLATE_BOXES[template]
        if self.is_withholding_tax or self.amount_type == 'group':
            return False
        if self.type_tax_use == 'sale':
            if self.l10n_pk_is_further_tax:
                return 'out_further'
            if self.amount_type == 'code':
                return 'out_retail'
            if not self.amount:
                return 'out_zero'
            if self.amount == STANDARD_RATE:
                return 'out_standard'
            return 'out_reduced' if self.amount < STANDARD_RATE else 'out_other'
        if self.type_tax_use == 'purchase':
            if self.amount_type == 'code':
                return 'in_retail'
            return 'in_standard' if self.amount else 'in_exempt'
        return False

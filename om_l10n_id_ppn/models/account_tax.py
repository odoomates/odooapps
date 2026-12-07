from odoo import api, fields, models

# the boxes of the SPT Masa PPN a tax can go to
BOXES = [
    ('out_taxable', 'Domestic deliveries'),
    ('out_export', 'Exports'),
    ('out_not_collected', 'VAT not collected (code 07)'),
    ('out_exempt', 'VAT exempt (code 08)'),
    ('out_by_collector', 'VAT collected by the VAT collector'),
    ('out_stlg', 'Luxury goods sales tax (PPnBM)'),
    ('out_stlg_by_collector', 'PPnBM collected by the VAT collector'),
    ('in_domestic', 'Domestic purchases'),
    ('in_import', 'Imports and foreign services'),
    ('in_not_creditable', 'Input VAT not creditable'),
    ('in_exempt', 'Exempt and zero-rated purchases'),
    ('in_stlg', 'PPnBM on purchases'),
]
# the taxes of the Indonesian chart of accounts of Odoo, by their template id (the part of the xml id after the
# company). The groups of a VAT collector (Pemungut PPN) put the tax base of the invoice line in the box of their
# VAT; their children split the VAT into the part charged and the part the collector keeps.
TEMPLATE_BOXES = {
    'tax_ST4': 'out_taxable',
    'tax_ST3': 'out_taxable',
    'tax_ST1': 'out_taxable',
    'tax_luxury_sales': 'out_stlg',
    'tax_ST0': 'out_not_collected',
    'tax_ST7': 'out_export',
    'tax_ST2': 'out_exempt',
    'tax_pemungut_ppn': 'out_taxable',
    'tax_luxury_pemungut_ppn': 'out_taxable',
    'tax_stlg_pemungut_ppn': 'out_stlg',
    'tax_wapu': 'out_by_collector',
    'tax_luxury_wapu': 'out_by_collector',
    'tax_sltg_wapu': 'out_stlg_by_collector',
    'tax_PT4': 'in_domestic',
    'tax_PT3': 'in_domestic',
    'tax_PT1': 'in_domestic',
    'tax_PT7': 'in_import',
    'tax_PT6': 'in_not_creditable',
    'tax_PT2': 'in_exempt',
    'tax_PT0': 'in_exempt',
    'tax_PT5': 'in_stlg',
}
# the tax groups of the chart: (box of a sales tax, box of a purchase tax), for the taxes of your own
GROUP_BOXES = {
    'l10n_id_tax_group_non_luxury_goods': ('out_taxable', 'in_domestic'),
    'l10n_id_tax_group_luxury_goods': ('out_taxable', 'in_domestic'),
    'l10n_id_tax_group_0': ('out_not_collected', 'in_exempt'),
    'l10n_id_tax_group_exempt': ('out_exempt', 'in_exempt'),
    'l10n_id_tax_group_stlg': ('out_stlg', 'in_stlg'),
    'l10n_id_tax_group_vat_collector': ('out_by_collector', False),
}


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_id_ppn_box = fields.Selection(
        BOXES, string='SPT Masa PPN Box (Indonesia)', compute='_compute_om_id_ppn_box', store=True,
        readonly=False,
        help="Where the tax goes in the Indonesian VAT return (SPT Masa PPN). Set from the tax of the chart of "
             "accounts it comes from, else from its tax group and type; change it for taxes of your own. Empty: "
             "the tax is not in the return (income tax withholding).")

    @api.depends('type_tax_use', 'amount', 'amount_type', 'tax_group_id', 'country_id')
    def _compute_om_id_ppn_box(self):
        names = self._om_id_template_names(self)
        group_names = self._om_id_template_names(self.tax_group_id, 'account.tax.group')
        for tax in self:
            tax.om_id_ppn_box = tax._om_id_default_box(names.get(tax.id), group_names.get(tax.tax_group_id.id))

    @api.model
    def _om_id_template_names(self, records, model='account.tax'):
        """{record id: template id} of the records created from a chart template (xml id
        account.<company>_<template>)."""
        names = {}
        ids = [record_id for record_id in records.ids if isinstance(record_id, int)]
        if ids:
            for data in self.env['ir.model.data'].sudo().search_fetch(
                    [('model', '=', model), ('module', '=', 'account'), ('res_id', 'in', ids)], ['name', 'res_id']):
                prefix, _sep, template = data.name.partition('_')
                if prefix.isdigit() and template:
                    names[data.res_id] = template
        return names

    def _om_id_default_box(self, template=None, group=None):
        """The box of a tax: the one of its template, else by its tax group and type."""
        self.ensure_one()
        if self.country_id.code != 'ID':
            return False
        if template in TEMPLATE_BOXES:
            return TEMPLATE_BOXES[template]
        if self.is_withholding_tax or self.type_tax_use not in ('sale', 'purchase', 'none'):
            return False
        sale, purchase = GROUP_BOXES.get(group, ('out_taxable', 'in_domestic'))
        if self.type_tax_use == 'none':
            # the children of a VAT collector group: the part of the VAT the collector keeps
            return sale if group == 'l10n_id_tax_group_vat_collector' else False
        if self.type_tax_use == 'sale':
            if group == 'l10n_id_tax_group_vat_collector' and self.amount_type == 'group':
                return 'out_taxable'
            return sale
        if not self.amount and purchase == 'in_domestic':
            return 'in_exempt'
        return purchase

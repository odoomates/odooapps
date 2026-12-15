from collections import defaultdict

from odoo import api, fields, models
from odoo.fields import Domain

from .form65 import KINDS, PURCHASE_KINDS, SALE_KINDS

# grids of the Hungarian tax report (l10n_hu) -> what the tax is on the form
SALE_TAGS = {
    'A60S_goods': 'eu_goods', 'A60S_services': 'eu_service', 'A60B': 'eu_intermediary',
    'A60K': 'eu_goods_represented', 'A60R': 'eu_goods_represented', 'A60V': 'eu_goods', 'A60C': 'eu_goods',
    'base_pay_27': 'domestic', 'base_pay_18': 'domestic', 'base_pay_5': 'domestic',
    'base_pay_exempt_property': 'exempt', 'base_pay_exempt_tax': 'none', 'base_pay_exempt': 'none',
}
PURCHASE_TAGS = {
    'A60P_goods': 'eu_goods', 'A60P_services': 'eu_service', 'A60B_P': 'eu_intermediary', 'A60C_P': 'eu_final',
    'A60K_P': 'eu_goods', 'A60R_P': 'eu_goods', 'A60V_P': 'eu_goods',
    'base_rec_27': 'domestic', 'base_rec_18': 'domestic', 'base_rec_5': 'domestic', 'base_rec_reverse': 'reverse',
    'base_rec_compensation': 'compensation', 'base_rec_exempt_material': 'none', 'base_rec_exempt_tax': 'none',
    'base_rec_exempt': 'none',
}
# NAV tax type of the online invoice (l10n_hu_edi) of the sale taxes the tax report does not tell apart
SALE_TYPES = {
    'KBAUK': 'eu_vehicle', 'DOMESTIC_REVERSE': 'reverse', 'TRAVEL_AGENCY': 'special', 'SECOND_HAND': 'special',
    'ARTWORK': 'special', 'ANTIQUES': 'special', 'EUFAD37': 'eu_service', 'EUFADE': 'eu_service_other',
}


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_hu_vat_kind = fields.Selection(
        selection='_selection_om_hu_vat_kind', string='VAT Return (65) Line',
        help="Hungary: where this tax goes on the VAT return (form 65). Leave empty to follow the tax grids of the "
             "Hungarian localization.")
    om_hu_vat_kind_used = fields.Selection(
        selection='_selection_om_hu_vat_kind', string='VAT Return (65) Line Used',
        compute='_compute_om_hu_vat_kind_used')

    @api.model
    def _selection_om_hu_vat_kind(self):
        return [(kind, self.env._(label)) for kind, label in KINDS.items()]  # pylint: disable=gettext-variable

    @api.depends('om_hu_vat_kind', 'type_tax_use', 'amount', 'tax_scope', 'country_id',
                 'invoice_repartition_line_ids.tag_ids')
    def _compute_om_hu_vat_kind_used(self):
        for tax in self:
            tax.om_hu_vat_kind_used = tax._om_hu_vat_kind()

    def _om_hu_tag_names(self):
        """The grids of an invoice: the credit note of the domestic reverse charge (VF) also has the grid of the
        goods bought in the EU."""
        self.ensure_one()
        return {(name or '').lstrip('+-') for name in
                self.invoice_repartition_line_ids.tag_ids.with_context(lang='en_US').mapped('name')}

    def _om_hu_vat_kind(self):
        """What the tax is on the form: the choice made on the tax, else the one of its grids, else False."""
        self.ensure_one()
        allowed = SALE_KINDS if self.type_tax_use == 'sale' else PURCHASE_KINDS
        if self.om_hu_vat_kind:
            return self.om_hu_vat_kind if self.om_hu_vat_kind in allowed else False
        if self.country_id.code != 'HU' or self.type_tax_use not in ('sale', 'purchase'):
            return False
        names = self._om_hu_tag_names()
        if self.type_tax_use == 'sale':
            nav_type = self['l10n_hu_tax_type'] if 'l10n_hu_tax_type' in self._fields else False
            if nav_type in SALE_TYPES:
                return SALE_TYPES[nav_type]
            if 'base_pay_exports' in names:
                return 'outside_service' if self.tax_scope == 'service' else 'export'
            return next((kind for name, kind in SALE_TAGS.items() if name in names), False)
        xml_id = self.get_external_id().get(self.id, '')
        kind = next((kind for name, kind in PURCHASE_TAGS.items() if name in names), False)
        if kind:
            return 'asset' if kind == 'domestic' and xml_id.endswith('_V27TE') else kind
        if 'base_rec_import' in names:
            if not self.amount:
                # the invoice of the supplier: the import is in the assessment of the customs authority
                return 'none'
            return 'import_self' if self._om_hu_is_self_assessed() else 'import_assessed'
        if 'base_rec_intra' in names:
            if not self.amount:
                return 'eu_exempt'
            if xml_id.endswith('_VEU27TE'):
                return 'eu_asset'
            return 'eu_service_other' if self.tax_scope == 'service' else 'eu_goods'
        return False

    def _om_hu_is_self_assessed(self):
        """The customer owes the tax: the tax has a line for the tax payable and one for the deduction."""
        self.ensure_one()
        return any(line.factor_percent < 0 for line in self.invoice_repartition_line_ids
                   if line.repartition_type == 'tax')

    def _om_hu_deductible_share(self):
        """The share of the tax that is deductible: its lines taken in the Tax Closing, without the tax payable."""
        self.ensure_one()
        lines = self.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == 'tax' and line.factor_percent > 0)
        total = sum(lines.mapped('factor_percent'))
        if not total:
            return 1.0
        return sum(line.factor_percent for line in lines if line._om_hu_is_deductible()) / total

    @api.model
    def _om_hu_tax_items(self, company, date_from, date_to):
        """The posted journal items of a period that carry a Hungarian tax: {(move, tax): {'base': items, 'tax':
        items}}. A cash basis tax counts in the entries of its payments."""
        MoveLine = self.env['account.move.line']
        items = MoveLine.search(Domain([
            ('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
            ('date', '>=', date_from), ('date', '<=', date_to),
            '|', ('tax_ids', '!=', False), ('tax_line_id', '!=', False),
        ]) & MoveLine._get_tax_exigible_domain(), order='date, move_id, id')
        groups = defaultdict(lambda: {'base': MoveLine, 'tax': MoveLine})

        def counts(item, tax):
            return tax.country_id.code == 'HU' and tax.type_tax_use in ('sale', 'purchase') and (
                tax.tax_exigibility != 'on_payment' or item.move_id.always_tax_exigible
                or item.move_id.tax_cash_basis_rec_id)

        for item in items:
            for tax in item.tax_ids.flatten_taxes_hierarchy():
                if counts(item, tax):
                    groups[(item.move_id, tax)]['base'] |= item
            if item.tax_line_id and counts(item, item.tax_line_id):
                groups[(item.move_id, item.tax_line_id)]['tax'] |= item
        return groups


class AccountTaxRepartitionLine(models.Model):
    _inherit = 'account.tax.repartition.line'

    def _om_hu_is_deductible(self):
        self.ensure_one()
        return self.use_in_tax_closing or bool(self.tag_ids)

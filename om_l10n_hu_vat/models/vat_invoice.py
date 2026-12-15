"""The purchase invoices of the summary reports per supplier (2665M): every invoice of a Hungarian supplier whose tax
is deducted in the period (sheet 02) and the corrections of such invoices (sheet 02-K)."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError


KINDS = ('domestic', 'asset')
DEDUCTED = {5: 'deducted_5', 18: 'deducted_18', 27: 'deducted_27'}


class OmL10nHuVatInvoice(models.Model):
    _name = 'om.l10n.hu.vat.invoice'
    _description = 'Purchase Invoice of the Hungarian VAT Return (2665M)'
    _order = 'return_id, partner_number, sheet, sequence, id'
    _rec_name = 'number'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.hu.vat', string='Return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    sequence = fields.Integer()
    partner_id = fields.Many2one('res.partner', string='Supplier', ondelete='restrict')
    partner_number = fields.Char(string='Tax Number', help="The first eight digits of the tax number, or of the group "
                                                           "tax number of a member of a VAT group.")
    move_id = fields.Many2one('account.move', string='Vendor Bill', required=True, ondelete='cascade')
    sheet = fields.Selection([('02', '02 - Invoices'), ('02K', '02-K - Corrections')], required=True)
    row_type = fields.Selection(
        [('E', 'E - Original invoice'), ('KT', 'KT - Correction of the period')], string='Type',
        help="Corrections only. The original invoice is repeated before its corrections and is not in the totals.")
    number = fields.Char(string='Invoice Number')
    origin_number = fields.Char(string='Original Invoice')
    issue_date = fields.Date()
    delivery_date = fields.Date(string='Date of Supply')
    base = fields.Monetary(string='Base')
    tax = fields.Monetary(string='VAT')
    deducted_5 = fields.Monetary(string='Deducted 5%', help="Filled in by choice.")
    deducted_18 = fields.Monetary(string='Deducted 18%', help="Filled in by choice.")
    deducted_27 = fields.Monetary(string='Deducted 27%', help="Filled in by choice.")

    @api.model_create_multi
    def create(self, vals_list):
        if vals_list and not self.env.context.get('om_tax_return_compute'):
            raise UserError(self.env._("The invoices come from the computation of the return."))
        return super().create(vals_list)

    @api.model
    def _hu_partner_number(self, partner):
        partner = partner.commercial_partner_id
        group = partner['l10n_hu_group_vat'] if 'l10n_hu_group_vat' in partner._fields else False
        digits = ''.join(char for char in (group or partner.vat or '') if char.isdigit())
        if not group and partner.vat and partner.vat[:2].isalpha() and not partner.vat.upper().startswith('HU'):
            return ''
        return digits[:8]

    @api.model
    def _hu_amounts(self, move):
        """(base, tax) of the domestic VAT of an invoice, in HUF: the whole tax charged, deducted or not."""
        base = tax_amount = 0.0
        for line in move.line_ids:
            if any(tax.amount and tax.om_hu_vat_kind_used in KINDS for tax in line.tax_ids.flatten_taxes_hierarchy()):
                base += line.balance
            if line.tax_line_id and line.tax_line_id.om_hu_vat_kind_used in KINDS:
                tax_amount += line.balance
        return base, tax_amount

    @api.model
    def _hu_prepare(self, vat_return):
        """The values of the rows of a return. An invoice of a cash basis tax is reported when it is paid."""
        deducted = defaultdict(lambda: defaultdict(float))
        for (move, tax), items in vat_return._hu_tax_items().items():
            if tax.type_tax_use != 'purchase' or not tax.amount or tax.om_hu_vat_kind_used not in KINDS \
                    or tax.amount not in DEDUCTED:
                continue
            amount = sum(item.balance for item in items['tax'] if item.tax_repartition_line_id._om_hu_is_deductible())
            if amount:
                deducted[move.tax_cash_basis_origin_move_id or move][DEDUCTED[tax.amount]] += amount
        rows = []
        originals = set()
        currency = vat_return.currency_id

        def row(move, sheet, row_type, values):
            base, tax = self._hu_amounts(move)
            rows.append({
                'return_id': vat_return.id, 'sequence': len(rows) + 1, 'partner_id': move.commercial_partner_id.id,
                'partner_number': self._hu_partner_number(move.commercial_partner_id), 'move_id': move.id,
                'sheet': sheet, 'row_type': row_type, 'number': move.ref,
                'origin_number': move.reversed_entry_id.ref if row_type == 'KT' else False,
                'issue_date': move.invoice_date or move.date,
                'delivery_date': move.delivery_date or move.invoice_date or move.date,
                'base': currency.round(base), 'tax': currency.round(tax),
                **{field: currency.round(value) for field, value in values.items()}})

        for move, values in sorted(deducted.items(), key=lambda item: (item[0].date, item[0].id)):
            if sum(values.values()) > 0:
                row(move, '02', False, values)
                continue
            origin = move.reversed_entry_id
            if origin and origin not in originals:
                originals.add(origin)
                row(origin, '02K', 'E', {})
            row(move, '02K', 'KT', values)
        return rows

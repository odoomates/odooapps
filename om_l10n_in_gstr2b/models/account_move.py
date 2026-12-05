from odoo import api, fields, models

from . import gstr2b_file
from .gstr2b import STATUSES

GST_TYPES = ('igst', 'cgst', 'sgst', 'cess')


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_itc_claim_date = fields.Date(
        string='ITC Claim Period', copy=False, tracking=True, index='btree_not_null',
        help="First day of the GSTR-3B period in which the input tax credit of this bill is claimed. Set when a "
             "GSTR-2B reconciliation is done; empty bills are looked for again in the next GSTR-2B.")
    om_gstr2b_line_ids = fields.One2many('om.l10n.in.gstr2b.line', 'move_id', string='GSTR-2B Documents')
    om_gstr2b_status = fields.Selection(
        selection=STATUSES,
        string='GSTR-2B Status', compute='_compute_om_gstr2b_status')

    @api.depends('om_gstr2b_line_ids.status')
    def _compute_om_gstr2b_status(self):
        for move in self:
            # the status only, also for users who cannot open the reconciliations
            lines = move.sudo().om_gstr2b_line_ids.sorted(lambda l: (l.reconciliation_id.date_from, l.id))
            move.om_gstr2b_status = lines[-1:].status or False

    # ------------------------------------------------------------------
    # Values compared with the GSTR-2B
    # ------------------------------------------------------------------

    def _om_gstr2b_gstin(self):
        self.ensure_one()
        return self.commercial_partner_id.vat or ''

    def _om_gstr2b_side(self):
        self.ensure_one()
        return 'credit' if self.move_type == 'in_refund' else 'invoice'

    def _om_gstr2b_is_import(self):
        self.ensure_one()
        partner = self.commercial_partner_id
        return self.l10n_in_gst_treatment == 'overseas' or bool(partner.country_id and partner.country_id.code != 'IN')

    def _om_gstr2b_expected(self):
        """A bill whose supplier reports it to the portal: GST on it, from a registered supplier (GSTIN) or an
        import."""
        self.ensure_one()
        if not (self._om_gstr2b_is_import() or gstr2b_file.GSTIN_RE.match(
                gstr2b_file.normalize_gstin(self._om_gstr2b_gstin()))):
            return False
        return any(line.tax_line_id.l10n_in_gst_tax_type in GST_TYPES for line in self.line_ids)

    def _om_gstr2b_keys(self):
        """Index keys (GSTIN, normalised number, side) of the bill: the vendor reference, for imports also the
        number of the bill of entry."""
        self.ensure_one()
        side = self._om_gstr2b_side()
        numbers = [self.ref]
        if self._om_gstr2b_is_import():
            numbers.append(self.l10n_in_shipping_bill_number)
        gstin = gstr2b_file.normalize_gstin(self._om_gstr2b_gstin())
        keys = []
        for number in numbers:
            norm = gstr2b_file.normalize_number(number)
            if norm:
                keys.append((gstin, norm, side))
                if self._om_gstr2b_is_import():
                    keys.append(('', norm, side))
        return keys

    def _om_gstr2b_amounts(self):
        """Taxable value and GST amounts of the bill in company currency, positive (as in the GSTR-2B). Reverse
        charge taxes count once: their credit side (positive repartition)."""
        self.ensure_one()
        amounts = dict.fromkeys(('taxable_value', *GST_TYPES), 0.0)
        for line in self.line_ids:
            tax = line.tax_line_id
            if tax and tax.l10n_in_gst_tax_type in GST_TYPES:
                if line.tax_repartition_line_id.factor_percent > 0:
                    amounts[tax.l10n_in_gst_tax_type] += abs(line.balance)
            elif line.display_type == 'product' and any(
                    t.l10n_in_gst_tax_type in GST_TYPES or t.children_tax_ids.filtered(
                        lambda c: c.l10n_in_gst_tax_type in GST_TYPES) for t in line.tax_ids):
                amounts['taxable_value'] += -line.balance if self.move_type == 'in_refund' else line.balance
        return {key: round(abs(value), 2) for key, value in amounts.items()}

    def _om_gstr2b_book_values(self):
        """Values of a line 'missing in 2B' for this bill."""
        self.ensure_one()
        amounts = self._om_gstr2b_amounts()
        partner = self.commercial_partner_id
        return {
            'partner_id': partner.id,
            'supplier_gstin': gstr2b_file.normalize_gstin(partner.vat) or False,
            'supplier_name': partner.name,
            'doc_type': 'credit' if self.move_type == 'in_refund' else (
                'debit' if self.debit_origin_id else 'invoice'),
            'document_number': self.ref or False,
            'document_date': self.invoice_date,
            'bill_date': self.invoice_date,
            'bill_number': self.ref or False,
            **{'bill_%s' % key: value for key, value in amounts.items()},
        }

    def action_om_gstr2b_documents(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("GSTR-2B"),
            'res_model': 'om.l10n.in.gstr2b.line',
            'view_mode': 'list,form',
            'domain': [('move_id', '=', self.id)],
        }

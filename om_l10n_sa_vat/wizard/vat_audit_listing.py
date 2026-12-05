from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_l10n_sa_vat.models import vat_file

MOVE_TYPES = {
    'out_invoice': 'Invoice', 'out_refund': 'Credit Note', 'in_invoice': 'Bill', 'in_refund': 'Refund',
}


class SaVatAuditListing(models.TransientModel):
    _name = 'om.l10n.sa.vat.audit.listing'
    _description = 'Saudi VAT Audit Listing'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    date_from = fields.Date(required=True, default=lambda self: fields.Date.context_today(self).replace(
        month=1, day=1) - relativedelta(years=1))
    date_to = fields.Date(required=True, default=lambda self: fields.Date.context_today(self).replace(
        month=1, day=1) - relativedelta(days=1))
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=False)
    xlsx_filename = fields.Char(readonly=True)

    @api.model
    def _om_row(self, move):
        partner = move.commercial_partner_id
        origin = move.reversed_entry_id or ('debit_origin_id' in move._fields and move.debit_origin_id)
        sign = -1 if move.move_type in ('out_refund', 'in_refund') else 1
        return {
            'date': move.invoice_date or move.date, 'number': move.name or '',
            'type': MOVE_TYPES.get(move.move_type, move.move_type), 'partner': partner.name or '',
            'partner_vat': partner.vat or '', 'country': partner.country_id.code or '', 'ref': move.ref or '',
            'invoice_type': dict(move._fields['l10n_sa_invoice_type']._description_selection(self.env)).get(
                move.l10n_sa_invoice_type, '') if move.l10n_sa_invoice_type else '',
            'untaxed': sign * abs(move.amount_untaxed_signed), 'tax': sign * abs(move.amount_tax_signed),
            'total': sign * abs(move.amount_total_signed), 'currency': move.currency_id.name,
            'origin': origin.name if origin else '',
        }

    def _om_data(self):
        self.ensure_one()
        moves = self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id), ('state', '=', 'posted'),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to),
            ('move_type', 'in', tuple(MOVE_TYPES)),
        ], order='date, name, id')
        return {
            'company': self.company_id.name, 'vat': self.company_id.vat or '',
            'date_from': self.date_from, 'date_to': self.date_to,
            'sales': [self._om_row(move) for move in moves if move.is_sale_document()],
            'purchases': [self._om_row(move) for move in moves if move.is_purchase_document()],
        }

    def action_generate(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("The start date is after the end date."))
        filename = 'VAT_Audit_Listing_%s_%s_%s.xlsx' % (
            self.company_id.vat or self.company_id.id, self.date_from.strftime('%Y%m%d'),
            self.date_to.strftime('%Y%m%d'))
        self.write({'xlsx_file': BinaryBytes(vat_file.build_audit_xlsx(self._om_data()), filename),
                    'xlsx_filename': filename})
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
            'target': 'new', 'name': _("VAT Audit Listing"),
        }

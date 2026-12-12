"""A document of the purchase and sales register of the SII (Registro de Compras y Ventas, RCV) and its reconciliation
with the posted documents of Odoo.

The key of a document is (issuer RUT, document type code, folio): for a purchase the issuer is the vendor, for a sale
the company itself. The amounts (net, exempt, VAT, total) are compared as a check only: a difference is flagged, the
document stays matched to its key.

The fields of a document of Odoo the reconciliation reads (Odoo Community unless said otherwise):

* document type code: ``l10n_latam_document_type_id.code`` (l10n_latam_invoice_document);
* folio: ``l10n_latam_document_number`` (l10n_latam_invoice_document);
* issuer and receiver RUT: ``commercial_partner_id.vat`` and ``company_id.vat`` (base, RUT format of l10n_cl);
* issue date: ``invoice_date`` (account);
* SII reception date: ``om_cl_sii_reception_date`` (this module);
* net, exempt and VAT amounts: ``_l10n_cl_get_amounts()`` of l10n_cl (``subtotal_amount_taxable``,
  ``subtotal_amount_exempt``, ``vat_amount``, ``total_amount``, in the currency of the company).

A pending purchase can be accepted or claimed within 8 days of its reception by the SII (Ley 19.983, article 3); after
that it counts as accepted.
"""
from datetime import timedelta

from odoo import api, fields, models

KINDS = [('purchase', 'Purchases'), ('sale', 'Sales')]
SII_STATES = [('registered', 'Registered'), ('pending', 'Pending'), ('claimed', 'Claimed'),
              ('not_included', 'Not Included')]
PURCHASE_TYPES = [('business', 'Business'), ('fixed_asset', 'Fixed Asset'), ('common_use', 'Common-use VAT'),
                  ('not_recoverable', 'Non-recoverable VAT'), ('supermarket', 'Supermarket')]
MATCH_STATES = [('matched', 'Matched'), ('difference', 'Amount Difference'), ('sii_only', 'Only in the SII'),
                ('books_only', 'Only in the Books')]
# the sales documents the SII register shows as monthly summaries
SUMMARY_TYPES = {'35', '38', '39', '41', '48'}
# the boletas de honorarios received are not in the purchase register (they have their own register at the SII)
NOT_IN_PURCHASES = {'70', '71'}
DEADLINE_DAYS = 8
SALE_MOVE_TYPES = ('out_invoice', 'out_refund', 'out_receipt')
PURCHASE_MOVE_TYPES = ('in_invoice', 'in_refund', 'in_receipt')


def normalize_vat(vat):
    """A RUT without dots, dash, country prefix or leading zeros, check digit upper case: '76.086.428-5' ->
    '760864285'."""
    vat = ''.join(char for char in (vat or '').upper() if char.isalnum())
    if vat.startswith('CL') and len(vat) > 2:
        vat = vat[2:]
    return vat.lstrip('0')


def normalize_folio(folio):
    folio = ''.join(char for char in str(folio or '') if char.isalnum())
    return folio.lstrip('0') or ('0' if folio else '')


class OmL10nClRcvLine(models.Model):
    _name = 'om.l10n.cl.rcv.line'
    _description = 'Chile RCV Document'
    _order = 'period desc, kind, issue_date, id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, index=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    kind = fields.Selection(KINDS, string='Register', required=True)
    period = fields.Date(required=True, index=True, help="First day of the month of the register.")
    sii_state = fields.Selection(SII_STATES, string='SII Status', default='registered')
    purchase_type = fields.Selection(PURCHASE_TYPES, help="How the VAT of the purchase counts in the F29.")
    document_type_code = fields.Char()
    document_type_id = fields.Many2one('l10n_latam.document.type', compute='_compute_document_type_id', store=True)
    folio = fields.Char()
    issuer_vat = fields.Char(string='Issuer RUT')
    receiver_vat = fields.Char(string='Receiver RUT')
    partner_name = fields.Char(string='Name')
    partner_id = fields.Many2one('res.partner')
    issue_date = fields.Date()
    reception_date = fields.Date(string='SII Reception Date')
    ack_date = fields.Date(string='Acknowledgement Date')
    net_amount = fields.Monetary(string='Net')
    exempt_amount = fields.Monetary(string='Exempt')
    vat_amount = fields.Monetary(string='VAT')
    non_recoverable_vat = fields.Monetary(string='Non-recoverable VAT')
    common_use_vat = fields.Monetary(string='Common-use VAT')
    fixed_asset_vat = fields.Monetary(string='Fixed Asset VAT')
    total_amount = fields.Monetary(string='Total')
    is_summary = fields.Boolean(string='Summary', help="A monthly summary of boletas, not one document.")
    document_count = fields.Integer(string='Documents', default=1)
    move_id = fields.Many2one('account.move', string='Document in Odoo', index='btree_not_null', ondelete='set null',
                              check_company=True)
    match_state = fields.Selection(MATCH_STATES, string='Reconciliation', index=True)
    books_total = fields.Monetary(string='Total in the Books')
    difference = fields.Monetary(help="Total of the register less the total in the books.")
    difference_note = fields.Char(string='Differences')
    deadline = fields.Date(string='Deadline to Accept or Claim', compute='_compute_deadline', store=True,
                           help="8 days from the reception by the SII; after it, the invoice counts as accepted.")
    deadline_status = fields.Selection([('open', 'Open'), ('soon', 'Due Soon'), ('passed', 'Passed')],
                                       compute='_compute_deadline_status')

    @api.depends('document_type_code')
    def _compute_document_type_id(self):
        country = self.env.ref('base.cl')
        types = {doc.code: doc for doc in self.env['l10n_latam.document.type'].with_context(active_test=False).search(
            [('country_id', '=', country.id), ('code', 'in', list(set(self.mapped('document_type_code'))))])}
        for line in self:
            line.document_type_id = types.get(line.document_type_code or '', False)

    @api.depends('kind', 'reception_date', 'sii_state')
    def _compute_deadline(self):
        for line in self:
            line.deadline = (line.reception_date + timedelta(days=DEADLINE_DAYS)
                             if line.kind == 'purchase' and line.reception_date else False)

    @api.depends('deadline', 'sii_state')
    def _compute_deadline_status(self):
        today = fields.Date.context_today(self)
        for line in self:
            if line.sii_state != 'pending' or not line.deadline:
                line.deadline_status = False
            elif today > line.deadline:
                line.deadline_status = 'passed'
            elif (line.deadline - today).days <= 2:
                line.deadline_status = 'soon'
            else:
                line.deadline_status = 'open'

    @api.depends('kind', 'document_type_code', 'folio', 'partner_name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = '%s %s %s' % (line.document_type_code or '', line.folio or '',
                                              line.partner_name or '')

    # ------------------------------------------------------------------
    # Keys and amounts
    # ------------------------------------------------------------------

    def _om_cl_key(self):
        self.ensure_one()
        return (normalize_vat(self.issuer_vat), self.document_type_code or '', normalize_folio(self.folio))

    @api.model
    def _om_cl_move_key(self, move, kind):
        issuer = move.company_id.vat if kind == 'sale' else move.commercial_partner_id.vat
        return (normalize_vat(issuer), move.l10n_latam_document_type_id.code or '',
                normalize_folio(move.l10n_latam_document_number))

    @api.model
    def _om_cl_move_amounts(self, move):
        """{'net', 'exempt', 'vat', 'total'} of a document in company currency, as positive amounts."""
        amounts = move._l10n_cl_get_amounts()
        currency = move.company_id.currency_id
        return {
            'net': currency.round(abs(amounts.get('subtotal_amount_taxable', 0.0))),
            'exempt': currency.round(abs(amounts.get('subtotal_amount_exempt', 0.0))),
            'vat': currency.round(abs(amounts.get('vat_amount', 0.0))),
            'total': currency.round(abs(move.amount_total_signed)),
        }

    def _om_cl_differences(self, amounts):
        """The labels of the amounts of the line that differ from ``amounts`` (those of the books)."""
        self.ensure_one()
        currency = self.currency_id
        labels = {'net': self.env._("net"), 'exempt': self.env._("exempt"), 'vat': self.env._("VAT"),
                  'total': self.env._("total")}
        # the VAT of the document: recoverable, non-recoverable and common-use columns of the register
        vat = abs(self.vat_amount) + abs(self.non_recoverable_vat) + abs(self.common_use_vat)
        mine = {'net': self.net_amount, 'exempt': self.exempt_amount, 'vat': vat, 'total': self.total_amount}
        return [labels[key] for key in ('net', 'exempt', 'vat', 'total')
                if not currency.is_zero(abs(mine[key]) - amounts[key])]

    # ------------------------------------------------------------------
    # Reconciliation
    # ------------------------------------------------------------------

    @api.model
    def _om_cl_reconcile(self, company, period, kind):
        """Reconcile the register of ``company`` for the month ``period`` and the register ``kind`` with the posted
        documents: each line matched on its key (documents of any date), the summaries of boletas compared with the
        documents of their type of the month, and the documents of the month in no line listed as only in the
        books."""
        period = period.replace(day=1)
        month_end = (period + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        move_types = SALE_MOVE_TYPES if kind == 'sale' else PURCHASE_MOVE_TYPES
        domain = [('company_id', 'child_of', company.id), ('kind', '=', kind), ('period', '=', period)]
        self.search(domain + [('match_state', '=', 'books_only')]).unlink()
        lines = self.search(domain)
        Move = self.env['account.move']
        base = [('company_id', 'child_of', company.id), ('state', '=', 'posted'), ('move_type', 'in', move_types),
                ('l10n_latam_document_type_id', '!=', False)]
        keys = {line._om_cl_key() for line in lines if not line.is_summary}
        folios = list({key[2] for key in keys if key[2]})
        candidates = Move.search(base + [('l10n_latam_document_type_id.code', 'in', list({k[1] for k in keys}))]) \
            if folios else Move
        by_key = {}
        for move in candidates:
            by_key.setdefault(self._om_cl_move_key(move, kind), move)
        matched = Move
        for line in lines:
            if line.is_summary:
                line._om_cl_reconcile_summary(company, period, month_end, move_types)
                continue
            move = by_key.get(line._om_cl_key())
            if not move:
                line.write({'move_id': False, 'match_state': 'sii_only', 'books_total': 0.0,
                            'difference': line.total_amount, 'difference_note': False})
                continue
            matched |= move
            amounts = self._om_cl_move_amounts(move)
            differences = line._om_cl_differences(amounts)
            line.write({
                'move_id': move.id, 'books_total': amounts['total'],
                'difference': line.currency_id.round(abs(line.total_amount) - amounts['total']),
                'match_state': 'difference' if differences else 'matched',
                'difference_note': ', '.join(differences) or False,
                'partner_id': line.partner_id.id or move.commercial_partner_id.id,
            })
            if line.reception_date and not move.om_cl_sii_reception_date:
                move.om_cl_sii_reception_date = line.reception_date
        # the documents of the month in no line of the register
        summary_types = set(lines.filtered('is_summary').mapped('document_type_code'))
        books = Move.search(base + [('date', '>=', period), ('date', '<=', month_end)]) - matched
        vals_list = []
        for move in books:
            code = move.l10n_latam_document_type_id.code
            if kind == 'sale' and (code in summary_types or code in SUMMARY_TYPES):
                continue
            if kind == 'purchase' and code in NOT_IN_PURCHASES:
                continue
            amounts = self._om_cl_move_amounts(move)
            vals_list.append({
                'company_id': move.company_id.id, 'kind': kind, 'period': period, 'sii_state': False,
                'document_type_code': code, 'folio': move.l10n_latam_document_number,
                'issuer_vat': move.company_id.vat if kind == 'sale' else move.commercial_partner_id.vat,
                'receiver_vat': move.commercial_partner_id.vat if kind == 'sale' else move.company_id.vat,
                'partner_name': move.commercial_partner_id.name, 'partner_id': move.commercial_partner_id.id,
                'issue_date': move.invoice_date, 'move_id': move.id, 'match_state': 'books_only',
                'books_total': amounts['total'], 'difference': -amounts['total'],
            })
        self.create(vals_list)
        return True

    def _om_cl_reconcile_summary(self, company, period, month_end, move_types):
        """A summary of boletas of the month against the posted documents of its type of the month."""
        self.ensure_one()
        moves = self.env['account.move'].search([
            ('company_id', 'child_of', company.id), ('state', '=', 'posted'), ('move_type', 'in', move_types),
            ('l10n_latam_document_type_id.code', '=', self.document_type_code),
            ('date', '>=', period), ('date', '<=', month_end)])
        currency = self.currency_id
        total = currency.round(sum(abs(move.amount_total_signed) for move in moves))
        difference = currency.round(abs(self.total_amount) - total)
        state = 'matched' if moves and currency.is_zero(difference) else ('difference' if moves else 'sii_only')
        self.write({'move_id': False, 'books_total': total, 'difference': difference, 'match_state': state,
                    'difference_note': self.env._("%(count)s documents in the books", count=len(moves))})

    def action_reconcile_again(self):
        for company, period, kind in {(line.company_id, line.period, line.kind) for line in self}:
            self._om_cl_reconcile(company, period, kind)
        return True

    def action_open_move(self):
        self.ensure_one()
        return self.move_id.get_formview_action() if self.move_id else False

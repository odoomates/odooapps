from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, format_date
from odoo.tools.binary import BinaryBytes

from . import gstr2b_file

STATUSES = [
    ('matched', 'Matched'),
    ('partial', 'Partly Matched'),
    ('missing_books', 'Missing in Books'),
    ('missing_2b', 'Missing in 2B'),
    ('itc_na', 'ITC Not Available'),
    ('reverse_charge', 'Reverse Charge'),
]
SECTIONS = [
    ('b2b', 'B2B'), ('b2ba', 'B2BA'), ('cdnr', 'CDNR'), ('cdnra', 'CDNRA'), ('isd', 'ISD'), ('isda', 'ISDA'),
    ('impg', 'IMPG'), ('impgsez', 'IMPGSEZ'), ('books', 'Books'),
]
DOC_TYPES = [('invoice', 'Invoice'), ('credit', 'Credit Note'), ('debit', 'Debit Note'), ('boe', 'Bill of Entry')]
IMS_ACTIONS = [('no_action', 'No Action'), ('accepted', 'Accepted'), ('rejected', 'Rejected'), ('pending', 'Pending')]
MONTHS = [('%02d' % m, name) for m, name in enumerate(
    ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
     'November', 'December'), start=1)]
AMOUNTS = ('taxable_value', 'igst', 'cgst', 'sgst', 'cess')
# a portal document of these sections is matched with bills on its original number too
AMENDMENTS = ('b2ba', 'cdnra', 'isda')


class Gstr2bReconciliation(models.Model):
    _name = 'om.l10n.in.gstr2b'
    _description = 'GSTR-2B Reconciliation'
    _inherit = ['mail.thread']
    _order = 'year desc, month desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    gstin = fields.Char(
        string='GSTIN', required=True, compute='_compute_gstin', store=True, readonly=False, precompute=True,
        help="GSTIN of the recipient whose GSTR-2B is reconciled: the company or one of its branches.")
    month = fields.Selection(MONTHS, string='Month', required=True, default=lambda self: self._default_month())
    year = fields.Integer(string='Year', required=True, default=lambda self: self._default_year())
    return_period = fields.Char(string='Return Period', compute='_compute_dates', store=True,
                                help="Period as written by the GST portal (MMYYYY).")
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], string='Status', default='draft',
                             required=True, tracking=True)
    amount_tolerance = fields.Monetary(
        string='Amount Tolerance', default=1.0,
        help="Largest difference on the taxable value and on each tax amount for a document to count as matched.")
    date_tolerance = fields.Integer(
        string='Date Tolerance (Days)', default=0,
        help="Largest difference in days between the document date of the supplier and the bill date.")
    carry_forward_from = fields.Date(
        string='Bills From', compute='_compute_carry_forward_from', store=True, readonly=False,
        help="Bills dated from this day that are not claimed yet are looked for in this GSTR-2B; those of earlier "
             "periods that are still missing are carried forward to this period.")
    claim_partial = fields.Boolean(
        string='Claim Partly Matched',
        help="Also set the ITC claim period on the bills of partly matched documents when the period is done.")
    generated_date = fields.Date(string='2B Generated On', readonly=True)
    import_date = fields.Datetime(string='Imported On', readonly=True)
    import_filename = fields.Char(string='Imported File', readonly=True)
    reconcile_date = fields.Datetime(string='Reconciled On', readonly=True)
    line_ids = fields.One2many('om.l10n.in.gstr2b.line', 'reconciliation_id', string='Documents')
    vendor_ids = fields.One2many('om.l10n.in.gstr2b.vendor', 'reconciliation_id', string='Vendor Follow-up')
    ims_file = fields.Binary(string='IMS File', readonly=True, attachment=True, copy=False)
    ims_filename = fields.Char(readonly=True, copy=False)

    # summary (dashboard of the period)
    document_count = fields.Integer(compute='_compute_summary')
    vendor_count = fields.Integer(compute='_compute_summary')
    count_matched = fields.Integer(compute='_compute_summary')
    count_partial = fields.Integer(compute='_compute_summary')
    count_missing_books = fields.Integer(compute='_compute_summary')
    count_missing_2b = fields.Integer(compute='_compute_summary')
    count_itc_na = fields.Integer(compute='_compute_summary')
    count_reverse_charge = fields.Integer(compute='_compute_summary')
    count_carried = fields.Integer(compute='_compute_summary')
    tax_matched = fields.Monetary(compute='_compute_summary')
    tax_partial = fields.Monetary(compute='_compute_summary')
    tax_missing_books = fields.Monetary(compute='_compute_summary')
    tax_missing_2b = fields.Monetary(compute='_compute_summary')
    tax_itc_na = fields.Monetary(compute='_compute_summary')
    tax_reverse_charge = fields.Monetary(compute='_compute_summary')
    tax_carried = fields.Monetary(compute='_compute_summary')
    tax_2b = fields.Monetary(string='Tax in 2B', compute='_compute_summary')
    tax_books = fields.Monetary(string='Tax in Books', compute='_compute_summary')

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, gstin, return_period)', "There is already a GSTR-2B reconciliation for this GSTIN and period.")

    # ------------------------------------------------------------------
    # Defaults and computes
    # ------------------------------------------------------------------

    @api.model
    def _default_month(self):
        return '%02d' % (fields.Date.context_today(self) - relativedelta(months=1)).month

    @api.model
    def _default_year(self):
        return (fields.Date.context_today(self) - relativedelta(months=1)).year

    @api.depends('company_id')
    def _compute_gstin(self):
        for rec in self:
            if not rec.gstin:
                rec.gstin = gstr2b_file.normalize_gstin(rec.company_id.vat) or False

    @api.depends('month', 'year', 'gstin')
    def _compute_name(self):
        for rec in self:
            rec.name = _("GSTR-2B %(month)s/%(year)s %(gstin)s", month=rec.month, year=rec.year, gstin=rec.gstin or '')

    @api.depends('month', 'year')
    def _compute_dates(self):
        for rec in self:
            if rec.month and rec.year:
                start = fields.Date.to_date('%04d-%s-01' % (rec.year, rec.month))
                rec.date_from = start
                rec.date_to = start + relativedelta(months=1, days=-1)
                rec.return_period = gstr2b_file.period_code(rec.month, rec.year)
            else:
                rec.date_from = rec.date_to = rec.return_period = False

    @api.depends('date_from')
    def _compute_carry_forward_from(self):
        for rec in self:
            if rec.date_from and not rec.carry_forward_from:
                rec.carry_forward_from = rec.date_from - relativedelta(months=12)

    @api.depends('line_ids.status', 'line_ids.tax_total', 'line_ids.bill_tax_total', 'line_ids.carried_forward',
                 'vendor_ids.missing_count', 'vendor_ids.partial_count')
    def _compute_summary(self):
        for rec in self:
            counts, taxes = defaultdict(int), defaultdict(float)
            tax_2b = tax_books = 0.0
            for line in rec.line_ids:
                tax = line.tax_total if line.source == '2b' else line.bill_tax_total
                counts[line.status] += 1
                taxes[line.status] += tax
                if line.carried_forward:
                    counts['carried'] += 1
                    taxes['carried'] += tax
                if line.source == '2b':
                    tax_2b += line.tax_total * line._sign()
                if line.move_id:
                    tax_books += line.bill_tax_total * line._sign()
            for key, _label in STATUSES + [('carried', '')]:
                rec['count_%s' % key] = counts[key]
                rec['tax_%s' % key] = taxes[key]
            rec.document_count = len(rec.line_ids)
            rec.vendor_count = len(rec.vendor_ids.filtered(lambda v: v.missing_count or v.partial_count))
            rec.tax_2b = tax_2b
            rec.tax_books = tax_books

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('gstin'):
                vals['gstin'] = gstr2b_file.normalize_gstin(vals['gstin'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('gstin'):
            vals['gstin'] = gstr2b_file.normalize_gstin(vals['gstin'])
        return super().write(vals)

    @api.constrains('gstin')
    def _check_gstin(self):
        for rec in self:
            if not gstr2b_file.GSTIN_RE.match(rec.gstin or ''):
                raise ValidationError(_("%(gstin)s is not a valid GSTIN (15 characters).", gstin=rec.gstin))

    # ------------------------------------------------------------------
    # Scope: companies and candidate bills
    # ------------------------------------------------------------------

    def _om_companies(self):
        """Company of the reconciliation and its branches that file under the same GSTIN."""
        self.ensure_one()
        companies = self.env['res.company'].search([('id', 'child_of', self.company_id.id)])
        gstin = gstr2b_file.normalize_gstin(self.gstin)
        same = companies.filtered(lambda c: gstr2b_file.normalize_gstin(c.vat or c.parent_id.vat
                                                                         or self.company_id.vat) == gstin)
        return same or self.company_id

    def _om_bill_domain(self):
        self.ensure_one()
        return [
            ('company_id', 'in', self._om_companies().ids),
            ('move_type', 'in', ('in_invoice', 'in_refund')),
            ('state', '=', 'posted'),
            ('invoice_date', '<=', self.date_to),
        ]

    def _om_taken_moves(self):
        """Bills already matched by another reconciliation of the GSTIN: never matched again."""
        self.ensure_one()
        lines = self.env['om.l10n.in.gstr2b.line'].search([
            ('reconciliation_id', '!=', self.id), ('reconciliation_id.company_id', '=', self.company_id.id),
            ('reconciliation_id.gstin', '=', self.gstin), ('source', '=', '2b'), ('move_id', '!=', False)])
        return lines.move_id

    def _om_candidate_moves(self):
        """Posted vendor bills and credit notes that can be in this GSTR-2B: from 'Bills From' to the end of the
        period, with GST, not claimed in another period, not matched by another reconciliation."""
        self.ensure_one()
        moves = self.env['account.move'].search(self._om_bill_domain() + [
            ('invoice_date', '>=', self.carry_forward_from or self.date_from),
            '|', ('om_itc_claim_date', '=', False), ('om_itc_claim_date', '=', self.date_from),
        ])
        moves -= self._om_taken_moves()
        return moves.filtered(lambda m: m._om_gstr2b_expected())

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    def _om_import(self, parsed, filename=''):
        """Replace the portal documents with those of a parsed file. IMS actions and manual matches of documents
        imported before are kept."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_("Reset the reconciliation to draft before importing a new GSTR-2B."))
        gstin = gstr2b_file.normalize_gstin(self.gstin)
        if parsed['gstin'] and parsed['gstin'] != gstin:
            raise UserError(_("This GSTR-2B is for the GSTIN %(file)s, not %(gstin)s.", file=parsed['gstin'],
                              gstin=gstin))
        if parsed['period'] and parsed['period'].isdigit() and parsed['period'] != self.return_period:
            raise UserError(_("This GSTR-2B is for the period %(file)s, not %(period)s.", file=parsed['period'],
                              period=self.return_period))
        kept = {line._om_key(): line for line in self.line_ids.filtered(lambda l: l.source == '2b')}
        values = []
        for doc in parsed['documents']:
            vals = self._om_line_values(doc)
            old = kept.get((vals['section'], vals['doc_type'], vals['supplier_gstin'],
                            gstr2b_file.normalize_number(vals['document_number'])))
            if old:
                vals.update(ims_action=old.ims_action)
                if old.match_mode == 'manual' and old.move_id.state == 'posted':
                    vals.update(match_mode='manual', move_id=old.move_id.id)
                elif old.match_mode == 'unmatched':
                    vals['match_mode'] = 'unmatched'
            values.append(vals)
        self.line_ids.unlink()
        self.env['om.l10n.in.gstr2b.line'].create(values)
        self.write({
            'generated_date': parsed.get('generated') or False,
            'import_date': fields.Datetime.now(),
            'import_filename': filename or False,
        })
        self.message_post(body=_("GSTR-2B imported from %(file)s: %(count)s documents.",
                                 file=filename or _("a file"), count=len(values)))
        self.action_reconcile()

    def _om_line_values(self, doc):
        partner = self._om_partner(doc['supplier_gstin'])
        return {
            'reconciliation_id': self.id,
            'source': '2b',
            'section': doc['section'],
            'doc_type': doc['doc_type'],
            'supplier_gstin': doc['supplier_gstin'] or False,
            'supplier_name': doc['supplier_name'] or partner.name or False,
            'partner_id': partner.id,
            'document_number': doc['number'],
            'document_date': doc['date'] or False,
            'original_number': doc['original_number'] or False,
            'original_date': doc['original_date'] or False,
            'invoice_type': doc['invoice_type'] or False,
            'place_of_supply': doc['pos'] or False,
            'reverse_charge': doc['reverse_charge'],
            'itc_available': doc['itc_available'],
            'itc_reason': doc['itc_reason'] or False,
            'supplier_period': doc['supplier_period'] or False,
            'supplier_filing_date': doc['supplier_filing_date'] or False,
            'irn': doc['irn'] or False,
            'source_type': doc['source'] or False,
            'port_code': doc['port_code'] or False,
            'rate_percent': doc['rate_percent'],
            'amended': doc['amended'],
            'invoice_value': doc['invoice_value'],
            'taxable_value': doc['taxable_value'],
            'igst': doc['igst'],
            'cgst': doc['cgst'],
            'sgst': doc['sgst'],
            'cess': doc['cess'],
        }

    def _om_partner(self, gstin):
        if not gstin:
            return self.env['res.partner']
        partners = self.env['res.partner'].search(
            [('vat', '=ilike', gstin), ('company_id', 'in', [False, *self._om_companies().ids])])
        return partners.commercial_partner_id[:1]

    # ------------------------------------------------------------------
    # Reconciliation
    # ------------------------------------------------------------------

    def action_reconcile(self):
        """Match the portal documents with the bills again (manual matches are kept), list the bills missing in
        the GSTR-2B and refresh the vendor follow-up."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("The reconciliation %s is done: reset it to draft first.", rec.name))
            rec._om_match()
            rec.reconcile_date = fields.Datetime.now()
        return True

    def _om_match(self):
        self.ensure_one()
        portal = self.line_ids.filtered(lambda l: l.source == '2b')
        auto = portal.filtered(lambda l: l.match_mode == 'auto')
        auto.write({'move_id': False})
        candidates = self._om_candidate_moves()
        manual_moves = portal.filtered(lambda l: l.match_mode == 'manual').move_id
        free = candidates - manual_moves
        index = defaultdict(lambda: self.env['account.move'])
        amendments = self.env['account.move'].search(self._om_bill_domain()) - self._om_taken_moves() - manual_moves
        amendments = amendments.filtered(lambda m: m._om_gstr2b_expected())
        amendment_index = defaultdict(lambda: self.env['account.move'])
        for move in free:
            for key in move._om_gstr2b_keys():
                index[key] |= move
        for move in amendments:
            for key in move._om_gstr2b_keys():
                amendment_index[key] |= move
        used = self.env['account.move']
        # exact documents first (non-amended sections), then amendments, so an amendment never takes the bill of
        # an original document of the same statement
        for line in auto.sorted(lambda l: (l.section in AMENDMENTS, l.id)):
            pool = amendment_index if line.section in AMENDMENTS else index
            found = self.env['account.move']
            for number in line._om_numbers():
                found = pool.get(line._om_index_key(number), found) - used
                if found:
                    break
            if found:
                move = line._om_best(found)
                line.move_id = move
                used |= move
        portal._om_compare()
        self._om_refresh_books()
        return True

    def _om_refresh_books(self):
        """Lines of the bills missing in the GSTR-2B (this period and carried forward), suggestions of the
        documents missing in the books, vendor follow-up."""
        self.ensure_one()
        books = self.line_ids.filtered(lambda l: l.source == 'books')
        portal = self.line_ids - books
        candidates = self._om_candidate_moves()
        missing = candidates - portal.move_id
        by_move = {line.move_id: line for line in books}
        (books.filtered(lambda l: l.move_id not in missing)).unlink()
        values = []
        for move in missing:
            line = by_move.get(move)
            vals = move._om_gstr2b_book_values()
            vals['carried_forward'] = move.invoice_date < self.date_from
            if line:
                line.write(vals)
            else:
                values.append({**vals, 'reconciliation_id': self.id, 'source': 'books', 'section': 'books',
                               'move_id': move.id, 'match_mode': 'auto', 'status': 'missing_2b'})
        self.env['om.l10n.in.gstr2b.line'].create(values)
        books = self.line_ids.filtered(lambda l: l.source == 'books')
        books.write({'status': 'missing_2b', 'match_status': 'unmatched'})
        # fuzzy suggestions for the documents of the portal not found in the books
        for line in portal:
            line.suggested_move_ids = [Command.set(line._om_suggestions(missing).ids if not line.move_id else [])]
        self._om_refresh_vendors()

    def _om_refresh_vendors(self):
        self.ensure_one()
        Vendor = self.env['om.l10n.in.gstr2b.vendor']
        existing = {vendor.partner_id: vendor for vendor in self.vendor_ids}
        follow = self.line_ids.filtered(lambda l: l.status == 'missing_2b' or (
            l.source == '2b' and l.match_status == 'partial'))
        self.line_ids.write({'vendor_id': False})
        groups = defaultdict(lambda: self.env['om.l10n.in.gstr2b.line'])
        for line in follow:
            partner = line.partner_id or line.move_id.commercial_partner_id
            if partner:
                groups[partner] |= line
        for partner, lines in groups.items():
            vendor = existing.get(partner) or Vendor.create({'reconciliation_id': self.id, 'partner_id': partner.id})
            lines.vendor_id = vendor

    # ------------------------------------------------------------------
    # IMS
    # ------------------------------------------------------------------

    def action_propose_ims(self):
        """Propose an IMS action for the documents without one: accept the matched documents, keep the others
        pending."""
        for rec in self:
            for line in rec.line_ids.filtered(lambda l: l.ims_applicable and l.ims_action == 'no_action'):
                line.ims_action = 'accepted' if line.match_status == 'matched' else 'pending'
        return True

    def _om_ims_documents(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.ims_applicable and l.ims_action != 'no_action')
        return [line._om_ims_values() for line in lines.sorted(lambda l: (l.section, l.supplier_gstin or '',
                                                                          l.document_number or ''))]

    def _om_ims_labels(self):
        return {
            'section': _("Section"), 'supplier_gstin': _("GSTIN of Supplier"), 'supplier_name': _("Trade/Legal Name"),
            'doc_type': _("Document Type"), 'number': _("Document Number"), 'date': _("Document Date"),
            'invoice_value': _("Document Value"), 'pos': _("Place of Supply"), 'taxable_value': _("Taxable Value"),
            'igst': _("Integrated Tax"), 'cgst': _("Central Tax"), 'sgst': _("State/UT Tax"), 'cess': _("Cess"),
            'supplier_period': _("Supplier Period"), 'action': _("IMS Action"), 'action_code': _("Action Code"),
        }

    def action_export_ims_xlsx(self):
        self.ensure_one()
        docs = self._om_ims_documents()
        if not docs:
            raise UserError(_("No document has an IMS action to export."))
        labels = self._om_ims_labels()
        name = 'IMS_%s_%s.xlsx' % (gstr2b_file.normalize_gstin(self.gstin), self.return_period)
        self.write({'ims_file': BinaryBytes(gstr2b_file.ims_xlsx(docs, labels), name), 'ims_filename': name})
        return True

    def action_export_ims_json(self):
        self.ensure_one()
        docs = self._om_ims_documents()
        if not docs:
            raise UserError(_("No document has an IMS action to export."))
        name = 'IMS_%s_%s.json' % (gstr2b_file.normalize_gstin(self.gstin), self.return_period)
        raw = gstr2b_file.ims_json(gstr2b_file.normalize_gstin(self.gstin), self.return_period, docs)
        self.write({'ims_file': BinaryBytes(raw, name), 'ims_filename': name})
        return True

    # ------------------------------------------------------------------
    # Done: ITC claim period on the bills
    # ------------------------------------------------------------------

    def _om_claim_lines(self):
        self.ensure_one()
        statuses = ('matched', 'partial') if self.claim_partial else ('matched',)
        return self.line_ids.filtered(lambda l: l.source == '2b' and l.move_id and l.itc_available
                                      and l.ims_action != 'rejected' and l.match_status in statuses)

    def action_done(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            claimed = self.env['om.l10n.in.gstr2b.line']
            for line in rec._om_claim_lines():
                if not line.move_id.om_itc_claim_date:
                    line.move_id.om_itc_claim_date = rec.date_from
                    claimed |= line
            claimed.itc_claimed = True
            rec.state = 'done'
            rec.message_post(body=_("ITC claim period %(period)s set on %(count)s bills.",
                                    period=rec.return_period, count=len(claimed)))
        return True

    def action_draft(self):
        for rec in self:
            lines = rec.line_ids.filtered('itc_claimed')
            for line in lines:
                if line.move_id.om_itc_claim_date == rec.date_from:
                    line.move_id.om_itc_claim_date = False
            lines.itc_claimed = False
            rec.state = 'draft'
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(rec.state == 'done' for rec in self):
            raise UserError(_("A done reconciliation cannot be deleted: reset it to draft first."))

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_import(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Import GSTR-2B"),
            'res_model': 'om.l10n.in.gstr2b.import',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_reconciliation_id': self.id},
        }

    def _om_lines_action(self, name, domain, context=None):
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'om.l10n.in.gstr2b.line',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('reconciliation_id', 'in', self.ids)] + domain,
            'context': {'search_default_group_status': 1, **(context or {})},
        }

    def action_view_lines(self):
        status = self.env.context.get('om_status')
        if status == 'carried':
            return self._om_lines_action(_("Carried Forward"), [('carried_forward', '=', True)],
                                         {'search_default_group_status': 0})
        domain = [('status', '=', status)] if status else []
        return self._om_lines_action(_("Documents"), domain)

    def action_view_vendors(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _("Vendor Follow-up"),
            'res_model': 'om.l10n.in.gstr2b.vendor',
            'view_mode': 'list,form',
            'domain': [('reconciliation_id', 'in', self.ids)],
            'context': {'search_default_to_follow': 1},
        }


class Gstr2bLine(models.Model):
    _name = 'om.l10n.in.gstr2b.line'
    _description = 'GSTR-2B Document'
    _order = 'reconciliation_id, status, supplier_gstin, document_date, id'
    _check_company_auto = True

    reconciliation_id = fields.Many2one('om.l10n.in.gstr2b', string='Reconciliation', required=True,
                                        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='reconciliation_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='reconciliation_id.currency_id')
    state = fields.Selection(related='reconciliation_id.state', string='Reconciliation Status')
    source = fields.Selection([('2b', 'GSTR-2B'), ('books', 'Books')], string='Found In', required=True, default='2b', readonly=True)
    section = fields.Selection(SECTIONS, string='Section', required=True, readonly=True)
    doc_type = fields.Selection(DOC_TYPES, string='Document Type', default='invoice', readonly=True)
    supplier_gstin = fields.Char(string='Supplier GSTIN', readonly=True, index=True)
    supplier_name = fields.Char(string='Supplier Name', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Vendor', readonly=True)
    document_number = fields.Char(string='Document Number', readonly=True)
    document_date = fields.Date(string='Document Date', readonly=True)
    original_number = fields.Char(string='Original Number', readonly=True)
    original_date = fields.Date(string='Original Date', readonly=True)
    invoice_type = fields.Char(string='Invoice Type', readonly=True)
    place_of_supply = fields.Char(string='Place of Supply', readonly=True)
    reverse_charge = fields.Boolean(string='Reverse Charge', readonly=True)
    itc_available = fields.Boolean(string='ITC Available', default=True, readonly=True)
    itc_reason = fields.Char(string='ITC Reason', readonly=True,
                             help="Reason given by the portal when the ITC is not available.")
    supplier_period = fields.Char(string='Supplier Period', readonly=True)
    supplier_filing_date = fields.Date(string='Supplier Filing Date', readonly=True)
    irn = fields.Char(string='IRN', readonly=True)
    source_type = fields.Char(string='Source Type', readonly=True)
    port_code = fields.Char(string='Port Code', readonly=True)
    rate_percent = fields.Float(string='Applicable % of Rate', readonly=True)
    amended = fields.Boolean(string='Amended', readonly=True)
    invoice_value = fields.Monetary(string='Document Value', readonly=True)
    taxable_value = fields.Monetary(string='Taxable Value', readonly=True)
    igst = fields.Monetary(string='IGST', readonly=True)
    cgst = fields.Monetary(string='CGST', readonly=True)
    sgst = fields.Monetary(string='SGST', readonly=True)
    cess = fields.Monetary(string='Cess', readonly=True)
    tax_total = fields.Monetary(string='Tax (2B)', compute='_compute_totals', store=True)

    move_id = fields.Many2one('account.move', string='Bill', readonly=True, index='btree_not_null')
    match_mode = fields.Selection(
        [('auto', 'Automatic'), ('manual', 'Manual'), ('unmatched', 'Kept Unmatched')], string='Match',
        default='auto', required=True, readonly=True)
    bill_date = fields.Date(string='Bill Date', readonly=True)
    bill_number = fields.Char(string='Bill Reference', readonly=True)
    bill_taxable_value = fields.Monetary(string='Taxable Value (Books)', readonly=True)
    bill_igst = fields.Monetary(string='IGST (Books)', readonly=True)
    bill_cgst = fields.Monetary(string='CGST (Books)', readonly=True)
    bill_sgst = fields.Monetary(string='SGST (Books)', readonly=True)
    bill_cess = fields.Monetary(string='Cess (Books)', readonly=True)
    bill_tax_total = fields.Monetary(string='Tax (Books)', compute='_compute_totals', store=True)
    tax_difference = fields.Monetary(string='Tax Difference', compute='_compute_totals', store=True)
    difference = fields.Char(
        string='Differences', readonly=True,
        help="What differs between the bill and the GSTR-2B: amounts as books minus GSTR-2B, the bill date, the bill "
             "reference.")
    match_status = fields.Selection(
        [('matched', 'Matched'), ('partial', 'Partly Matched'), ('unmatched', 'Not Matched')],
        string='Match Status', default='unmatched', readonly=True)
    status = fields.Selection(STATUSES, string='Status', default='missing_books', readonly=True, index=True)
    carried_forward = fields.Boolean(
        string='Carried Forward', readonly=True,
        help="Bill of an earlier period, not claimed yet: still missing in the GSTR-2B, or found in this one.")
    itc_claimed = fields.Boolean(string='ITC Claimed Here', readonly=True,
                                 help="The ITC claim period of the bill was set by this reconciliation.")
    note = fields.Char(string='Note', readonly=True)
    suggested_move_ids = fields.Many2many('account.move', string='Suggestions', readonly=True,
                                          help="Bills of the vendor with a close number or the same amounts.")
    suggestion_count = fields.Integer(compute='_compute_suggestion_count')
    ims_applicable = fields.Boolean(string='IMS', compute='_compute_ims_applicable', store=True)
    ims_action = fields.Selection(IMS_ACTIONS, string='IMS Action', default='no_action', required=True)
    vendor_id = fields.Many2one('om.l10n.in.gstr2b.vendor', string='Follow-up', readonly=True,
                                ondelete='set null', index='btree_not_null')

    @api.depends(*AMOUNTS, *['bill_%s' % key for key in AMOUNTS])
    def _compute_totals(self):
        for line in self:
            line.tax_total = line.igst + line.cgst + line.sgst + line.cess
            line.bill_tax_total = line.bill_igst + line.bill_cgst + line.bill_sgst + line.bill_cess
            line.tax_difference = (line.tax_total - line.bill_tax_total) if line.source == '2b' and line.move_id \
                else 0.0

    @api.depends('section', 'reverse_charge', 'source')
    def _compute_ims_applicable(self):
        for line in self:
            # documents under reverse charge are not in the IMS (UNCONFIRMED for every case: check the portal)
            line.ims_applicable = line.source == '2b' and line.section in gstr2b_file.IMS_SECTIONS \
                and not line.reverse_charge

    @api.depends('suggested_move_ids')
    def _compute_suggestion_count(self):
        for line in self:
            line.suggestion_count = len(line.suggested_move_ids)

    def _compute_display_name(self):
        for line in self:
            line.display_name = ' '.join(filter(None, [line.supplier_gstin, line.document_number or line.bill_number]))

    def _sign(self):
        self.ensure_one()
        return -1 if self.doc_type == 'credit' else 1

    # ------------------------------------------------------------------
    # Matching helpers
    # ------------------------------------------------------------------

    def _om_key(self):
        self.ensure_one()
        return (self.section, self.doc_type, self.supplier_gstin or False,
                gstr2b_file.normalize_number(self.document_number))

    def _om_side(self):
        """Side of the bill a portal document matches: credit notes with vendor credit notes, invoices and debit
        notes with vendor bills."""
        return 'credit' if self.doc_type == 'credit' else 'invoice'

    def _om_numbers(self):
        self.ensure_one()
        numbers = [self.document_number]
        if self.section in AMENDMENTS and self.original_number:
            numbers.append(self.original_number)
        return [n for n in numbers if gstr2b_file.normalize_number(n)]

    def _om_index_key(self, number):
        gstin = '' if self.section == 'impg' else (self.supplier_gstin or '')
        return (gstin, gstr2b_file.normalize_number(number), self._om_side())

    def _om_best(self, moves):
        """The closest bill among several with the same number: nearest date, then nearest taxable value."""
        self.ensure_one()

        def distance(move):
            days = abs((move.invoice_date - self.document_date).days) if self.document_date else 0
            return (days, abs(move._om_gstr2b_amounts()['taxable_value'] - self.taxable_value), move.id)
        return moves.sorted(distance)[:1]

    def _om_compare(self):
        """Write the amounts of the matched bill, the differences and the status."""
        for line in self.filtered(lambda l: l.source == '2b'):
            rec = line.reconciliation_id
            vals = {'note': False}
            if not line.move_id:
                vals.update({key: 0.0 for key in ('bill_taxable_value', 'bill_igst', 'bill_cgst', 'bill_sgst',
                                                  'bill_cess')})
                vals.update(bill_date=False, bill_number=False, difference=False, match_status='unmatched',
                            carried_forward=False)
            else:
                move = line.move_id
                amounts = move._om_gstr2b_amounts()
                vals.update({'bill_%s' % key: amounts[key] for key in AMOUNTS})
                vals.update(bill_date=move.invoice_date, bill_number=move.ref or False)
                reasons = []
                tolerance = rec.amount_tolerance
                for key, label in (('taxable_value', _("taxable value")), ('igst', _("IGST")), ('cgst', _("CGST")),
                                   ('sgst', _("SGST")), ('cess', _("cess"))):
                    if float_compare(abs(line[key] - amounts[key]), tolerance, precision_digits=2) > 0:
                        reasons.append(_("%(what)s %(diff)s", what=label,
                                         diff='%+.2f' % (amounts[key] - line[key])))
                if line.document_date and move.invoice_date and \
                        abs((move.invoice_date - line.document_date).days) > rec.date_tolerance:
                    reasons.append(_("date %(date)s", date=format_date(self.env, move.invoice_date)))
                if gstr2b_file.normalize_number(move.ref) not in [gstr2b_file.normalize_number(n)
                                                                  for n in line._om_numbers()]:
                    reasons.append(_("number %(ref)s", ref=move.ref or ''))
                vals['difference'] = ', '.join(reasons) or False
                vals['match_status'] = 'partial' if reasons else 'matched'
                vals['carried_forward'] = bool(move.invoice_date and move.invoice_date < rec.date_from)
                if move.om_itc_claim_date and move.om_itc_claim_date != rec.date_from:
                    vals['note'] = _("ITC already claimed in %(period)s",
                                     period=move.om_itc_claim_date.strftime('%m/%Y'))
            if not line.itc_available:
                vals['status'] = 'itc_na'
            elif line.reverse_charge:
                vals['status'] = 'reverse_charge'
            elif vals['match_status'] == 'unmatched':
                vals['status'] = 'missing_books'
            else:
                vals['status'] = vals['match_status']
            line.write(vals)

    def _om_suggestions(self, moves, limit=5):
        """Bills of the same vendor and side, not matched, with a close number or the same date and amounts."""
        self.ensure_one()
        tolerance = self.reconciliation_id.amount_tolerance
        scored = []
        for move in moves:
            if move._om_gstr2b_side() != self._om_side():
                continue
            if self.section != 'impg' and gstr2b_file.normalize_gstin(move._om_gstr2b_gstin()) != \
                    (self.supplier_gstin or ''):
                continue
            score = max(gstr2b_file.number_similarity(number, move.ref) for number in self._om_numbers() or [''])
            digits = gstr2b_file.digits_only(self.document_number)
            if digits and digits == gstr2b_file.digits_only(move.ref):
                score = max(score, 0.9)
            amounts = move._om_gstr2b_amounts()
            same_amounts = float_compare(abs(amounts['taxable_value'] - self.taxable_value), tolerance,
                                         precision_digits=2) <= 0
            if same_amounts and move.invoice_date == self.document_date:
                score = max(score, 0.85)
            elif same_amounts:
                score += 0.1
            if score >= 0.75:
                scored.append((-score, move.id))
        return self.env['account.move'].browse([move_id for _score, move_id in sorted(scored)[:limit]])

    def _om_ims_values(self):
        self.ensure_one()
        return {
            'section': self.section, 'supplier_gstin': self.supplier_gstin or '', 'supplier_name': self.supplier_name,
            'doc_type': self.doc_type, 'number': self.document_number or '', 'date': self.document_date,
            'original_number': self.original_number or '', 'original_date': self.original_date,
            'invoice_type': self.invoice_type or '', 'invoice_value': self.invoice_value,
            'pos': self.place_of_supply or '', 'taxable_value': self.taxable_value, 'igst': self.igst,
            'cgst': self.cgst, 'sgst': self.sgst, 'cess': self.cess, 'supplier_period': self.supplier_period or '',
            'action': self.ims_action,
            'action_label': dict(self._fields['ims_action']._description_selection(self.env))[self.ims_action],
        }

    # ------------------------------------------------------------------
    # Manual match
    # ------------------------------------------------------------------

    def _om_check_draft(self):
        if any(line.state != 'draft' for line in self):
            raise UserError(_("The reconciliation is done: reset it to draft first."))

    def write(self, vals):
        if 'ims_action' in vals and any(line.state == 'done' for line in self):
            raise UserError(_("The reconciliation is done: reset it to draft before changing IMS actions."))
        if 'ims_action' in vals and vals['ims_action'] != 'no_action' and any(
                not line.ims_applicable for line in self):
            raise UserError(_("Only B2B documents and credit or debit notes not under reverse charge take an IMS "
                              "action."))
        return super().write(vals)

    def action_match(self):
        self.ensure_one()
        self._om_check_draft()
        if self.source != '2b':
            raise UserError(_("Match the document of the GSTR-2B with this bill instead."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Match with a Bill"),
            'res_model': 'om.l10n.in.gstr2b.match',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_line_id': self.id},
        }

    def _om_match_move(self, move):
        """Match by hand: the bill leaves any other document of the reconciliation it was matched with."""
        self.ensure_one()
        self._om_check_draft()
        rec = self.reconciliation_id
        others = rec.line_ids.filtered(lambda l: l.source == '2b' and l.move_id == move and l != self)
        others.write({'move_id': False, 'match_mode': 'unmatched'})
        self.write({'move_id': move.id, 'match_mode': 'manual'})
        (self | others)._om_compare()
        rec._om_refresh_books()

    def action_unmatch(self):
        for line in self.filtered(lambda l: l.source == '2b' and l.move_id):
            line._om_check_draft()
            line.write({'move_id': False, 'match_mode': 'unmatched'})
            line._om_compare()
            line.reconciliation_id._om_refresh_books()
        return True

    def action_ims_accept(self):
        self.filtered('ims_applicable').ims_action = 'accepted'
        return True

    def action_ims_reject(self):
        self.filtered('ims_applicable').ims_action = 'rejected'
        return True

    def action_ims_pending(self):
        self.filtered('ims_applicable').ims_action = 'pending'
        return True

    def action_open_move(self):
        self.ensure_one()
        return self.move_id._get_records_action() if self.move_id else False


class Gstr2bVendor(models.Model):
    _name = 'om.l10n.in.gstr2b.vendor'
    _description = 'GSTR-2B Vendor Follow-up'
    _inherit = ['mail.thread']
    _order = 'missing_tax desc, id'
    _check_company_auto = True

    reconciliation_id = fields.Many2one('om.l10n.in.gstr2b', string='Reconciliation', required=True,
                                        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='reconciliation_id.company_id', store=True)
    currency_id = fields.Many2one(related='reconciliation_id.currency_id')
    return_period = fields.Char(related='reconciliation_id.return_period')
    partner_id = fields.Many2one('res.partner', string='Vendor', required=True, index=True)
    gstin = fields.Char(related='partner_id.vat', string='GSTIN')
    email = fields.Char(related='partner_id.email')
    line_ids = fields.One2many('om.l10n.in.gstr2b.line', 'vendor_id', string='Documents')
    missing_line_ids = fields.Many2many('om.l10n.in.gstr2b.line', compute='_compute_lines', string='Documents Missing in 2B')
    partial_line_ids = fields.Many2many('om.l10n.in.gstr2b.line', compute='_compute_lines', string='Documents with Differences')
    missing_count = fields.Integer(string='Missing in 2B', compute='_compute_counts', store=True)
    missing_tax = fields.Monetary(string='Tax Missing in 2B', compute='_compute_counts', store=True)
    partial_count = fields.Integer(string='With Differences', compute='_compute_counts', store=True)
    last_sent = fields.Datetime(string='Last Sent', readonly=True)

    @api.depends('line_ids.status')
    def _compute_lines(self):
        for vendor in self:
            missing = vendor.line_ids.filtered(lambda l: l.status == 'missing_2b')
            vendor.missing_line_ids = missing
            vendor.partial_line_ids = vendor.line_ids - missing

    @api.depends('line_ids.status', 'line_ids.match_status', 'line_ids.bill_tax_total')
    def _compute_counts(self):
        for vendor in self:
            missing = vendor.line_ids.filtered(lambda l: l.status == 'missing_2b')
            partial = vendor.line_ids - missing
            vendor.missing_count = len(missing)
            vendor.missing_tax = sum(missing.mapped('bill_tax_total'))
            vendor.partial_count = len(partial)

    def _compute_display_name(self):
        for vendor in self:
            vendor.display_name = '%s - %s' % (vendor.partner_id.display_name, vendor.reconciliation_id.name)

    def action_send_mail(self):
        self.ensure_one()
        template = self.env.ref('om_l10n_in_gstr2b.mail_template_gstr2b_vendor')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_model': self._name,
                'default_res_ids': self.ids,
                'default_template_id': template.id,
                'default_composition_mode': 'comment',
                'default_partner_ids': self.partner_id.ids,
                'om_gstr2b_mark_sent': True,
            },
        }

    def _message_post_after_hook(self, message):
        if self.env.context.get('om_gstr2b_mark_sent'):
            self.last_sent = fields.Datetime.now()
        return super()._message_post_after_hook(message)

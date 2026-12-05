import json
from collections import defaultdict

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from . import gstin as gstin_tools
from . import gstr1_file

SECTIONS = [
    ('b2b', 'B2B'),
    ('b2cl', 'B2CL'),
    ('b2cs', 'B2CS'),
    ('cdnr', 'CDNR'),
    ('cdnur', 'CDNUR'),
    ('exp', 'EXP'),
    ('at', 'AT'),
    ('atadj', 'ATADJ'),
    ('nil', 'Nil/Exempt/Non-GST'),
    ('hsn_b2b', 'HSN B2B'),
    ('hsn_b2c', 'HSN B2C'),
    ('doc', 'Documents'),
]
DOCUMENT_SECTIONS = ('b2b', 'b2cl', 'cdnr', 'cdnur', 'exp')
NOTE_SECTIONS = ('cdnr', 'cdnur')
DOC_TYPES = [
    ('R', 'Regular B2B'),
    ('SEWP', 'SEZ with payment'),
    ('SEWOP', 'SEZ without payment'),
    ('DE', 'Deemed export'),
    ('B2CL', 'B2CL'),
    ('EXPWP', 'Export with payment'),
    ('EXPWOP', 'Export without payment'),
    ('WPAY', 'With payment of tax'),
    ('WOPAY', 'Without payment of tax'),
]
NIL_SUPPLY_TYPES = [
    ('INTRB2B', 'Inter-state supplies to registered persons'),
    ('INTRAB2B', 'Intra-state supplies to registered persons'),
    ('INTRB2C', 'Inter-state supplies to unregistered persons'),
    ('INTRAB2C', 'Intra-state supplies to unregistered persons'),
]
DOC_NATURES = [
    ('1', 'Invoices for outward supply'),
    ('2', 'Invoices for inward supply from unregistered person'),
    ('3', 'Revised Invoice'),
    ('4', 'Debit Note'),
    ('5', 'Credit Note'),
    ('6', 'Receipt voucher'),
    ('7', 'Payment Voucher'),
    ('8', 'Refund voucher'),
    ('9', 'Delivery Challan for job work'),
    ('10', 'Delivery Challan for supply on approval'),
    ('11', 'Delivery Challan in case of liquid gas'),
    ('12', 'Delivery Challan in cases other than by way of supply'),
]
# section of the GST localization on the journal items -> (section of the return, type, reverse charge)
CORE_SECTIONS = {
    'sale_b2b_regular': ('b2b', 'R', False),
    'sale_b2b_rcm': ('b2b', 'R', True),
    'sale_sez_wp': ('b2b', 'SEWP', False),
    'sale_sez_wop': ('b2b', 'SEWOP', False),
    'sale_deemed_export': ('b2b', 'DE', False),
    'sale_b2cl': ('b2cl', False, False),
    'sale_b2cs': ('b2cs', False, False),
    'sale_cdnr_regular': ('cdnr', 'R', False),
    'sale_cdnr_rcm': ('cdnr', 'R', True),
    'sale_cdnr_sez_wp': ('cdnr', 'SEWP', False),
    'sale_cdnr_sez_wop': ('cdnr', 'SEWOP', False),
    'sale_cdnr_deemed_export': ('cdnr', 'DE', False),
    'sale_cdnur_b2cl': ('cdnur', 'B2CL', False),
    'sale_cdnur_exp_wp': ('cdnur', 'EXPWP', False),
    'sale_cdnur_exp_wop': ('cdnur', 'EXPWOP', False),
    'sale_exp_wp': ('exp', 'WPAY', False),
    'sale_exp_wop': ('exp', 'WOPAY', False),
    'sale_nil_rated': ('nil', 'nil', False),
    'sale_exempt': ('nil', 'exempt', False),
    'sale_non_gst_supplies': ('nil', 'non_gst', False),
}
# supplies of the HSN summary (non-GST supplies and supplies out of scope are not in it)
HSN_CORE_SECTIONS = set(CORE_SECTIONS) - {'sale_non_gst_supplies'} | {'sale_eco_9_5'}
TAX_HEADS = ('igst', 'cgst', 'sgst', 'cess')
AMOUNT_FIELDS = ('taxable_value', 'igst', 'cgst', 'sgst', 'cess', 'nil_amount', 'exempt_amount', 'non_gst_amount',
                 'quantity')
# fields that make a line "edited by hand": kept when the return is computed again
MANUAL_FIELDS = set(AMOUNT_FIELDS) | {
    'partner_id', 'gstin', 'partner_name', 'doc_number', 'doc_date', 'doc_value', 'note_type', 'pos_state_id',
    'supply_type', 'reverse_charge', 'doc_type', 'ecommerce_gstin', 'port_code', 'shipping_bill_number',
    'shipping_bill_date', 'rate', 'nil_supply_type', 'hsn_code', 'description', 'uqc', 'doc_nature', 'serial_from',
    'serial_to', 'total_count', 'cancelled_count'}


class L10nInGstr1(models.Model):
    _name = 'om.l10n.in.gstr1'
    _description = 'GSTR-1 Return'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a GSTR-1 return of this company for this period.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="Company or branch whose GSTIN files the return. Branches without a GSTIN of their own (or with the "
             "same one) are included.")
    currency_id = fields.Many2one(related='company_id.currency_id')
    gstin = fields.Char(string='GSTIN', related='company_id.vat')
    period_type = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly (QRMP)')], string='Filing', default='monthly',
        required=True)
    date_from = fields.Date(
        string='Period', required=True, default=lambda self: self._default_date_from(),
        help="First day of the month (monthly) or of the quarter (April, July, October, January).")
    date_to = fields.Date(string='To', compute='_compute_date_to', store=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('filed', 'Filed')], string='Status', default='draft', required=True, tracking=True)
    arn = fields.Char(string='ARN', tracking=True, copy=False, help="Acknowledgement Reference Number of the filing.")
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', string='Lines')
    b2b_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'b2b')])
    b2cl_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'b2cl')])
    b2cs_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'b2cs')])
    cdnr_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'cdnr')])
    cdnur_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'cdnur')])
    exp_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'exp')])
    at_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'at')])
    atadj_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'atadj')])
    nil_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'nil')])
    hsn_b2b_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'hsn_b2b')])
    hsn_b2c_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'hsn_b2c')])
    doc_line_ids = fields.One2many('om.l10n.in.gstr1.line', 'return_id', domain=[('section', '=', 'doc')])
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    scope_note = fields.Text(string='Companies Left Out', readonly=True, copy=False)
    summary_html = fields.Html(string='Summary', compute='_compute_summary', sanitize=False)
    check_html = fields.Html(string='Checks', compute='_compute_checks', sanitize=False)
    error_count = fields.Integer(compute='_compute_checks')
    warning_count = fields.Integer(compute='_compute_checks')
    json_file = fields.Binary(string='JSON File', readonly=True, attachment=True, copy=False)
    json_filename = fields.Char(readonly=True, copy=False)
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Defaults, computes, constraints
    # ------------------------------------------------------------------

    @api.model
    def _default_date_from(self):
        return fields.Date.context_today(self).replace(day=1) - relativedelta(months=1)

    @api.depends('date_from', 'period_type')
    def _compute_date_to(self):
        for record in self:
            if not record.date_from:
                record.date_to = False
                continue
            months = 3 if record.period_type == 'quarterly' else 1
            record.date_to = record.date_from.replace(day=1) + relativedelta(months=months, days=-1)

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            if not record.date_from or not record.date_to:
                record.name = _("GSTR-1")
            elif record.period_type == 'quarterly':
                record.name = _("GSTR-1 %(start)s - %(end)s", start=record.date_from.strftime('%b'),
                                end=record.date_to.strftime('%b %Y'))
            else:
                record.name = _("GSTR-1 %(period)s", period=record.date_from.strftime('%b %Y'))

    @api.constrains('date_from', 'period_type')
    def _check_period(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(_("The period starts on the first day of a month."))
            if record.period_type == 'quarterly' and record.date_from.month not in (1, 4, 7, 10):
                raise ValidationError(_("A quarter starts in April, July, October or January."))

    @api.depends('line_ids.section', 'line_ids.taxable_value', 'line_ids.igst', 'line_ids.cgst', 'line_ids.sgst',
                 'line_ids.cess', 'line_ids.doc_value', 'line_ids.nil_amount', 'line_ids.exempt_amount',
                 'line_ids.non_gst_amount', 'line_ids.total_count', 'line_ids.cancelled_count')
    def _compute_summary(self):
        labels = dict(SECTIONS)
        headers = (_("Section"), _("Records"), _("Taxable Value"), _("IGST"), _("CGST"), _("SGST"), _("Cess"))
        for record in self:
            totals = record._om_section_totals()
            fmt = record.currency_id.format if record.currency_id else str
            html = Markup('<table class="table table-sm table-striped o_om_gstr_summary"><thead><tr>')
            for index, header in enumerate(headers):
                html += Markup('<th class="%s">%s</th>') % ('text-end' if index else '', header)
            html += Markup('</tr></thead><tbody>')
            for section, _label in SECTIONS:
                values = totals.get(section)
                if not values:
                    continue
                if section == 'nil':
                    cells = (values['count'], fmt(values['nil_amount'] + values['exempt_amount']
                                                  + values['non_gst_amount']), '', '', '', '')
                elif section == 'doc':
                    cells = (values['count'], _("%(net)s net issued, %(cancel)s cancelled",
                                                net=values['total_count'] - values['cancelled_count'],
                                                cancel=values['cancelled_count']), '', '', '', '')
                else:
                    cells = (values['count'], fmt(values['taxable_value']), fmt(values['igst']), fmt(values['cgst']),
                             fmt(values['sgst']), fmt(values['cess']))
                html += Markup('<tr><td>%s</td>') % labels[section]
                for cell in cells:
                    html += Markup('<td class="text-end">%s</td>') % cell
                html += Markup('</tr>')
            html += Markup('</tbody></table>')
            record.summary_html = html

    def _om_section_totals(self):
        """{section: {count, amounts}}, credit notes counted negative in CDNR and CDNUR."""
        self.ensure_one()
        totals = {}
        for line in self.line_ids:
            values = totals.setdefault(line.section, defaultdict(float, count=0, total_count=0, cancelled_count=0))
            values['count'] += 1
            sign = line._om_sign()
            for name in ('taxable_value', 'igst', 'cgst', 'sgst', 'cess', 'nil_amount', 'exempt_amount',
                         'non_gst_amount'):
                values[name] += sign * line[name]
            values['total_count'] += line.total_count
            values['cancelled_count'] += line.cancelled_count
        return totals

    @api.depends('line_ids.issues', 'company_id.vat', 'company_id.state_id', 'compute_date', 'scope_note')
    def _compute_checks(self):
        for record in self:
            issues = record._om_issues()
            for line in record.line_ids:
                for level, message in line._om_issues():
                    issues.append((level, '%s %s: %s' % (dict(SECTIONS)[line.section], line._om_label(), message)))
            errors = [message for level, message in issues if level == 'error']
            warnings = [message for level, message in issues if level == 'warning']
            record.error_count = len(errors)
            record.warning_count = len(warnings)
            html = Markup()
            if errors:
                html += Markup('<p class="text-danger fw-bold">%s</p><ul class="text-danger">') % _(
                    "To fix before the files can be created:")
                for message in errors:
                    html += Markup('<li>%s</li>') % message
                html += Markup('</ul>')
            if warnings:
                html += Markup('<p class="text-warning fw-bold">%s</p><ul>') % _("To check:")
                for message in warnings:
                    html += Markup('<li>%s</li>') % message
                html += Markup('</ul>')
            if not errors and not warnings:
                html = Markup('<p class="text-success fw-bold">%s</p>') % _("All checks passed.")
            record.check_html = html

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_issues(self):
        """Checks of the return itself: [(level, message)], 'error' blocks the files."""
        self.ensure_one()
        company = self.company_id
        issues = []
        problem = gstin_tools.problem(company.vat)
        if problem == 'missing':
            issues.append(('error', _("The GSTIN of %(company)s is missing.", company=company.name)))
        elif problem in ('format', 'checksum'):
            issues.append(('error', _("The GSTIN %(gstin)s of %(company)s is not valid.", gstin=company.vat,
                                      company=company.name)))
        if not company.state_id.l10n_in_tin:
            issues.append(('error', _("The state of %(company)s is missing.", company=company.name)))
        elif not problem and gstin_tools.state_code(company.vat) != company.state_id.l10n_in_tin:
            issues.append(('error', _("The GSTIN of %(company)s starts with %(code)s but its state %(state)s has the "
                                      "code %(state_code)s.", company=company.name,
                                      code=gstin_tools.state_code(company.vat), state=company.state_id.name,
                                      state_code=company.state_id.l10n_in_tin)))
        if not self.compute_date:
            issues.append(('error', _("Compute the return first.")))
        if self.scope_note:
            issues.append(('warning', self.scope_note))
        return issues

    def _om_errors(self):
        self.ensure_one()
        errors = [message for level, message in self._om_issues() if level == 'error']
        errors += ['%s %s: %s' % (dict(SECTIONS)[line.section], line._om_label(), message)
                   for line in self.line_ids for level, message in line._om_issues() if level == 'error']
        return errors

    # ------------------------------------------------------------------
    # Collection from the journal items
    # ------------------------------------------------------------------

    def _om_scope(self):
        """(companies whose sales are in the return, note on the branches left out): the company and its branches
        that have no GSTIN of their own or the same GSTIN, among the companies the user may read."""
        self.ensure_one()
        company = self.company_id
        tree = self.env['res.company'].sudo().search([('id', 'child_of', company.id)])
        same = tree.filtered(lambda c: c == company or not c.vat or gstin_tools.clean(c.vat) == gstin_tools.clean(
            company.vat))
        allowed = same & self.env.user.company_ids
        note = False
        if same - allowed:
            note = _("The branches %(branches)s share this GSTIN but you have no access to them: their documents "
                     "are not in the return.", branches=', '.join((same - allowed).mapped('name')))
        return self.env['res.company'].browse(allowed.ids), note

    @api.model
    def _om_tax_heads(self):
        """{tax tag id: 'igst' | 'cgst' | 'sgst' | 'cess'} of the tax amounts."""
        tags = self.env['account.move.line']._get_l10n_in_tax_tag_ids()
        return {tags[head][1]: head for head in TAX_HEADS if tags.get(head) and tags[head][1]}

    @api.model
    def _om_line_rate(self, taxes):
        """GST rate of a base line: the IGST, or the CGST plus SGST, percentages (cess apart)."""
        return sum(tax.amount for tax in taxes.flatten_taxes_hierarchy()
                   if tax.l10n_in_gst_tax_type in ('igst', 'cgst', 'sgst') and tax.amount_type == 'percent')

    @api.model
    def _om_tax_rate(self, tax):
        if tax.l10n_in_gst_tax_type == 'igst':
            return tax.amount
        if tax.l10n_in_gst_tax_type in ('cgst', 'sgst'):
            return tax.amount * 2
        return 0.0

    def _om_sale_lines(self, companies):
        """Posted product and tax lines of the sales journals in the period."""
        return self.env['account.move.line'].with_context(allowed_company_ids=companies.ids).search([
            ('company_id', 'in', companies.ids),
            ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('display_type', 'in', ('product', 'tax')),
            ('journal_id.type', '=', 'sale'),
        ], order='move_id, id')

    @api.model
    def _om_sections(self, lines):
        """{line: section of the GST localization}, computed for the items that do not carry one."""
        sections = {line: line.l10n_in_gstr_section for line in lines if line.l10n_in_gstr_section}
        missing = lines.filtered(lambda line: not line.l10n_in_gstr_section)
        if missing:
            computed = missing._get_l10n_in_gstr_section(missing._get_l10n_in_tax_tag_ids())
            for section, section_lines in computed.items():
                for line in section_lines:
                    sections[line] = section
        return sections

    def _om_base_values(self, lines):
        """One dict per base line with its section, rate, taxable value and the tax amounts allocated to it, sales
        positive (credit notes negative)."""
        currency = self.currency_id
        heads = self._om_tax_heads()
        sections = self._om_sections(lines)
        result = []
        for move, move_lines in lines.grouped('move_id').items():
            bases = []
            for line in move_lines.filtered(lambda l: l.display_type == 'product'):
                bases.append({
                    'line': line, 'move': move, 'core_section': sections.get(line, 'sale_out_of_scope'),
                    'rate': self._om_line_rate(line.tax_ids), 'taxable_value': -line.balance,
                    'taxes': line.tax_ids.flatten_taxes_hierarchy(), 'quantity': line.quantity,
                    **dict.fromkeys(TAX_HEADS, 0.0),
                })
            for line in move_lines.filtered(lambda l: l.display_type == 'tax'):
                head = next((heads[tag] for tag in line.tax_tag_ids.ids if tag in heads), None)
                if not head:
                    continue
                amount = -line.balance
                targets = [base for base in bases if line.tax_line_id in base['taxes']]
                if not targets:
                    base = {
                        'line': line, 'move': move, 'core_section': sections.get(line, 'sale_out_of_scope'),
                        'rate': self._om_tax_rate(line.tax_line_id), 'taxable_value': 0.0, 'taxes': line.tax_line_id,
                        'quantity': 0.0, **dict.fromkeys(TAX_HEADS, 0.0),
                    }
                    bases.append(base)
                    targets = [base]
                weights = [abs(base['taxable_value']) for base in targets]
                total = sum(weights) or len(targets)
                left = amount
                for index, base in enumerate(targets):
                    if index == len(targets) - 1:
                        share = left
                    else:
                        share = currency.round(amount * (weights[index] or 1.0) / total)
                    base[head] += share
                    left -= share
            result += bases
        return result

    def _om_document_values(self, move):
        commercial = move.commercial_partner_id
        return {
            'partner_id': commercial.id,
            'gstin': gstin_tools.clean(move.l10n_in_gstin or commercial.vat) or False,
            'partner_name': commercial.name,
            'doc_number': move.name,
            'doc_date': move.invoice_date or move.date,
            'doc_value': abs(move.amount_total_signed),
            'pos_state_id': move.l10n_in_state_id.id,
            'ecommerce_gstin': gstin_tools.clean(move.l10n_in_reseller_partner_id.vat) or False,
        }

    def _om_supply_type(self, move):
        """Supplies to an SEZ and exports are inter-state, otherwise the place of supply decides."""
        if move.l10n_in_gst_treatment in ('special_economic_zone', 'overseas'):
            return 'inter'
        pos = move.l10n_in_state_id
        return 'intra' if pos and pos == move.company_id.state_id else 'inter'

    def _om_hsn_uqc(self, line, hsn):
        """GST UQC of the unit (UNT from UNT-UNITS); NA for services (SAC codes start with 99)."""
        if hsn and hsn.startswith('99'):
            return 'NA'
        return (line.product_uom_id.l10n_in_code or '').split('-')[0] or False

    def _om_compute_rows(self):
        """The values of the return lines computed from the books: (list of dicts, note on the scope)."""
        self.ensure_one()
        companies, note = self._om_scope()
        lines = self._om_sale_lines(companies)
        rows = {}
        currency = self.currency_id
        b2b_treatments = self.env['account.move']._l10n_in_get_b2b_gst_treatments()

        def add(key, values, amounts):
            row = rows.get(key)
            if row is None:
                row = rows[key] = {**values, **dict.fromkeys(AMOUNT_FIELDS, 0.0), 'move_ids': set(), 'om_key': key}
            for name, amount in amounts.items():
                row[name] += amount
            return row

        for base in self._om_base_values(lines):
            move, line = base['move'], base['line']
            core = base['core_section']
            amounts = {name: base[name] for name in ('taxable_value',) + TAX_HEADS}
            if core in CORE_SECTIONS:
                section, doc_type, reverse_charge = CORE_SECTIONS[core]
                if section in DOCUMENT_SECTIONS:
                    sign = -1.0 if section in NOTE_SECTIONS and move.move_type == 'out_refund' else 1.0
                    values = {
                        'section': section, 'doc_type': doc_type, 'reverse_charge': reverse_charge,
                        'rate': base['rate'], 'move_id': move.id, 'supply_type': self._om_supply_type(move),
                        **self._om_document_values(move),
                    }
                    if section in NOTE_SECTIONS:
                        values['note_type'] = 'C' if move.move_type == 'out_refund' else 'D'
                    if section == 'exp':
                        values.update({
                            'port_code': move.l10n_in_shipping_port_code_id.code or False,
                            'shipping_bill_number': move.l10n_in_shipping_bill_number or False,
                            'shipping_bill_date': move.l10n_in_shipping_bill_date,
                        })
                    key = '%s|%s|%s|%s|%s' % (section, move.id, doc_type, reverse_charge, base['rate'])
                    row = add(key, values, {name: sign * amount for name, amount in amounts.items()})
                elif section == 'b2cs':
                    etin = gstin_tools.clean(move.l10n_in_reseller_partner_id.vat) or False
                    supply_type = self._om_supply_type(move)
                    key = 'b2cs|%s|%s|%s|%s' % (move.l10n_in_state_id.id, base['rate'], supply_type, etin)
                    row = add(key, {'section': 'b2cs', 'pos_state_id': move.l10n_in_state_id.id,
                                    'rate': base['rate'], 'supply_type': supply_type, 'ecommerce_gstin': etin},
                              amounts)
                else:  # nil rated, exempt, non-GST
                    registered = move.l10n_in_gst_treatment in b2b_treatments
                    supply_type = self._om_supply_type(move)
                    nil_type = ('INTRA' if supply_type == 'intra' else 'INTR') + ('B2B' if registered else 'B2C')
                    column = {'nil': 'nil_amount', 'exempt': 'exempt_amount', 'non_gst': 'non_gst_amount'}[doc_type]
                    row = add('nil|%s' % nil_type, {'section': 'nil', 'nil_supply_type': nil_type},
                              {column: base['taxable_value']})
                row['move_ids'].add(move.id)
            if core in HSN_CORE_SECTIONS:
                registered = move.l10n_in_gst_treatment in b2b_treatments
                section = 'hsn_b2b' if registered else 'hsn_b2c'
                hsn = self.env['account.move']._l10n_in_extract_digits(line.l10n_in_hsn_code) or False
                uqc = self._om_hsn_uqc(line, hsn)
                key = '%s|%s|%s|%s' % (section, hsn, uqc, base['rate'])
                quantity = base['quantity'] if line.display_type == 'product' else 0.0
                if move.move_type == 'out_refund':
                    quantity = -quantity
                row = add(key, {'section': section, 'hsn_code': hsn, 'uqc': uqc, 'rate': base['rate'],
                                'description': line.product_id.name or line.name or False},
                          {**amounts, 'quantity': quantity})
                row['move_ids'].add(move.id)

        values_list = []
        for row in rows.values():
            for name in AMOUNT_FIELDS:
                if name != 'quantity':
                    row[name] = currency.round(row[name])
            row['move_ids'] = [(6, 0, sorted(row['move_ids']))]
            values_list.append(row)
        values_list += self._om_document_rows(companies)
        values_list += self._om_advance_rows(companies)
        return values_list, note

    def _om_document_rows(self, companies):
        """Table 13: invoices, debit notes and credit notes of the sales journals by series, cancelled counted."""
        moves = self.env['account.move'].with_context(allowed_company_ids=companies.ids).search([
            ('company_id', 'in', companies.ids),
            ('journal_id.type', '=', 'sale'),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', 'in', ('posted', 'cancel')),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('name', 'not in', ('/', False)),
        ], order='sequence_prefix, sequence_number')
        groups = defaultdict(lambda: self.env['account.move'])
        for move in moves:
            if move.move_type == 'out_refund':
                nature = '5'
            elif move.debit_origin_id:
                nature = '4'
            else:
                nature = '1'
            groups[nature, move.journal_id.id, move.sequence_prefix] |= move
        rows = []
        for (nature, journal_id, prefix), series in sorted(groups.items(), key=lambda item: (
                int(item[0][0]), item[0][1], item[0][2] or '')):
            series = series.sorted('sequence_number')
            rows.append({
                'section': 'doc',
                'doc_nature': nature,
                'serial_from': series[0].name,
                'serial_to': series[-1].name,
                'total_count': len(series),
                'cancelled_count': len(series.filtered(lambda m: m.state == 'cancel')),
                'sequence_gap': series[-1].sequence_number - series[0].sequence_number + 1 - len(series),
                'move_ids': [(6, 0, series.ids)],
                'om_key': 'doc|%s|%s|%s' % (nature, journal_id, prefix),
            })
        return rows

    def _om_advance_rows(self, companies):
        """Hook: AT and ATADJ rows from the advances received with GST. Without a module recording GST on advances,
        they are entered by hand."""
        return []

    def action_compute(self):
        Line = self.env['om.l10n.in.gstr1.line'].with_context(om_gstr1_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the return to draft to compute it again."))
            values_list, note = record._om_compute_rows()
            manual = record.line_ids.filtered('is_manual')
            (record.line_ids - manual).with_context(om_gstr1_compute=True).unlink()
            kept = set(manual.mapped('om_key'))
            Line.create([{**values, 'return_id': record.id} for values in values_list
                         if values['om_key'] not in kept])
            record.write({
                'compute_date': fields.Datetime.now(),
                'scope_note': note,
                'json_file': False,
                'json_filename': False,
                'xlsx_file': False,
                'xlsx_filename': False,
            })
        return True

    # ------------------------------------------------------------------
    # Files and states
    # ------------------------------------------------------------------

    def _om_check_files(self):
        self.ensure_one()
        errors = self._om_errors()
        if errors:
            raise UserError(_("The files cannot be created:\n%(errors)s", errors='\n'.join(errors)))

    def _om_file_header(self):
        return {'gstin': gstin_tools.clean(self.company_id.vat), 'fp': self.date_to.strftime('%m%Y'),
                'version': self.env['ir.config_parameter'].sudo().get_str(
                    'om_l10n_in_gstr1.json_version', gstr1_file.DEFAULT_VERSION)}

    def _om_file_lines(self):
        return [line._om_file_values() for line in self.line_ids]

    def _om_json_data(self):
        self.ensure_one()
        return gstr1_file.build_json(self._om_file_header(), self._om_file_lines())

    def action_generate_files(self):
        for record in self:
            record._om_check_files()
            base = 'GSTR1_%s_%s' % (gstin_tools.clean(record.company_id.vat), record.date_to.strftime('%m%Y'))
            data = json.dumps(record._om_json_data(), indent=1, ensure_ascii=False).encode('utf-8')
            workbook = gstr1_file.build_xlsx(record._om_file_header(), record._om_file_lines())
            record.write({
                'json_file': BinaryBytes(data, base + '.json'),
                'json_filename': base + '.json',
                'xlsx_file': BinaryBytes(workbook, base + '.xlsx'),
                'xlsx_filename': base + '.xlsx',
            })
        return True

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the return before marking it as filed."))
            if not record.arn or not record.filing_date:
                raise UserError(_("Give the ARN and the filing date of the return first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        locked = set(vals) - {'state', 'arn', 'filing_date', 'message_main_attachment_id'}
        if locked and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()

    def action_view_section(self):
        """Lines of one section in a list (from the summary buttons)."""
        self.ensure_one()
        section = self.env.context.get('om_section')
        return {
            'type': 'ir.actions.act_window',
            'name': '%s - %s' % (self.name, dict(SECTIONS).get(section, '')),
            'res_model': 'om.l10n.in.gstr1.line',
            'view_mode': 'list,form',
            'domain': [('return_id', '=', self.id), ('section', '=', section)],
            'context': {'default_return_id': self.id, 'default_section': section},
        }


class L10nInGstr1Line(models.Model):
    _name = 'om.l10n.in.gstr1.line'
    _description = 'GSTR-1 Return Line'
    _order = 'return_id, section, doc_date, doc_number, rate, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.in.gstr1', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    section = fields.Selection(SECTIONS, required=True, default=lambda self: self.env.context.get('om_section'))
    om_key = fields.Char(copy=False, index=True)
    is_manual = fields.Boolean(
        string='Edited', readonly=True,
        help="Changed or added by hand: kept when the return is computed again.")
    move_id = fields.Many2one('account.move', string='Document', check_company=True)
    move_ids = fields.Many2many('account.move', string='Journal Entries', check_company=True)
    partner_id = fields.Many2one('res.partner', string='Recipient')
    gstin = fields.Char(string='GSTIN/UIN')
    partner_name = fields.Char(string='Receiver Name')
    doc_number = fields.Char(string='Number')
    doc_date = fields.Date(string='Date')
    doc_value = fields.Monetary(string='Document Value')
    note_type = fields.Selection([('C', 'Credit Note'), ('D', 'Debit Note')], string='Note Type')
    doc_type = fields.Selection(DOC_TYPES, string='Type')
    reverse_charge = fields.Boolean(string='Reverse Charge')
    pos_state_id = fields.Many2one('res.country.state', string='Place of Supply',
                                   domain="[('country_id.code', '=', 'IN')]")
    supply_type = fields.Selection([('inter', 'Inter-state'), ('intra', 'Intra-state')], string='Supply Type')
    ecommerce_gstin = fields.Char(string='E-Commerce GSTIN')
    port_code = fields.Char(string='Port Code')
    shipping_bill_number = fields.Char(string='Shipping Bill No.')
    shipping_bill_date = fields.Date(string='Shipping Bill Date')
    rate = fields.Float(string='Rate (%)', digits=(16, 2))
    taxable_value = fields.Monetary(string='Taxable Value')
    igst = fields.Monetary(string='IGST')
    cgst = fields.Monetary(string='CGST')
    sgst = fields.Monetary(string='SGST/UTGST')
    cess = fields.Monetary(string='Cess')
    nil_supply_type = fields.Selection(NIL_SUPPLY_TYPES, string='Supply')
    nil_amount = fields.Monetary(string='Nil Rated')
    exempt_amount = fields.Monetary(string='Exempted')
    non_gst_amount = fields.Monetary(string='Non-GST')
    hsn_code = fields.Char(string='HSN/SAC')
    description = fields.Char(string='Description')
    uqc = fields.Char(string='UQC')
    quantity = fields.Float(string='Quantity', digits='Product Unit')
    doc_nature = fields.Selection(DOC_NATURES, string='Nature of Document')
    serial_from = fields.Char(string='Sr. No. From')
    serial_to = fields.Char(string='Sr. No. To')
    total_count = fields.Integer(string='Total Number')
    cancelled_count = fields.Integer(string='Cancelled')
    net_count = fields.Integer(string='Net Issued', compute='_compute_net_count')
    sequence_gap = fields.Integer(string='Missing Numbers', readonly=True)
    issues = fields.Char(compute='_compute_issues')
    has_error = fields.Boolean(compute='_compute_issues')
    has_warning = fields.Boolean(compute='_compute_issues')

    @api.depends('total_count', 'cancelled_count')
    def _compute_net_count(self):
        for line in self:
            line.net_count = line.total_count - line.cancelled_count

    @api.depends('section', 'gstin', 'doc_number', 'pos_state_id', 'rate', 'igst', 'cgst', 'sgst', 'hsn_code', 'uqc',
                 'supply_type', 'port_code', 'shipping_bill_number', 'shipping_bill_date', 'taxable_value',
                 'sequence_gap', 'total_count', 'cancelled_count')
    def _compute_issues(self):
        for line in self:
            issues = line._om_issues()
            line.issues = '; '.join(message for _level, message in issues)
            line.has_error = any(level == 'error' for level, _message in issues)
            line.has_warning = not line.has_error and bool(issues)

    def _om_label(self):
        self.ensure_one()
        if self.section in DOCUMENT_SECTIONS:
            return self.doc_number or ''
        if self.section in ('b2cs', 'at', 'atadj'):
            return '%s %s%%' % (self.pos_state_id.name or '', gstr1_file.number(self.rate))
        if self.section == 'nil':
            return dict(NIL_SUPPLY_TYPES).get(self.nil_supply_type, '')
        if self.section in ('hsn_b2b', 'hsn_b2c'):
            return '%s %s%%' % (self.hsn_code or '', gstr1_file.number(self.rate))
        return '%s - %s' % (self.serial_from or '', self.serial_to or '')

    def _om_sign(self):
        """-1 for the credit notes (their amounts are stored positive), 1 otherwise."""
        return -1 if self.section in NOTE_SECTIONS and self.note_type == 'C' else 1

    def _om_issues(self):
        """[(level, message)] of the line, 'error' blocks the files."""
        self.ensure_one()
        issues = []
        section = self.section
        company = self.return_id.company_id
        if section in ('b2b', 'cdnr'):
            problem = gstin_tools.problem(self.gstin)
            if problem == 'missing':
                issues.append(('error', _("The GSTIN of the recipient is missing.")))
            elif problem in ('format', 'checksum'):
                issues.append(('error', _("The GSTIN %(gstin)s is not valid.", gstin=self.gstin)))
            elif problem == 'other':
                issues.append(('warning', _("%(gstin)s is not the GSTIN of a regular taxpayer (UIN or other "
                                            "identifier): check it.", gstin=self.gstin)))
            partner_state = self.partner_id.state_id.l10n_in_tin
            if problem in (None, 'other') and partner_state and gstin_tools.state_code(self.gstin) != partner_state:
                issues.append(('warning', _("The GSTIN starts with %(code)s but the state of the recipient has the "
                                            "code %(state)s.", code=gstin_tools.state_code(self.gstin),
                                            state=partner_state)))
        if section in DOCUMENT_SECTIONS:
            if not self.doc_number or not gstin_tools.DOCUMENT_NUMBER.match(self.doc_number):
                issues.append(('error', _("The number must have at most 16 characters: letters, digits, '-' and "
                                          "'/'.")))
            if not self.doc_date:
                issues.append(('error', _("The date is missing.")))
        needs_pos = section in ('b2b', 'b2cl', 'b2cs', 'cdnr', 'at', 'atadj') or (
            section == 'cdnur' and self.doc_type == 'B2CL')
        if needs_pos and not self.pos_state_id.l10n_in_tin:
            issues.append(('error', _("The place of supply is missing.")))
        if needs_pos and self.pos_state_id and company:
            intra = self.pos_state_id == company.state_id
            if intra and self.doc_type not in ('SEWP', 'SEWOP') and not self.currency_id.is_zero(self.igst):
                issues.append(('error', _("The place of supply is the state of the company but IGST is charged: "
                                          "intra-state supplies carry CGST and SGST.")))
            if not intra and (not self.currency_id.is_zero(self.cgst) or not self.currency_id.is_zero(self.sgst)):
                issues.append(('error', _("The place of supply is another state but CGST/SGST is charged: "
                                          "inter-state supplies carry IGST.")))
        if section == 'exp':
            if not self.shipping_bill_number or not self.shipping_bill_date:
                issues.append(('warning', _("The shipping bill number and date are missing (they can also be added "
                                            "on the portal later).")))
            if not self.port_code:
                issues.append(('warning', _("The port code is missing.")))
            elif len(self.port_code) != 6:
                issues.append(('warning', _("The port code %(code)s does not have 6 characters.",
                                            code=self.port_code)))
        if section in ('hsn_b2b', 'hsn_b2c'):
            digits = int(company.l10n_in_hsn_code_digit or 0)
            level = 'error' if section == 'hsn_b2b' or digits == 6 else 'warning'
            if not self.hsn_code:
                issues.append(('error', _("The HSN/SAC code is missing on the invoice lines.")))
            elif not gstin_tools.HSN.match(self.hsn_code):
                issues.append(('error', _("The HSN/SAC code %(code)s must have 4, 6 or 8 digits.",
                                          code=self.hsn_code)))
            elif len(self.hsn_code) < digits:
                issues.append((level, _("The HSN/SAC code %(code)s has fewer than the %(digits)s digits required "
                                        "by the turnover of the company.", code=self.hsn_code, digits=digits)))
            if not self.uqc and not (self.hsn_code or '').startswith('99'):
                issues.append(('warning', _("The unit has no GST UQC: OTH (others) is used.")))
        if section in ('b2cs', 'hsn_b2b', 'hsn_b2c') and self.currency_id.compare_amounts(self.taxable_value, 0) < 0:
            issues.append(('warning', _("The taxable value is negative (more credit notes than sales).")))
        if section == 'doc':
            if self.cancelled_count > self.total_count:
                issues.append(('error', _("More documents cancelled than issued.")))
            if self.sequence_gap:
                issues.append(('warning', _("%(count)s numbers are missing between %(start)s and %(end)s.",
                                            count=self.sequence_gap, start=self.serial_from, end=self.serial_to)))
        return issues

    @api.onchange('rate', 'taxable_value', 'pos_state_id')
    def _onchange_advance_tax(self):
        """Advances entered by hand: tax of the rate on the advance, IGST between states, CGST and SGST inside."""
        for line in self:
            if line.section not in ('at', 'atadj') or not line.pos_state_id:
                continue
            tax = line.currency_id.round(line.taxable_value * line.rate / 100.0)
            if line.pos_state_id == line.return_id.company_id.state_id:
                half = line.currency_id.round(tax / 2.0)
                line.update({'supply_type': 'intra', 'igst': 0.0, 'cgst': half, 'sgst': tax - half})
            else:
                line.update({'supply_type': 'inter', 'igst': tax, 'cgst': 0.0, 'sgst': 0.0})

    def _om_file_values(self):
        self.ensure_one()
        values = {name: self[name] for name in (
            'section', 'gstin', 'partner_name', 'doc_number', 'doc_date', 'doc_value', 'note_type', 'doc_type',
            'reverse_charge', 'supply_type', 'ecommerce_gstin', 'port_code', 'shipping_bill_number',
            'shipping_bill_date', 'rate', 'taxable_value', 'igst', 'cgst', 'sgst', 'cess', 'nil_supply_type',
            'nil_amount', 'exempt_amount', 'non_gst_amount', 'hsn_code', 'description', 'uqc', 'quantity',
            'doc_nature', 'serial_from', 'serial_to', 'total_count', 'cancelled_count')}
        values['pos'] = self.pos_state_id.l10n_in_tin or ''
        values['pos_name'] = self.pos_state_id.name or ''
        values['uqc_name'] = 'NA' if self.uqc == 'NA' else self.env['uom.uom'].search(
            [('l10n_in_code', '=like', (self.uqc or 'OTH') + '-%')], limit=1).l10n_in_code or 'OTH-OTHERS'
        return values

    def _om_check_editable(self):
        if not self.env.context.get('om_gstr1_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_gstr1_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        for line in lines.filtered(lambda l: not l.om_key):
            line.om_key = 'manual|%s' % line.id
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_gstr1_compute') and MANUAL_FIELDS.intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_view_moves(self):
        self.ensure_one()
        moves = self.move_ids | self.move_id
        action = {
            'type': 'ir.actions.act_window',
            'name': _("Documents"),
            'res_model': 'account.move',
            'context': {'create': False},
        }
        if len(moves) == 1:
            action.update({'view_mode': 'form', 'res_id': moves.id})
        else:
            action.update({'view_mode': 'list,form', 'domain': [('id', 'in', moves.ids)]})
        return action

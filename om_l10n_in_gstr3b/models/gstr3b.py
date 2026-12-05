import json
from collections import defaultdict

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_l10n_in_gstr1.models import gstin as gstin_tools
from . import gstr3b_file

HEADS = ('igst', 'cgst', 'sgst', 'cess')
ALL = ('taxable_value',) + HEADS
# (code, table, columns): columns of the line in the form and in the JSON
LINES = [
    ('3.1a', '3.1', ALL),
    ('3.1b', '3.1', ('taxable_value', 'igst', 'cess')),
    ('3.1c', '3.1', ('taxable_value',)),
    ('3.1d', '3.1', ALL),
    ('3.1e', '3.1', ('taxable_value',)),
    ('3.1.1i', '3.1.1', ALL),
    ('3.1.1ii', '3.1.1', ('taxable_value',)),
    ('4A1', '4', HEADS),
    ('4A2', '4', HEADS),
    ('4A3', '4', HEADS),
    ('4A4', '4', HEADS),
    ('4A5', '4', HEADS),
    ('4B1', '4', HEADS),
    ('4B2', '4', HEADS),
    ('4D1', '4', HEADS),
    ('4D2', '4', HEADS),
    ('5gst', '5', ('inter', 'intra')),
    ('5ngst', '5', ('inter', 'intra')),
]
# labels of the lines (a dict: the .pot extractor misreads _lt() calls inside tuple rows)
LABELS = {
    '3.1a': _lt("(a) Outward taxable supplies (other than zero rated, nil rated and exempted)"),
    '3.1b': _lt("(b) Outward taxable supplies (zero rated)"),
    '3.1c': _lt("(c) Other outward supplies (nil rated, exempted)"),
    '3.1d': _lt("(d) Inward supplies (liable to reverse charge)"),
    '3.1e': _lt("(e) Non-GST outward supplies"),
    '3.1.1i': _lt("(i) Taxable supplies on which the electronic commerce operator pays tax u/s 9(5) "
                  "(furnished by the operator)"),
    '3.1.1ii': _lt("(ii) Taxable supplies made through an electronic commerce operator that pays tax u/s "
                   "9(5) (furnished by the supplier)"),
    '4A1': _lt("(A)(1) Import of goods"),
    '4A2': _lt("(A)(2) Import of services"),
    '4A3': _lt("(A)(3) Inward supplies liable to reverse charge (other than 1 and 2)"),
    '4A4': _lt("(A)(4) Inward supplies from ISD"),
    '4A5': _lt("(A)(5) All other ITC"),
    '4B1': _lt("(B)(1) Reversed as per rules 38, 42 and 43 of the CGST Rules and section 17(5)"),
    '4B2': _lt("(B)(2) Reversed: others"),
    '4D1': _lt("(D)(1) ITC reclaimed which was reversed under 4(B)(2) in an earlier tax period"),
    '4D2': _lt("(D)(2) Ineligible ITC under section 16(4) and ITC restricted due to PoS rules"),
    '5gst': _lt("From a supplier under composition scheme, exempt and nil rated supply"),
    '5ngst': _lt("Non-GST supply"),
}
CATEGORIES_32 = [('unreg', 'Unregistered Persons'), ('comp', 'Composition Taxable Persons'), ('uin', 'UIN Holders')]
# section of the GST localization on the journal items -> line of table 3.1 / 3.1.1
SALE_LINES = {
    'sale_b2b_regular': '3.1a', 'sale_b2cl': '3.1a', 'sale_b2cs': '3.1a', 'sale_deemed_export': '3.1a',
    'sale_cdnr_regular': '3.1a', 'sale_cdnr_deemed_export': '3.1a', 'sale_cdnur_b2cl': '3.1a',
    'sale_exp_wp': '3.1b', 'sale_exp_wop': '3.1b', 'sale_sez_wp': '3.1b', 'sale_sez_wop': '3.1b',
    'sale_cdnr_sez_wp': '3.1b', 'sale_cdnr_sez_wop': '3.1b', 'sale_cdnur_exp_wp': '3.1b',
    'sale_cdnur_exp_wop': '3.1b',
    # the tax of a supply under reverse charge is paid by the recipient: value only, with nil rated and exempt
    'sale_b2b_rcm': '3.1c', 'sale_cdnr_rcm': '3.1c',
    'sale_nil_rated': '3.1c', 'sale_exempt': '3.1c',
    'sale_non_gst_supplies': '3.1e',
    'sale_eco_9_5': '3.1.1ii',
}
# purchases: section -> (line of table 4 A, reverse charge)
PURCHASE_ITC = {
    'purchase_imp_goods': ('4A1', False),
    'purchase_imp_services': ('4A2', True),
    'purchase_b2b_rcm': ('4A3', True), 'purchase_b2c_rcm': ('4A3', True), 'purchase_cdnr_rcm': ('4A3', True),
    'purchase_cdnur_rcm': ('4A3', True),
    'purchase_b2b_regular': ('4A5', False), 'purchase_cdnr_regular': ('4A5', False),
}
PURCHASE_EXEMPT = {
    'purchase_nil_rated': '5gst', 'purchase_exempt': '5gst', 'purchase_composition_supplies': '5gst',
    'purchase_non_gst_supplies': '5ngst',
}
AMOUNT_FIELDS = ('taxable_value', 'igst', 'cgst', 'sgst', 'cess', 'inter', 'intra')
TAXABLE_32 = {'unregistered': 'unreg', 'consumer': 'unreg', 'composition': 'comp', 'uin_holders': 'uin'}


class L10nInGstr3b(models.Model):
    _name = 'om.l10n.in.gstr3b'
    _description = 'GSTR-3B Return'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a GSTR-3B return of this company for this period.",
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
    gstr1_id = fields.Many2one(
        'om.l10n.in.gstr1', string='GSTR-1', compute='_compute_gstr1_id',
        help="GSTR-1 return of the same company and period, used in the comparison. Without one, the GSTR-1 "
             "figures are computed from the books.")
    line_ids = fields.One2many('om.l10n.in.gstr3b.line', 'return_id', string='Lines')
    outward_line_ids = fields.One2many('om.l10n.in.gstr3b.line', 'return_id',
                                       domain=[('table', 'in', ('3.1', '3.1.1'))])
    interstate_line_ids = fields.One2many('om.l10n.in.gstr3b.line', 'return_id', domain=[('table', '=', '3.2')])
    itc_line_ids = fields.One2many('om.l10n.in.gstr3b.line', 'return_id', domain=[('table', '=', '4')])
    inward_line_ids = fields.One2many('om.l10n.in.gstr3b.line', 'return_id', domain=[('table', '=', '5')])
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    scope_note = fields.Text(string='Companies Left Out', readonly=True, copy=False)
    itc_net_html = fields.Html(string='Net ITC', compute='_compute_panels', sanitize=False)
    payment_html = fields.Html(string='Tax Payable', compute='_compute_panels', sanitize=False)
    compare_html = fields.Html(string='GSTR-1 Comparison', compute='_compute_panels', sanitize=False)
    difference_count = fields.Integer(compute='_compute_panels')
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
                record.name = _("GSTR-3B")
            elif record.period_type == 'quarterly':
                record.name = _("GSTR-3B %(start)s - %(end)s", start=record.date_from.strftime('%b'),
                                end=record.date_to.strftime('%b %Y'))
            else:
                record.name = _("GSTR-3B %(period)s", period=record.date_from.strftime('%b %Y'))

    @api.constrains('date_from', 'period_type')
    def _check_period(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(_("The period starts on the first day of a month."))
            if record.period_type == 'quarterly' and record.date_from.month not in (1, 4, 7, 10):
                raise ValidationError(_("A quarter starts in April, July, October or January."))

    @api.depends('company_id', 'date_from', 'date_to')
    def _compute_gstr1_id(self):
        for record in self:
            record.gstr1_id = record.date_from and self.env['om.l10n.in.gstr1'].search([
                ('company_id', '=', record.company_id.id), ('date_from', '=', record.date_from),
                ('date_to', '=', record.date_to)], limit=1)

    def _om_totals(self, code):
        """{field: amount} of a line code (3.2 lines added up)."""
        lines = self.line_ids.filtered(lambda line: line.code == code)
        return {name: sum(lines.mapped(name)) for name in AMOUNT_FIELDS}

    def _om_itc_net(self):
        """4(C) = 4(A) - 4(B), per tax."""
        net = dict.fromkeys(HEADS, 0.0)
        for code in ('4A1', '4A2', '4A3', '4A4', '4A5'):
            for head, amount in self._om_totals(code).items():
                if head in net:
                    net[head] += amount
        for code in ('4B1', '4B2'):
            for head, amount in self._om_totals(code).items():
                if head in net:
                    net[head] -= amount
        return net

    def _om_payment(self):
        """Table 6.1 estimated: tax payable (other than reverse charge) set off with the net ITC in the order of
        sections 49, 49A and 49B of the CGST Act and rule 88A (IGST credit on IGST, then CGST, then SGST; CGST
        credit on CGST then IGST; SGST credit on SGST then IGST; cess on cess), the rest and the reverse charge
        tax paid in cash. {head: {payable, rcm, itc_igst, itc_cgst, itc_sgst, itc_cess, cash, rcm_cash}}."""
        self.ensure_one()
        currency = self.currency_id
        payable = dict.fromkeys(HEADS, 0.0)
        for code in ('3.1a', '3.1b', '3.1.1i'):
            for head in HEADS:
                payable[head] += self._om_totals(code)[head]
        rcm = {head: self._om_totals('3.1d')[head] for head in HEADS}
        credit = {head: max(amount, 0.0) for head, amount in self._om_itc_net().items()}
        left = {head: max(amount, 0.0) for head, amount in payable.items()}
        used = {head: dict.fromkeys(HEADS, 0.0) for head in HEADS}  # used[liability][credit]

        def use(credit_head, liability_head):
            amount = currency.round(min(credit[credit_head], left[liability_head]))
            credit[credit_head] -= amount
            left[liability_head] -= amount
            used[liability_head][credit_head] += amount

        for liability_head in ('igst', 'cgst', 'sgst'):
            use('igst', liability_head)
        use('cgst', 'cgst')
        use('cgst', 'igst')
        use('sgst', 'sgst')
        use('sgst', 'igst')
        use('cess', 'cess')
        return {head: {
            'payable': payable[head], 'rcm': rcm[head],
            **{'itc_%s' % credit_head: used[head][credit_head] for credit_head in HEADS},
            'cash': currency.round(left[head]), 'rcm_cash': rcm[head],
        } for head in HEADS}

    def _om_gstr1_buckets(self):
        """GSTR-1 liability by line of table 3.1: {code: {field: amount}}, from the GSTR-1 return of the period,
        else computed from the books."""
        self.ensure_one()
        if self.gstr1_id:
            rows = [dict(line._om_file_values(), _sign=line._om_sign()) for line in self.gstr1_id.line_ids]
        else:
            draft = self.env['om.l10n.in.gstr1'].new({
                'company_id': self.company_id.id, 'date_from': self.date_from, 'period_type': self.period_type})
            values_list, _note = draft._om_compute_rows()
            rows = [dict(values, _sign=-1 if values.get('note_type') == 'C' else 1) for values in values_list]
        buckets = {code: dict.fromkeys(ALL, 0.0) for code in ('3.1a', '3.1b', '3.1c', '3.1e')}

        def add(code, row, sign, names=ALL):
            for name in names:
                buckets[code][name] += sign * (row.get(name) or 0.0)

        for row in rows:
            section, sign = row['section'], row['_sign']
            doc_type, reverse_charge = row.get('doc_type'), row.get('reverse_charge')
            if section in ('b2b', 'cdnr'):
                if reverse_charge:
                    add('3.1c', row, sign, ('taxable_value',))
                elif doc_type in ('SEWP', 'SEWOP'):
                    add('3.1b', row, sign)
                else:
                    add('3.1a', row, sign)
            elif section in ('b2cl', 'b2cs', 'at'):
                add('3.1a', row, 1)
            elif section == 'atadj':
                add('3.1a', row, -1)
            elif section == 'cdnur':
                add('3.1a' if doc_type == 'B2CL' else '3.1b', row, sign)
            elif section == 'exp':
                add('3.1b', row, 1)
            elif section == 'nil':
                buckets['3.1c']['taxable_value'] += (row.get('nil_amount') or 0.0) + (row.get('exempt_amount') or 0.0)
                buckets['3.1e']['taxable_value'] += row.get('non_gst_amount') or 0.0
        currency = self.currency_id
        return {code: {name: currency.round(amount) for name, amount in values.items()}
                for code, values in buckets.items()}

    @api.depends('line_ids.taxable_value', 'line_ids.igst', 'line_ids.cgst', 'line_ids.sgst', 'line_ids.cess',
                 'compute_date', 'gstr1_id')
    def _compute_panels(self):
        labels = {code: str(label) for code, label in LABELS.items()}
        for record in self:
            if not record.compute_date:
                record.itc_net_html = record.payment_html = record.compare_html = False
                record.difference_count = 0
                continue
            fmt = record.currency_id.format
            net = record._om_itc_net()
            html = Markup('<table class="table table-sm"><thead><tr><th></th>')
            for header in (_("IGST"), _("CGST"), _("SGST/UTGST"), _("Cess")):
                html += Markup('<th class="text-end">%s</th>') % header
            html += Markup('</tr></thead><tbody><tr><td>%s</td>') % _("(C) Net ITC available (A) - (B)")
            for head in HEADS:
                html += Markup('<td class="text-end fw-bold">%s</td>') % fmt(net[head])
            record.itc_net_html = html + Markup('</tr></tbody></table>')

            payment = record._om_payment()
            headers = (_("Tax"), _("Payable (other than reverse charge)"), _("ITC IGST"), _("ITC CGST"),
                       _("ITC SGST/UTGST"), _("ITC Cess"), _("Cash"), _("Reverse charge (cash)"))
            html = Markup('<table class="table table-sm table-striped"><thead><tr>')
            for index, header in enumerate(headers):
                html += Markup('<th class="%s">%s</th>') % ('text-end' if index else '', header)
            html += Markup('</tr></thead><tbody>')
            names = {'igst': _("Integrated Tax"), 'cgst': _("Central Tax"), 'sgst': _("State/UT Tax"),
                     'cess': _("Cess")}
            for head in HEADS:
                values = payment[head]
                html += Markup('<tr><td>%s</td>') % names[head]
                for key in ('payable', 'itc_igst', 'itc_cgst', 'itc_sgst', 'itc_cess', 'cash', 'rcm_cash'):
                    html += Markup('<td class="text-end">%s</td>') % fmt(values[key])
                html += Markup('</tr>')
            html += Markup('</tbody></table><p class="text-muted small">%s</p>') % _(
                "Estimate: the GST portal computes the set-off when the return is filed.")
            record.payment_html = html

            gstr1 = record._om_gstr1_buckets()
            differences = 0
            html = Markup('<p>%s</p>') % (
                _("Compared with %(name)s.", name=record.gstr1_id.name) if record.gstr1_id
                else _("No GSTR-1 return for this period: GSTR-1 figures computed from the books."))
            html += Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th>') % (_("Line"), _("Value"))
            for header in (_("Taxable Value"), _("IGST"), _("CGST"), _("SGST/UTGST"), _("Cess")):
                html += Markup('<th class="text-end">%s</th>') % header
            html += Markup('</tr></thead><tbody>')
            for code in ('3.1a', '3.1b', '3.1c', '3.1e'):
                books = record._om_totals(code)
                rows = ((_("GSTR-1"), gstr1[code], ''), (_("GSTR-3B"), books, ''))
                difference = {name: record.currency_id.round(books[name] - gstr1[code][name]) for name in ALL}
                for index, (title, values, _css) in enumerate(rows):
                    html += Markup('<tr>%s<td>%s</td>') % (
                        Markup('<td rowspan="3">%s</td>') % labels[code] if not index else Markup(''), title)
                    for name in ALL:
                        html += Markup('<td class="text-end">%s</td>') % fmt(values[name])
                    html += Markup('</tr>')
                html += Markup('<tr><td class="fw-bold">%s</td>') % _("Difference")
                for name in ALL:
                    css = 'text-end fw-bold text-danger' if not record.currency_id.is_zero(difference[name]) else \
                        'text-end text-success'
                    if not record.currency_id.is_zero(difference[name]):
                        differences += 1
                    html += Markup('<td class="%s">%s</td>') % (css, fmt(difference[name]))
                html += Markup('</tr>')
            record.compare_html = html + Markup('</tbody></table>')
            record.difference_count = differences

    # ------------------------------------------------------------------
    # Collection from the journal items
    # ------------------------------------------------------------------

    def _om_lines(self, companies):
        """Posted product and tax lines of the sales and purchase journals in the period."""
        return self.env['account.move.line'].with_context(allowed_company_ids=companies.ids).search([
            ('company_id', 'in', companies.ids),
            ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('display_type', 'in', ('product', 'tax')),
            ('journal_id.type', 'in', ('sale', 'purchase')),
        ], order='move_id, id')

    def _om_compute_values(self):
        """({code: {field: amount}}, {(category, state id): {taxable_value, igst}}, note) from the books."""
        self.ensure_one()
        gstr1 = self.env['om.l10n.in.gstr1']
        draft = gstr1.new({'company_id': self.company_id.id, 'date_from': self.date_from,
                           'period_type': self.period_type})
        companies, note = draft._om_scope()
        lines = self._om_lines(companies)
        sections = gstr1._om_sections(lines)
        heads = gstr1._om_tax_heads()
        tags = self.env['account.move.line']._get_l10n_in_tax_tag_ids()
        non_itc = self.env['ir.model.data']._xmlid_to_res_id('l10n_in.tax_tag_non_itc')
        other_non_itc = self.env['ir.model.data']._xmlid_to_res_id('l10n_in.tax_tag_other_non_itc')
        base_tags = {tags[head][0] for head in HEADS if tags.get(head)}
        values = {code: dict.fromkeys(AMOUNT_FIELDS, 0.0) for code, _table, _columns in LINES}
        interstate = defaultdict(lambda: {'taxable_value': 0.0, 'igst': 0.0})

        for line in lines:
            section = sections.get(line) or ''
            move = line.move_id
            is_tax = line.display_type == 'tax'
            head = next((heads[tag] for tag in line.tax_tag_ids.ids if tag in heads), None) if is_tax else None
            if section.startswith('sale_'):
                code = SALE_LINES.get(section)
                if not code:
                    continue
                amount = -line.balance
                if not is_tax:
                    values[code]['taxable_value'] += amount
                elif head and code in ('3.1a', '3.1b', '3.1.1i'):
                    values[code][head] += amount
                category = TAXABLE_32.get(move.l10n_in_gst_treatment)
                if code == '3.1a' and category and move.l10n_in_state_id and \
                        move.l10n_in_state_id != move.company_id.state_id:
                    key = (category, move.l10n_in_state_id.id)
                    if not is_tax:
                        interstate[key]['taxable_value'] += amount
                    elif head == 'igst':
                        interstate[key]['igst'] += amount
            elif section.startswith('purchase_'):
                if section in PURCHASE_EXEMPT:
                    if is_tax:
                        continue
                    partner_state = move.commercial_partner_id.state_id
                    intra = partner_state and partner_state == move.company_id.state_id
                    values[PURCHASE_EXEMPT[section]]['intra' if intra else 'inter'] += line.balance
                    continue
                if section not in PURCHASE_ITC:
                    continue
                code, reverse_charge = PURCHASE_ITC[section]
                if not is_tax:
                    if reverse_charge and base_tags.intersection(line.tax_tag_ids.ids):
                        values['3.1d']['taxable_value'] += line.balance
                    continue
                if not head:
                    continue
                # reverse charge: the tagged tax item is the tax payable (credit); the credit taken mirrors it
                amount = -line.balance if reverse_charge else line.balance
                if reverse_charge:
                    values['3.1d'][head] += amount
                values[code][head] += amount
                if non_itc in line.tax_tag_ids.ids:
                    values['4B1'][head] += amount
                elif other_non_itc in line.tax_tag_ids.ids:
                    values['4B2'][head] += amount
        currency = self.currency_id
        values = {code: {name: currency.round(amount) for name, amount in amounts.items()}
                  for code, amounts in values.items()}
        interstate = {key: {name: currency.round(amount) for name, amount in amounts.items()}
                      for key, amounts in interstate.items()}
        return values, interstate, note

    def action_compute(self):
        Line = self.env['om.l10n.in.gstr3b.line'].with_context(om_gstr3b_compute=True)
        sequences = {code: index for index, (code, _table, _columns) in enumerate(LINES, start=1)}
        tables = {code: table for code, table, _columns in LINES}
        labels = {code: str(label) for code, label in LABELS.items()}
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the return to draft to compute it again."))
            values, interstate, note = record._om_compute_values()
            existing = {line._om_key(): line for line in record.line_ids}
            seen = set()
            computed_rows = [(code, False, False, amounts) for code, amounts in values.items()]
            computed_rows += [('3.2', category, state_id, amounts)
                              for (category, state_id), amounts in sorted(interstate.items())]
            for code, category, state_id, amounts in computed_rows:
                key = (code, category or False, state_id or False)
                seen.add(key)
                computed = {'computed_%s' % name: amounts.get(name, 0.0) for name in AMOUNT_FIELDS}
                line = existing.get(key)
                if line:
                    update = dict(computed)
                    if not line.is_manual:
                        update.update({name: amounts.get(name, 0.0) for name in AMOUNT_FIELDS})
                    line.with_context(om_gstr3b_compute=True).write(update)
                    continue
                Line.create({
                    'return_id': record.id, 'code': code, 'table': tables.get(code, '3.2'),
                    'name': labels.get(code) or dict(CATEGORIES_32)[category],
                    'sequence': sequences.get(code, 100), 'category_32': category, 'pos_state_id': state_id,
                    **{name: amounts.get(name, 0.0) for name in AMOUNT_FIELDS}, **computed,
                })
            # 3.2 lines no longer in the books: dropped unless edited by hand
            for key, line in existing.items():
                if key not in seen:
                    if line.is_manual:
                        line.with_context(om_gstr3b_compute=True).write(
                            {'computed_%s' % name: 0.0 for name in AMOUNT_FIELDS})
                    else:
                        line.with_context(om_gstr3b_compute=True).unlink()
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
    # Checks, files and states
    # ------------------------------------------------------------------

    def _om_errors(self):
        self.ensure_one()
        company = self.company_id
        errors = []
        problem = gstin_tools.problem(company.vat)
        if problem in ('missing', 'format', 'checksum'):
            errors.append(_("The GSTIN of %(company)s is missing or not valid.", company=company.name))
        if not self.compute_date:
            errors.append(_("Compute the return first."))
        if self.line_ids.filtered(lambda l: l.table == '3.2' and not l.pos_state_id.l10n_in_tin):
            errors.append(_("Table 3.2: a line has no place of supply."))
        return errors

    def _om_file_data(self):
        self.ensure_one()
        lines = {}
        for code, _table, _columns in LINES:
            lines[code] = self._om_totals(code)
        interstate = [{'category': line.category_32, 'pos': line.pos_state_id.l10n_in_tin,
                       'pos_name': line.pos_state_id.name, 'taxable_value': line.taxable_value, 'igst': line.igst}
                      for line in self.line_ids.filtered(lambda l: l.table == '3.2')]
        return {
            'gstin': gstin_tools.clean(self.company_id.vat), 'ret_period': self.date_to.strftime('%m%Y'),
            'lines': lines, 'interstate': interstate, 'itc_net': self._om_itc_net(), 'payment': self._om_payment(),
            'labels': {code: str(label) for code, label in LABELS.items()},
        }

    def action_generate_files(self):
        for record in self:
            errors = record._om_errors()
            if errors:
                raise UserError(_("The files cannot be created:\n%(errors)s", errors='\n'.join(errors)))
            data = record._om_file_data()
            base = 'GSTR3B_%s_%s' % (data['gstin'], data['ret_period'])
            content = json.dumps(gstr3b_file.build_json(data), indent=1).encode('utf-8')
            record.write({
                'json_file': BinaryBytes(content, base + '.json'),
                'json_filename': base + '.json',
                'xlsx_file': BinaryBytes(gstr3b_file.build_xlsx(data), base + '.xlsx'),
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

    def action_open_gstr1(self):
        self.ensure_one()
        if not self.gstr1_id:
            raise UserError(_("There is no GSTR-1 return for this period."))
        return {'type': 'ir.actions.act_window', 'res_model': 'om.l10n.in.gstr1', 'view_mode': 'form',
                'res_id': self.gstr1_id.id}


class L10nInGstr3bLine(models.Model):
    _name = 'om.l10n.in.gstr3b.line'
    _description = 'GSTR-3B Return Line'
    _order = 'return_id, sequence, category_32, pos_state_id, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.in.gstr3b', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=100)
    code = fields.Char(required=True, default='3.2')
    table = fields.Selection([('3.1', '3.1'), ('3.1.1', '3.1.1'), ('3.2', '3.2'), ('4', '4'), ('5', '5')],
                             required=True, default='3.2')
    name = fields.Char(string='Description', required=True, default=lambda self: _("Unregistered Persons"))
    category_32 = fields.Selection(CATEGORIES_32, string='Supplies To', default='unreg')
    pos_state_id = fields.Many2one('res.country.state', string='Place of Supply',
                                   domain="[('country_id.code', '=', 'IN')]")
    taxable_value = fields.Monetary(string='Taxable Value')
    igst = fields.Monetary(string='Integrated Tax')
    cgst = fields.Monetary(string='Central Tax')
    sgst = fields.Monetary(string='State/UT Tax')
    cess = fields.Monetary(string='Cess')
    inter = fields.Monetary(string='Inter-State')
    intra = fields.Monetary(string='Intra-State')
    computed_taxable_value = fields.Monetary(readonly=True)
    computed_igst = fields.Monetary(readonly=True)
    computed_cgst = fields.Monetary(readonly=True)
    computed_sgst = fields.Monetary(readonly=True)
    computed_cess = fields.Monetary(readonly=True)
    computed_inter = fields.Monetary(readonly=True)
    computed_intra = fields.Monetary(readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the figures are kept when the return is computed again.")
    note = fields.Char(string='Note', help="Why the figure differs from the books.")
    difference = fields.Monetary(string='Difference to Books', compute='_compute_difference',
                                 help="Figures of the line minus the figures computed from the books.")
    show_taxable_value = fields.Boolean(compute='_compute_columns')
    show_igst = fields.Boolean(compute='_compute_columns')
    show_cgst = fields.Boolean(compute='_compute_columns')
    show_sgst = fields.Boolean(compute='_compute_columns')
    show_cess = fields.Boolean(compute='_compute_columns')

    @api.depends('code', 'table')
    def _compute_columns(self):
        columns = {code: cols for code, _table, cols in LINES}
        for line in self:
            cols = columns.get(line.code) or (('taxable_value', 'igst') if line.table == '3.2' else ALL)
            for name in ALL:
                line['show_%s' % name] = name in cols

    @api.depends(*AMOUNT_FIELDS, *('computed_%s' % name for name in AMOUNT_FIELDS))
    def _compute_difference(self):
        for line in self:
            line.difference = sum(line[name] - line['computed_%s' % name] for name in AMOUNT_FIELDS)

    def _om_key(self):
        if self.table == '3.2':
            return ('3.2', self.category_32 or False, self.pos_state_id.id or False)
        return (self.code, False, False)

    def _om_check_editable(self):
        if not self.env.context.get('om_gstr3b_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_gstr3b_compute'):
            vals_list = [{**vals, 'is_manual': True, 'table': '3.2', 'code': '3.2'} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_gstr3b_compute') and set(AMOUNT_FIELDS).intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        if not self.env.context.get('om_gstr3b_compute') and any(line.table != '3.2' for line in self):
            raise UserError(_("Only the lines of table 3.2 can be deleted."))
        return super().unlink()

    def action_reset_to_books(self):
        """Back to the figures of the books."""
        for line in self:
            line._om_check_editable()
            line.with_context(om_gstr3b_compute=True).write({
                **{name: line['computed_%s' % name] for name in AMOUNT_FIELDS}, 'is_manual': False})
        return True

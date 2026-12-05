from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.binary import BinaryBytes

from odoo.addons.accounting_pdf_reports.report.report_tax_grid import _Evaluator
from . import vat_file

# (box, kind, line code of the VAT Return of l10n_sa): the boxes of the ZATCA form in their order
BOXES = [
    ('1', 'sale', 'sa_1'),
    ('1.2', 'sale', 'sa_1'),
    ('2', 'sale', 'sa_2'),
    ('3', 'sale', 'sa_3'),
    ('4', 'sale', 'sa_4'),
    ('5', 'sale', 'sa_5'),
    ('6', 'total_sale', False),
    ('7', 'purchase', 'sa_7'),
    ('8', 'purchase', 'sa_8'),
    ('9', 'purchase', 'sa_9'),
    ('10', 'purchase', 'sa_10'),
    ('11', 'purchase', 'sa_11'),
    ('12', 'total_purchase', False),
    ('13', 'vat', False),
    ('14', 'vat', 'sa_14'),
    ('15', 'vat', 'sa_15'),
    ('16', 'vat', False),
]
SALE_BOXES = ('1', '1.2', '2', '3', '4', '5')
PURCHASE_BOXES = ('7', '8', '9', '10', '11')
INPUT_BOXES = SALE_BOXES + PURCHASE_BOXES
# today's labels of the ZATCA form (a dict: the .pot extractor misreads _lt() calls inside tuple rows)
LABELS = {
    '1': _lt("1. Standard rated sales"),
    '1.2': _lt("1.2 Standard rated sales to government entities"),
    '2': _lt("2. Sales where the State bears the VAT"),
    '3': _lt("3. Zero rated domestic sales"),
    '4': _lt("4. Exports"),
    '5': _lt("5. Exempt sales"),
    '6': _lt("6. Total sales"),
    '7': _lt("7. Standard rated domestic purchases"),
    '8': _lt("8. Imports subject to VAT paid at customs"),
    '9': _lt("9. Imports subject to VAT accounted for through reverse charge mechanism"),
    '10': _lt("10. Zero rated purchases"),
    '11': _lt("11. Exempt purchases"),
    '12': _lt("12. Total purchases"),
    '13': _lt("13. Total VAT due for current period"),
    '14': _lt("14. Corrections from previous period (between SAR -15,000 and +15,000)"),
    '15': _lt("15. VAT credit carried forward from previous period(s)"),
    '16': _lt("16. Net VAT due (or claim)"),
}
# an error of an earlier period with a VAT effect of this amount or more is corrected by amending the return
# of that period (within 20 days), not in box 14: Board Resolution 1-4-23 of 2023 (was SAR 5,000)
CORRECTION_LIMIT = 15000.0
# a simplified invoice is meant for supplies to consumers; to a business above this amount a tax invoice is due
SIMPLIFIED_LIMIT = 1000.0
# credit and debit notes: issued within 15 days after the end of the month of the event (2025 amendment)
NOTE_DAYS = 15
ADJUSTMENT_REASONS = [
    ('note', 'Credit / debit note of a filed period'),
    ('bad_debt', 'Bad debt relief'),
    ('bad_debt_recovery', 'Bad debt recovered'),
    ('apportionment', 'Input VAT apportionment (annual true-up)'),
    ('capital_asset', 'Capital asset adjustment'),
    ('disallowance', 'Input VAT not deductible'),
    ('correction', 'Correction of an earlier period (box first misreported)'),
    ('other', 'Other'),
]
CHECKS = [
    ('vat_missing', 'Customer VAT number missing'),
    ('simplified_b2b', 'Simplified invoice to a business'),
    ('note_origin', 'Credit / debit note without original'),
    ('note_reason', 'Credit / debit note without reason'),
    ('note_late', 'Credit / debit note issued late'),
    ('export_address', 'Export without a foreign address'),
    ('reverse_charge_saudi', 'Reverse charge from a Saudi vendor'),
    ('import_vat', 'Import without the customs VAT'),
    ('import_reference', 'Import without a customs declaration number'),
    ('not_subject', 'Not subject to VAT'),
    ('currency', 'Document in a foreign currency'),
    ('zatca_state', 'Not cleared or reported to ZATCA'),
    ('after_filing', 'Entered in a filed period after filing'),
]


class SaVatReturn(models.Model):
    _name = 'om.l10n.sa.vat.return'
    _description = 'Saudi VAT Return'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a VAT return of this company for this period.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="Company registered for VAT. Its branches are included (VAT group of one legal entity).")
    currency_id = fields.Many2one(related='company_id.currency_id')
    vat = fields.Char(string='VAT Number', related='company_id.vat')
    period_type = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly')], string='Filing', default='monthly', required=True,
        help="Monthly when the taxable supplies of the last 12 months are above SAR 40 million (or by choice), "
             "otherwise quarterly (calendar quarters).")
    date_from = fields.Date(
        string='Period', required=True, default=lambda self: self._default_date_from(),
        help="First day of the month (monthly) or of the quarter (January, April, July, October).")
    date_to = fields.Date(string='To', compute='_compute_date_to', store=True)
    date_due = fields.Date(string='Due Date', compute='_compute_date_to', store=True,
                           help="Last day of the month after the period.")
    state = fields.Selection(
        [('draft', 'Draft'), ('filed', 'Filed')], string='Status', default='draft', required=True, tracking=True)
    zatca_reference = fields.Char(string='ZATCA Reference', tracking=True, copy=False,
                                  help="Reference of the submission on the ZATCA portal.")
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    filed_on = fields.Datetime(string='Marked as Filed On', readonly=True, copy=False)
    refund_requested = fields.Boolean(
        string='Refund Requested', tracking=True,
        help="A credit of box 16 for which a refund is asked is not carried forward to the next return.")
    line_ids = fields.One2many('om.l10n.sa.vat.return.line', 'return_id', string='Boxes')
    sale_line_ids = fields.One2many('om.l10n.sa.vat.return.line', 'return_id',
                                    domain=[('kind', 'in', ('sale', 'total_sale'))])
    purchase_line_ids = fields.One2many('om.l10n.sa.vat.return.line', 'return_id',
                                        domain=[('kind', 'in', ('purchase', 'total_purchase'))])
    vat_line_ids = fields.One2many('om.l10n.sa.vat.return.line', 'return_id', domain=[('kind', '=', 'vat')])
    adjustment_ids = fields.One2many('om.l10n.sa.vat.adjustment', 'return_id', string='Adjustments')
    correction_ids = fields.One2many('om.l10n.sa.vat.correction', 'return_id', string='Corrections')
    check_ids = fields.One2many('om.l10n.sa.vat.check', 'return_id', string='Checks')
    check_count = fields.Integer(compute='_compute_check_count')
    open_error_count = fields.Integer(compute='_compute_check_count')
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    net_vat = fields.Monetary(string='Net VAT Due', compute='_compute_net_vat', store=True,
                              help="Box 16: positive when VAT is due, negative for a credit.")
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
                record.date_to = record.date_due = False
                continue
            months = 3 if record.period_type == 'quarterly' else 1
            record.date_to = record.date_from.replace(day=1) + relativedelta(months=months, days=-1)
            record.date_due = record.date_to + relativedelta(days=1) + relativedelta(months=1, days=-1)

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            if not record.date_from or not record.date_to:
                record.name = _("VAT Return")
            elif record.period_type == 'quarterly':
                record.name = _("VAT Return %(start)s - %(end)s", start=record.date_from.strftime('%b'),
                                end=record.date_to.strftime('%b %Y'))
            else:
                record.name = _("VAT Return %(period)s", period=record.date_from.strftime('%b %Y'))

    @api.depends('line_ids.vat_amount', 'line_ids.code')
    def _compute_net_vat(self):
        for record in self:
            record.net_vat = sum(record.line_ids.filtered(lambda line: line.code == '16').mapped('vat_amount'))

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_count(self):
        for record in self:
            record.check_count = len(record.check_ids)
            record.open_error_count = len(record.check_ids.filtered(
                lambda check: check.severity == 'error' and not check.reviewed))

    @api.constrains('date_from', 'period_type')
    def _check_period(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(_("The period starts on the first day of a month."))
            if record.period_type == 'quarterly' and record.date_from.month not in (1, 4, 7, 10):
                raise ValidationError(_("A quarter starts in January, April, July or October."))

    @api.constrains('company_id', 'date_from', 'date_to')
    def _check_overlap(self):
        for record in self:
            if self.search_count([('id', '!=', record.id), ('company_id', '=', record.company_id.id),
                                  ('date_from', '<=', record.date_to), ('date_to', '>=', record.date_from)]):
                raise ValidationError(_("The period overlaps another VAT return of the company."))

    # ------------------------------------------------------------------
    # Figures from the journal items
    # ------------------------------------------------------------------

    def _om_filed_periods(self):
        """(date_from, date_to) of the other filed returns of the company."""
        self.ensure_one()
        filed = self.search([('company_id', '=', self.company_id.id), ('state', '=', 'filed'),
                             ('id', '!=', self.id or 0)])
        return [(record.date_from, record.date_to) for record in filed]

    @api.model
    def _om_government_category(self):
        return self.env.ref('om_l10n_sa_vat.partner_category_government', raise_if_not_found=False)

    def _om_collect(self):
        """Journal items of the period by box, read from the tax grids of the VAT Return of l10n_sa in the scope
        of the Tax Return by grid (company and branches, posted, cash basis taxes when paid).

        :return: {box: {'amount': [(line, value)], 'adjustment': [...], 'vat': [...], 'vat_adjustment': [...]}}
        """
        self.ensure_one()
        report = self.env.ref('l10n_sa.tax_report_vat_filing')
        evaluator = _Evaluator(self.env, report, {
            'date_from': self.date_from, 'date_to': self.date_to, 'target_move': 'posted',
            'used_context': {'company_id': self.company_id.id},
        })
        Tag = self.env['account.account.tag']
        MoveLine = self.env['account.move.line']
        filed = self._om_filed_periods()
        government = self._om_government_category()
        result = {box: defaultdict(list) for box, _kind, _code in BOXES}
        kinds = {code: kind for _box, kind, code in BOXES if code}
        for code, kind in kinds.items():
            for label in ('base', 'tax'):
                expression = evaluator.by_code.get((report.id, code, label))
                if not expression or expression.engine != 'tax_tags':
                    continue
                tags = Tag._get_tax_tags(expression.formula, report.country_id.id)
                if not tags:
                    continue
                # sales print as positive figures; box 2 has no minus in the report of l10n_sa
                sign = -1 if kind == 'sale' or expression.formula.startswith('-') else 1
                lines = MoveLine.search(evaluator._domain(expression.date_scope) & Domain('tax_tag_ids', 'in', tags.ids),
                                        order='date, move_id, id')
                for line in lines:
                    repartition = line.tax_repartition_line_id
                    if label == 'tax' and repartition and repartition.factor_percent < 0:
                        # reverse charge: the same grid is on the input VAT (+100 %) and the output VAT (-100 %);
                        # box 9 shows the VAT once, as input VAT; the output VAT goes to the VAT due (box 13),
                        # as the ZATCA form adds it
                        result['13']['vat'].append((line, -line.balance))
                        continue
                    move = line.move_id
                    box = code[3:]
                    if code == 'sa_1' and government and government in move.commercial_partner_id.category_id:
                        box = '1.2'
                    origin = move.reversed_entry_id or ('debit_origin_id' in move._fields and move.debit_origin_id)
                    adjustment = bool(origin) and any(start <= origin.date <= end for start, end in filed)
                    if label == 'base':
                        column = 'adjustment' if adjustment else 'amount'
                    else:
                        column = 'vat_adjustment' if adjustment else 'vat'
                    result[box][column].append((line, sign * line.balance))
        return result

    def _om_books_figures(self):
        """{box: {'amount', 'adjustment', 'vat'}} of the journal items of the period (input boxes, 14 and 15)."""
        currency = self.currency_id
        figures = {}
        for box, columns in self._om_collect().items():
            figures[box] = {
                'amount': currency.round(sum(value for _line, value in columns['amount'])),
                'adjustment': currency.round(sum(value for _line, value in columns['adjustment'])),
                'vat': currency.round(sum(value for _line, value in columns['vat'] + columns['vat_adjustment'])),
            }
        return figures

    def _om_previous_credit(self):
        """Box 15: the credit of box 16 of the previous filed return, when no refund was asked (negative)."""
        self.ensure_one()
        previous = self.search([('company_id', '=', self.company_id.id), ('state', '=', 'filed'),
                                ('date_to', '<', self.date_from)], order='date_to desc', limit=1)
        if previous and previous.net_vat < 0 and not previous.refund_requested:
            return previous.net_vat
        return 0.0

    def action_compute(self):
        Line = self.env['om.l10n.sa.vat.return.line'].with_context(om_sa_vat_compute=True)
        sequences = {box: index for index, (box, _kind, _code) in enumerate(BOXES, start=1)}
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the return to draft to compute it again."))
            books = record._om_books_figures()
            existing = {line.code: line for line in record.line_ids}
            for box, kind, _code in BOXES:
                values = books.get(box) or {}
                vals = {
                    'books_amount': values.get('amount', 0.0),
                    'books_adjustment': values.get('adjustment', 0.0),
                    'books_vat': values.get('vat', 0.0),
                }
                if box in existing:
                    existing[box].with_context(om_sa_vat_compute=True).write(vals)
                else:
                    Line.create({'return_id': record.id, 'code': box, 'kind': kind, 'name': str(LABELS[box]),
                                 'sequence': sequences[box], **vals})
            record.with_context(om_sa_vat_compute=True).write({
                'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
            record._om_refresh()
        return True

    def _om_refresh(self):
        """Figures of the boxes: the books plus the adjustments and corrections entered on the return; the
        figures changed by hand are kept; the totals follow."""
        for record in self:
            if not record.line_ids:
                continue
            currency = record.currency_id
            lines = {line.code: line for line in record.line_ids}
            adjustments = defaultdict(lambda: [0.0, 0.0])
            for adjustment in record.adjustment_ids:
                adjustments[adjustment.box][0] += adjustment.amount
                adjustments[adjustment.box][1] += adjustment.vat_amount
            corrections = sum(record.correction_ids.mapped('vat_amount'))

            def put(code, amount, adjustment, vat):
                line = lines[code]
                vals = {'computed_amount': currency.round(amount), 'computed_adjustment': currency.round(adjustment),
                        'computed_vat': currency.round(vat)}
                if not line.is_manual:
                    vals.update(amount=vals['computed_amount'], adjustment=vals['computed_adjustment'],
                                vat_amount=vals['computed_vat'])
                line.with_context(om_sa_vat_compute=True).write(vals)

            for code in INPUT_BOXES:
                line = lines[code]
                manual = adjustments[code]
                put(code, line.books_amount, line.books_adjustment + manual[0], line.books_vat + manual[1])
            put('14', 0.0, 0.0, lines['14'].books_vat + corrections)
            put('15', 0.0, 0.0, lines['15'].books_vat + record._om_previous_credit())
            for total, boxes in (('6', SALE_BOXES), ('12', PURCHASE_BOXES)):
                put(total, *(sum(lines[code][name] for code in boxes)
                             for name in ('amount', 'adjustment', 'vat_amount')))
            # box 13: output VAT of the sales, plus the output VAT of the reverse charge (box 9), minus the input VAT
            put('13', 0.0, 0.0, lines['6'].vat_amount - lines['12'].vat_amount + lines['13'].books_vat)
            put('16', 0.0, 0.0, lines['13'].vat_amount + lines['14'].vat_amount + lines['15'].vat_amount)

    def _om_box_items(self, box):
        """Journal items of a box (amount and adjustment columns)."""
        self.ensure_one()
        columns = self._om_collect().get(box) or {}
        lines = self.env['account.move.line']
        for column in ('amount', 'adjustment', 'vat', 'vat_adjustment'):
            lines |= lines.browse([line.id for line, _value in columns.get(column, [])])
        return lines

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_period_moves(self):
        self.ensure_one()
        return self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id),
            ('state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund', 'entry')),
        ], order='date, id')

    def _om_tag_names(self, move):
        return set(move.line_ids.tax_tag_ids.with_context(lang='en_US').mapped('name'))

    def _om_check_values(self):
        """[(check, severity, move, message)] of the documents of the period."""
        self.ensure_one()
        currency = self.currency_id
        found = []
        sa = self.env.ref('base.sa')
        zatca = 'l10n_sa_edi_state' in self.env['account.move']._fields
        for move in self._om_period_moves():
            partner = move.commercial_partner_id
            tags = self._om_tag_names(move)
            sale, purchase = move.is_sale_document(), move.is_purchase_document()
            note = move.move_type in ('out_refund', 'in_refund') or (
                'debit_origin_id' in move._fields and move.debit_origin_id)
            if sale and '1(B)' in tags and partner.is_company and not partner.vat:
                found.append(('vat_missing', 'warning', move, _(
                    "Standard rated sale to the business %(partner)s without its VAT number.", partner=partner.name)))
            if sale and move.l10n_sa_invoice_type == 'simplified' and partner.is_company \
                    and currency.compare_amounts(abs(move.amount_total_signed), SIMPLIFIED_LIMIT) > 0:
                found.append(('simplified_b2b', 'error', move, _(
                    "Simplified invoice of more than SAR %(limit)s to the business %(partner)s: a tax invoice is "
                    "due.", limit=int(SIMPLIFIED_LIMIT), partner=partner.name)))
            if sale and note:
                origin = move.reversed_entry_id or ('debit_origin_id' in move._fields and move.debit_origin_id)
                if not origin:
                    found.append(('note_origin', 'error', move, _("The note does not refer to its original invoice.")))
                if not move.l10n_sa_reason:
                    found.append(('note_reason', 'warning', move, _("The note has no ZATCA reason.")))
                if origin and move.date > origin.date + relativedelta(months=1, day=1, days=NOTE_DAYS - 1):
                    found.append(('note_late', 'info', move, _(
                        "Issued more than %(days)s days after the end of the month of the original invoice: check "
                        "the date of the event that caused it.", days=NOTE_DAYS)))
            if sale and '4(B)' in tags and (not partner.country_id or partner.country_id == sa):
                found.append(('export_address', 'error', move, _(
                    "Zero rated export to %(partner)s without a foreign address.", partner=partner.name)))
            if purchase and '9(B)' in tags and partner.country_id == sa:
                found.append(('reverse_charge_saudi', 'error', move, _(
                    "Reverse charge on a bill of the Saudi vendor %(partner)s.", partner=partner.name)))
            if purchase and '8(B)' in tags:
                if '8(T)' not in tags:
                    found.append(('import_vat', 'error', move, _(
                        "Import without the VAT paid at customs (tax grid 8(T)).")))
                if not move.ref:
                    found.append(('import_reference', 'warning', move, _(
                        "Import without the customs declaration number in the bill reference.")))
            if (sale or purchase) and any(
                    line.tax_ids and not line.tax_ids.filtered(lambda tax: tax.amount_type != 'group').mapped(
                        'invoice_repartition_line_ids.tag_ids')
                    for line in move.invoice_line_ids):
                found.append(('not_subject', 'info', move, _("Lines with a tax that is not reported in any box.")))
            if (sale or purchase) and move.currency_id != move.company_currency_id:
                found.append(('currency', 'info', move, _(
                    "Document in %(currency)s: the return uses the SAR amounts of the entry.",
                    currency=move.currency_id.name)))
            if zatca and sale and move.l10n_sa_edi_document_id and move.l10n_sa_edi_state not in ('accepted', 'warning'):
                found.append(('zatca_state', 'error', move, _("Not cleared or reported to ZATCA yet.")))
        # documents entered in a filed period after it was filed
        filed = self.search([('company_id', '=', self.company_id.id), ('state', '=', 'filed'),
                             ('id', '!=', self.id or 0), ('filed_on', '!=', False)])
        for other in filed:
            late = self.env['account.move'].search([
                ('company_id', 'child_of', self.company_id.id), ('state', '=', 'posted'),
                ('date', '>=', other.date_from), ('date', '<=', other.date_to),
                ('create_date', '>', other.filed_on), ('line_ids.tax_tag_ids', '!=', False),
            ])
            for move in late:
                found.append(('after_filing', 'error', move, _(
                    "Entered after %(name)s was filed: it is not in that return.", name=other.name)))
        return found

    def action_run_checks(self):
        for record in self:
            reviewed = {(check.check, check.move_id.id) for check in record.check_ids if check.reviewed}
            record.check_ids.unlink()
            self.env['om.l10n.sa.vat.check'].create([{
                'return_id': record.id, 'check': check, 'severity': severity, 'move_id': move.id,
                'message': message, 'reviewed': (check, move.id) in reviewed,
            } for check, severity, move, message in record._om_check_values()])
        return True

    def action_open_checks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("VAT Checks"), 'res_model': 'om.l10n.sa.vat.check',
            'view_mode': 'list,form', 'domain': [('return_id', '=', self.id)],
            'context': {'default_return_id': self.id},
        }

    # ------------------------------------------------------------------
    # Files and states
    # ------------------------------------------------------------------

    def _om_file_data(self):
        self.ensure_one()
        boxes = [{'code': line.code, 'name': line.name, 'kind': line.kind, 'amount': line.amount,
                  'adjustment': line.adjustment, 'vat': line.vat_amount}
                 for line in self.line_ids.sorted('sequence')]
        collected = self._om_collect()
        items = {}
        for box in INPUT_BOXES:
            rows = []
            for column in ('amount', 'adjustment', 'vat', 'vat_adjustment'):
                for line, value in collected[box][column]:
                    rows.append({
                        'column': column, 'date': line.date, 'move': line.move_id.name or '',
                        'partner': line.move_id.commercial_partner_id.name or '',
                        'vat': line.move_id.commercial_partner_id.vat or '', 'label': line.name or '',
                        'account': line.account_id.code or '', 'value': value,
                    })
            items[box] = rows
        return {
            'company': self.company_id.name, 'vat': self.company_id.vat or '', 'name': self.name,
            'date_from': self.date_from, 'date_to': self.date_to, 'state': self.state,
            'boxes': boxes, 'items': items,
            'adjustments': [{'box': a.box, 'reason': dict(ADJUSTMENT_REASONS)[a.reason], 'amount': a.amount,
                             'vat': a.vat_amount, 'note': a.note or ''} for a in self.adjustment_ids],
            'corrections': [{'period': c.period_date, 'box': c.box, 'vat': c.vat_amount, 'note': c.note or ''}
                            for c in self.correction_ids],
        }

    def action_generate_xlsx(self):
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the return first."))
            data = record._om_file_data()
            filename = 'VAT_Return_%s_%s.xlsx' % (data['vat'] or record.company_id.id,
                                                   record.date_from.strftime('%Y%m'))
            record.with_context(om_sa_vat_compute=True).write({
                'xlsx_file': BinaryBytes(vat_file.build_xlsx(data), filename), 'xlsx_filename': filename})
        return True

    def action_print(self):
        return self.env.ref('om_l10n_sa_vat.action_report_vat_return').report_action(self)

    def action_file(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(_("Compute the return before marking it as filed."))
        if not self.zatca_reference or not self.filing_date:
            raise UserError(_("Give the ZATCA reference and the filing date of the return first."))
        self.action_run_checks()
        if self.open_error_count:
            raise UserError(_("%(count)s checks of the period are still open: review them (or mark them as "
                              "reviewed) before filing.", count=self.open_error_count))
        self.write({'state': 'filed', 'filed_on': fields.Datetime.now()})
        lock_date = self.company_id.with_context(ignore_exceptions=True).user_tax_lock_date
        if not lock_date or lock_date < self.date_to:
            # the taxes of the period are locked by the Tax Closing, which sets the core tax lock date
            return self.action_tax_closing()
        return True

    def action_tax_closing(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Tax Closing"), 'res_model': 'account.tax.closing.wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_company_id': self.company_id.id, 'default_date_from': self.date_from,
                        'default_date_to': self.date_to},
        }

    def action_draft(self):
        self.write({'state': 'draft', 'filed_on': False})
        return True

    def write(self, vals):
        if not self.env.context.get('om_sa_vat_compute'):
            free = {'state', 'zatca_reference', 'filing_date', 'filed_on', 'refund_requested',
                    'message_main_attachment_id', 'check_ids'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(_("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()


class SaVatReturnLine(models.Model):
    _name = 'om.l10n.sa.vat.return.line'
    _description = 'Saudi VAT Return Box'
    _order = 'return_id, sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=100)
    code = fields.Char(string='Box', required=True)
    kind = fields.Selection([('sale', 'Sales'), ('total_sale', 'Total Sales'), ('purchase', 'Purchases'),
                             ('total_purchase', 'Total Purchases'), ('vat', 'VAT')], required=True)
    name = fields.Char(string='Description', required=True)
    amount = fields.Monetary(string='Amount')
    adjustment = fields.Monetary(string='Adjustment')
    vat_amount = fields.Monetary(string='VAT Amount')
    computed_amount = fields.Monetary(string='Amount (Computed)', readonly=True)
    computed_adjustment = fields.Monetary(string='Adjustment (Computed)', readonly=True)
    computed_vat = fields.Monetary(string='VAT Amount (Computed)', readonly=True)
    books_amount = fields.Monetary(readonly=True)
    books_adjustment = fields.Monetary(readonly=True)
    books_vat = fields.Monetary(readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the figures are kept when the return is computed again.")
    note = fields.Char(string='Note', help="Why the figure differs from the computed one.")
    difference = fields.Monetary(string='Difference', compute='_compute_difference',
                                 help="Figures of the box minus the computed figures.")
    is_input = fields.Boolean(compute='_compute_is_input')

    @api.depends('code')
    def _compute_is_input(self):
        for line in self:
            line.is_input = line.code in INPUT_BOXES

    @api.depends('amount', 'adjustment', 'vat_amount', 'computed_amount', 'computed_adjustment', 'computed_vat')
    def _compute_difference(self):
        for line in self:
            line.difference = (line.amount - line.computed_amount) + (line.adjustment - line.computed_adjustment) \
                + (line.vat_amount - line.computed_vat)

    def _om_check_editable(self):
        if not self.env.context.get('om_sa_vat_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_sa_vat_compute'):
            raise UserError(_("The boxes come from the computation of the return."))
        return super().create(vals_list)

    def write(self, vals):
        self._om_check_editable()
        figures = {'amount', 'adjustment', 'vat_amount'}.intersection(vals)
        if not self.env.context.get('om_sa_vat_compute') and figures:
            if any(not line.is_input and line.code not in ('14', '15') for line in self):
                raise UserError(_("Totals follow the boxes: change the boxes instead."))
            vals = {**vals, 'is_manual': True}
            result = super().write(vals)
            self.return_id._om_refresh()
            return result
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_computed(self):
        for line in self:
            line._om_check_editable()
            line.with_context(om_sa_vat_compute=True).write({'is_manual': False})
        self.return_id._om_refresh()
        return True

    def action_open_items(self):
        self.ensure_one()
        items = self.return_id._om_box_items(self.code)
        return {
            'type': 'ir.actions.act_window', 'name': self.name, 'res_model': 'account.move.line',
            'view_mode': 'list,form', 'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }



class SaVatAdjustment(models.Model):
    _name = 'om.l10n.sa.vat.adjustment'
    _description = 'Saudi VAT Return Adjustment'
    _order = 'return_id, box, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    box = fields.Selection([(box, box) for box in INPUT_BOXES], required=True, default='1')
    reason = fields.Selection(ADJUSTMENT_REASONS, required=True, default='bad_debt')
    amount = fields.Monetary(string='Adjustment', help="Negative to reduce the box (e.g. bad debt relief).")
    vat_amount = fields.Monetary(string='VAT Amount')
    note = fields.Char()

    def _om_check_editable(self):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._om_check_editable()
        records.return_id._om_refresh()
        return records

    def write(self, vals):
        self._om_check_editable()
        result = super().write(vals)
        self.return_id._om_refresh()
        return result

    def unlink(self):
        self._om_check_editable()
        returns = self.return_id
        result = super().unlink()
        returns._om_refresh()
        return result


class SaVatCorrection(models.Model):
    _name = 'om.l10n.sa.vat.correction'
    _description = 'Saudi VAT Correction of an Earlier Period'
    _order = 'return_id, period_date, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    period_date = fields.Date(string='Period of the Error', required=True,
                              help="A day of the period that was misreported.")
    box = fields.Selection([(box, box) for box in INPUT_BOXES], string='Box Misreported', required=True)
    vat_amount = fields.Monetary(string='VAT Difference', help="Positive when VAT was under-declared.")
    note = fields.Char()

    @api.constrains('vat_amount', 'period_date')
    def _check_limit(self):
        for record in self:
            if record.currency_id.compare_amounts(abs(record.vat_amount), CORRECTION_LIMIT) >= 0:
                raise ValidationError(_(
                    "An error of SAR %(limit)s or more in the VAT is corrected by amending the return of that "
                    "period within 20 days of finding it, not in box 14.", limit='{:,.0f}'.format(CORRECTION_LIMIT)))
            if record.period_date >= record.return_id.date_from:
                raise ValidationError(_("A correction concerns a period before the return."))

    def _om_check_editable(self):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._om_check_editable()
        records.return_id._om_refresh()
        return records

    def write(self, vals):
        self._om_check_editable()
        result = super().write(vals)
        self.return_id._om_refresh()
        return result

    def unlink(self):
        self._om_check_editable()
        returns = self.return_id
        result = super().unlink()
        returns._om_refresh()
        return result


class SaVatCheck(models.Model):
    _name = 'om.l10n.sa.vat.check'
    _description = 'Saudi VAT Check'
    _order = 'severity_order, check, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    check = fields.Selection(CHECKS, required=True)
    severity = fields.Selection([('error', 'To Fix'), ('warning', 'Warning'), ('info', 'Information')],
                                required=True, default='warning')
    severity_order = fields.Integer(compute='_compute_severity_order', store=True)
    move_id = fields.Many2one('account.move', string='Document', index='btree_not_null')
    partner_id = fields.Many2one(related='move_id.commercial_partner_id', string='Partner')
    date = fields.Date(related='move_id.date')
    message = fields.Char(required=True)
    reviewed = fields.Boolean(help="Checked and accepted: it no longer blocks the filing.")

    @api.depends('severity')
    def _compute_severity_order(self):
        order = {'error': 1, 'warning': 2, 'info': 3}
        for check in self:
            check.severity_order = order.get(check.severity, 9)

    def action_open_document(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'form',
                'res_id': self.move_id.id}

    def action_mark_reviewed(self):
        self.write({'reviewed': True})
        return True

from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import _lt, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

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
    """The Saudi VAT return of a company and a period, on the tax return frame: the boxes of the ZATCA form read
    from the tax grids of the VAT Return of l10n_sa (box 1.2 for the government entities, the credit and debit notes
    of filed periods in the Adjustment column, the output VAT of the reverse charge in box 13), the corrections of
    earlier periods in box 14, the credit carried forward in box 15 and the Saudi checks."""
    _name = 'om.l10n.sa.vat.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Saudi VAT Return'

    _om_line_model = 'om.l10n.sa.vat.return.line'
    _om_adjustment_model = 'om.l10n.sa.vat.adjustment'
    _om_check_model = 'om.l10n.sa.vat.check'
    _om_compute_key = 'om_sa_vat_compute'

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a VAT return of this company for this period.",
    )

    company_id = fields.Many2one(
        help="Company registered for VAT. Its branches are included (VAT group of one legal entity).")
    vat = fields.Char(string='VAT Number')
    period_type = fields.Selection(
        string='Filing', default='monthly',
        help="Monthly when the taxable supplies of the last 12 months are above SAR 40 million (or by choice), "
             "otherwise quarterly (calendar quarters).")
    date_from = fields.Date(help="First day of the month (monthly) or of the quarter (January, April, July, October).")
    date_due = fields.Date(help="Last day of the month after the period.")
    reference = fields.Char(string='ZATCA Reference', help="Reference of the submission on the ZATCA portal.")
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
    check_count = fields.Integer(compute='_compute_check_counts')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    net_vat = fields.Monetary(string='Net VAT Due', compute='_compute_net_vat', store=True,
                              help="Box 16: positive when VAT is due, negative for a credit.")

    @api.model
    def _default_date_from(self):
        return fields.Date.context_today(self).replace(day=1) - relativedelta(months=1)

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            if not record.date_from or not record.date_to:
                record.name = self.env._("VAT Return")
            elif record.period_type == 'quarterly':
                record.name = self.env._("VAT Return %(start)s - %(end)s", start=record.date_from.strftime('%b'),
                                         end=record.date_to.strftime('%b %Y'))
            else:
                record.name = self.env._("VAT Return %(period)s", period=record.date_from.strftime('%b %Y'))

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_net_vat(self):
        for record in self:
            record.net_vat = sum(record.line_ids.filtered(lambda line: line.box == '16').mapped('tax'))

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()
        for record in self:
            record.check_count = len(record.check_ids)

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type == 'yearly':
                raise ValidationError(self.env._("The VAT return is monthly or quarterly."))
            if record.date_from.day != 1:
                raise ValidationError(self.env._("The period starts on the first day of a month."))
            if record.period_type == 'quarterly' and record.date_from.month not in (1, 4, 7, 10):
                raise ValidationError(self.env._("A quarter starts in January, April, July or October."))

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("VAT Return")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_sa.tax_report_vat_filing')

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'refund_requested'}

    def _om_xlsx_filename(self):
        self.ensure_one()
        return 'VAT_Return_%s_%s.xlsx' % (self.company_id.vat or self.company_id.id, self.date_from.strftime('%Y%m'))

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
        report = self._om_report()
        evaluator = self._om_evaluator()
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
                domain = evaluator._domain(expression.date_scope) & Domain('tax_tag_ids', 'in', tags.ids)
                lines = MoveLine.search(domain, order='date, move_id, id')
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
        """Read the boxes of the ZATCA form from the books. The adjustments, the corrections and the figures
        changed by hand stay."""
        sequences = {box: index for index, (box, _kind, _code) in enumerate(BOXES, start=1)}
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            Line = self.env['om.l10n.sa.vat.return.line'].with_context(om_sa_vat_compute=True)
            books = record._om_books_figures()
            existing = {line.box: line for line in record.line_ids}
            for box, kind, _code in BOXES:
                values = books.get(box) or {}
                vals = {
                    'books_base': values.get('amount', 0.0),
                    'books_adjustment': values.get('adjustment', 0.0),
                    'books_tax': values.get('vat', 0.0),
                }
                if box in existing:
                    existing[box].with_context(om_sa_vat_compute=True).write(vals)
                else:
                    Line.create({
                        'return_id': record.id, 'box': box, 'kind': kind, 'name': str(LABELS[box]),
                        'sequence': sequences[box], 'is_input': box in INPUT_BOXES or box in ('14', '15'),
                        'has_base': kind != 'vat', 'has_adjustment': kind != 'vat', 'has_tax': True, **vals,
                    })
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
            lines = {line.box: line for line in record.line_ids}
            adjustments = defaultdict(lambda: [0.0, 0.0])
            for adjustment in record.adjustment_ids:
                adjustments[adjustment.line_id.box][0] += adjustment.adjustment
                adjustments[adjustment.line_id.box][1] += adjustment.tax
            corrections = sum(record.correction_ids.mapped('vat_amount'))

            def put(box, amount, adjustment, vat):
                line = lines[box]
                vals = {'computed_base': currency.round(amount), 'computed_adjustment': currency.round(adjustment),
                        'computed_tax': currency.round(vat)}
                if not line.is_manual:
                    vals.update(base=vals['computed_base'], adjustment=vals['computed_adjustment'],
                                tax=vals['computed_tax'])
                line.with_context(om_sa_vat_compute=True).write(vals)

            for box in INPUT_BOXES:
                line = lines[box]
                manual = adjustments[box]
                put(box, line.books_base, line.books_adjustment + manual[0], line.books_tax + manual[1])
            put('14', 0.0, 0.0, lines['14'].books_tax + corrections)
            put('15', 0.0, 0.0, lines['15'].books_tax + record._om_previous_credit())
            for total, boxes in (('6', SALE_BOXES), ('12', PURCHASE_BOXES)):
                put(total, *(sum(lines[box][name] for box in boxes) for name in ('base', 'adjustment', 'tax')))
            # box 13: output VAT of the sales, plus the output VAT of the reverse charge (box 9), minus the input VAT
            put('13', 0.0, 0.0, lines['6'].tax - lines['12'].tax + lines['13'].books_tax)
            put('16', 0.0, 0.0, lines['13'].tax + lines['14'].tax + lines['15'].tax)

    def _om_differences(self):
        """The Saudi return is filed with the figures it shows: the books are not compared again at filing."""
        return []

    def _om_box_lines(self, box):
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

    def _om_sa_checks(self):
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
                found.append(('vat_missing', 'warning', move, self.env._(
                    "Standard rated sale to the business %(partner)s without its VAT number.", partner=partner.name)))
            if sale and move.l10n_sa_invoice_type == 'simplified' and partner.is_company \
                    and currency.compare_amounts(abs(move.amount_total_signed), SIMPLIFIED_LIMIT) > 0:
                found.append(('simplified_b2b', 'error', move, self.env._(
                    "Simplified invoice of more than SAR %(limit)s to the business %(partner)s: a tax invoice is "
                    "due.", limit=int(SIMPLIFIED_LIMIT), partner=partner.name)))
            if sale and note:
                origin = move.reversed_entry_id or ('debit_origin_id' in move._fields and move.debit_origin_id)
                if not origin:
                    found.append(('note_origin', 'error', move, self.env._(
                        "The note does not refer to its original invoice.")))
                if not move.l10n_sa_reason:
                    found.append(('note_reason', 'warning', move, self.env._("The note has no ZATCA reason.")))
                if origin and move.date > origin.date + relativedelta(months=1, day=1, days=NOTE_DAYS - 1):
                    found.append(('note_late', 'info', move, self.env._(
                        "Issued more than %(days)s days after the end of the month of the original invoice: check "
                        "the date of the event that caused it.", days=NOTE_DAYS)))
            if sale and '4(B)' in tags and (not partner.country_id or partner.country_id == sa):
                found.append(('export_address', 'error', move, self.env._(
                    "Zero rated export to %(partner)s without a foreign address.", partner=partner.name)))
            if purchase and '9(B)' in tags and partner.country_id == sa:
                found.append(('reverse_charge_saudi', 'error', move, self.env._(
                    "Reverse charge on a bill of the Saudi vendor %(partner)s.", partner=partner.name)))
            if purchase and '8(B)' in tags:
                if '8(T)' not in tags:
                    found.append(('import_vat', 'error', move, self.env._(
                        "Import without the VAT paid at customs (tax grid 8(T)).")))
                if not move.ref:
                    found.append(('import_reference', 'warning', move, self.env._(
                        "Import without the customs declaration number in the bill reference.")))
            if (sale or purchase) and any(
                    line.tax_ids and not line.tax_ids.filtered(lambda tax: tax.amount_type != 'group').mapped(
                        'invoice_repartition_line_ids.tag_ids')
                    for line in move.invoice_line_ids):
                found.append(('not_subject', 'info', move, self.env._(
                    "Lines with a tax that is not reported in any box.")))
            if (sale or purchase) and move.currency_id != move.company_currency_id:
                found.append(('currency', 'info', move, self.env._(
                    "Document in %(currency)s: the return uses the SAR amounts of the entry.",
                    currency=move.currency_id.name)))
            if zatca and sale and move.l10n_sa_edi_document_id \
                    and move.l10n_sa_edi_state not in ('accepted', 'warning'):
                found.append(('zatca_state', 'error', move, self.env._("Not cleared or reported to ZATCA yet.")))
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
                found.append(('after_filing', 'error', move, self.env._(
                    "Entered after %(name)s was filed: it is not in that return.", name=other.name)))
        return found

    def _om_check_values(self):
        """The Saudi checks of the documents of the period, in place of the checks of the frame."""
        return [{'severity': severity, 'code': check, 'message': message, 'move_id': move.id,
                 'partner_id': move.commercial_partner_id.id}
                for check, severity, move, message in self._om_sa_checks()]

    def action_open_checks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("VAT Checks"), 'res_model': 'om.l10n.sa.vat.check',
            'view_mode': 'list,form', 'domain': [('return_id', '=', self.id)],
            'context': {'default_return_id': self.id},
        }

    # ------------------------------------------------------------------
    # Working papers
    # ------------------------------------------------------------------

    def _om_export_data(self):
        """The boxes in the order of the ZATCA form (Amount, Adjustment, VAT Amount) and the journal items of each
        box."""
        data = super()._om_export_data()
        _ = self.env._
        columns = {'amount': _("Amount"), 'adjustment': _("Adjustment"), 'vat': _("VAT Amount"),
                   'vat_adjustment': _("VAT Adjustment")}
        collected = self._om_collect()
        for box in INPUT_BOXES:
            for column in ('amount', 'adjustment', 'vat', 'vat_adjustment'):
                for line, value in collected[box][column]:
                    partner = line.move_id.commercial_partner_id
                    data['details'].append({
                        'box': box, 'column': column, 'date': line.date, 'move': line.move_id.name or '',
                        'ref': line.move_id.ref or '', 'partner': partner.name or '', 'vat': partner.vat or '',
                        'label': line.name or '', 'account': line.account_id.code or '', 'value': value,
                    })
        data['columns'] = ['base', 'adjustment', 'tax']
        labels = {'base': _("Amount"), 'adjustment': _("Adjustment"), 'tax': _("VAT Amount")}
        data['labels'].update(
            columns={**labels, **columns}, tax=labels['tax'], vat=_("VAT Number"), reference=_("ZATCA Reference"),
            sheet_return=_("VAT Return"))
        return data

    def action_print(self):
        return self.env.ref('om_l10n_sa_vat.action_report_vat_return').report_action(self)


class SaVatReturnLine(models.Model):
    _name = 'om.l10n.sa.vat.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Saudi VAT Return Box'

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    kind = fields.Selection([('sale', 'Sales'), ('total_sale', 'Total Sales'), ('purchase', 'Purchases'),
                             ('total_purchase', 'Total Purchases'), ('vat', 'VAT')], required=True)
    tax = fields.Monetary(string='VAT Amount')
    computed_tax = fields.Monetary(string='VAT Amount (Computed)')
    is_input = fields.Boolean(help="The figures can be adjusted and changed by hand: the boxes of the sales and the "
                                   "purchases, the corrections (box 14) and the credit carried forward (box 15).")

    def action_open_items(self):
        self.ensure_one()
        items = self.return_id._om_box_lines(self.box)
        return {
            'type': 'ir.actions.act_window', 'name': self.name, 'res_model': 'account.move.line',
            'view_mode': 'list,form', 'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class SaVatAdjustment(models.Model):
    _name = 'om.l10n.sa.vat.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Saudi VAT Return Adjustment'

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.sa.vat.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('kind', 'in', ('sale', 'purchase'))]")
    reason = fields.Selection(ADJUSTMENT_REASONS, default='bad_debt')
    adjustment = fields.Monetary(help="Negative to reduce the box (e.g. bad debt relief).")
    tax = fields.Monetary(string='VAT Amount')

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()
        if any(record.line_id.box not in INPUT_BOXES for record in self):
            raise ValidationError(self.env._("An adjustment goes to a box of the sales or of the purchases."))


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
                raise ValidationError(self.env._(
                    "An error of SAR %(limit)s or more in the VAT is corrected by amending the return of that "
                    "period within 20 days of finding it, not in box 14.", limit='{:,.0f}'.format(CORRECTION_LIMIT)))
            if record.period_date >= record.return_id.date_from:
                raise ValidationError(self.env._("A correction concerns a period before the return."))

    def _om_check_editable(self):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))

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
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Saudi VAT Check'

    return_id = fields.Many2one('om.l10n.sa.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    code = fields.Selection(CHECKS, required=True)
    date = fields.Date(related='move_id.date')

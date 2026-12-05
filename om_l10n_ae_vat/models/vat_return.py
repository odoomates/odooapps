import re

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.binary import BinaryBytes

from odoo.addons.accounting_pdf_reports.report.report_tax_grid import _Evaluator
from . import trn, vat_file

# columns of the VAT201 tax report of l10n_ae: expression label -> field of the return line
COLUMNS = {'base': 'base', 'tax': 'vat', 'adj': 'adjustment'}
# box 1 lines of the VAT201 report -> emirate (code of res.country.state)
EMIRATE_BOXES = {'uae_1a': 'AZ', 'uae_1b': 'DU', 'uae_1c': 'SH', 'uae_1d': 'AJ', 'uae_1e': 'UQ', 'uae_1f': 'RK',
                 'uae_1g': 'FU'}
# a full tax invoice is needed above this value (in AED) even for a recipient who is not registered
FULL_INVOICE_LIMIT = 10000.0
SEVERITIES = [('error', 'Error'), ('warning', 'To Check'), ('info', 'Information')]


class L10nAeVatReturn(models.Model):
    _name = 'om.l10n.ae.vat.return'
    _description = 'UAE VAT 201 Return'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a VAT 201 return of this company for this tax period.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="Taxable person filing the return. The entries of its branches are included.")
    currency_id = fields.Many2one(related='company_id.currency_id')
    trn = fields.Char(string='TRN', related='company_id.vat', help="Tax Registration Number of the company.")
    period_type = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly')], string='Tax Period', required=True,
        default=lambda self: self.env.company.om_ae_vat_period or 'quarterly')
    date_from = fields.Date(
        string='Period', required=True, default=lambda self: self._default_date_from(),
        help="First day of the tax period. Quarterly periods follow the stagger set in the Accounting settings.")
    date_to = fields.Date(string='To', compute='_compute_date_to', store=True)
    due_date = fields.Date(string='Due Date', compute='_compute_date_to', store=True,
                           help="The 28th day after the end of the tax period: last day to file and pay.")
    state = fields.Selection(
        [('draft', 'Draft'), ('filed', 'Filed')], string='Status', default='draft', required=True, tracking=True)
    fta_reference = fields.Char(
        string='FTA Reference', tracking=True, copy=False,
        help="Reference number given by EmaraTax when the return is submitted.")
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    refund_request = fields.Boolean(
        string='Refund Requested', tracking=True,
        help="Box 15: the excess recoverable tax of the period is claimed back instead of carried forward.")
    profit_margin_scheme = fields.Boolean(
        string='Profit Margin Scheme Used', tracking=True,
        help="The company applied the profit margin scheme to supplies of the period.")
    line_ids = fields.One2many('om.l10n.ae.vat.return.line', 'return_id', string='Boxes')
    check_ids = fields.One2many('om.l10n.ae.vat.check', 'return_id', string='Checks')
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    payable = fields.Monetary(
        string='Payable Tax', compute='_compute_payable', store=True,
        help="Box 14: tax payable for the period (negative when the recoverable tax is higher).")
    period_closed = fields.Boolean(
        string='Taxes Closed', compute='_compute_period_closed',
        help="The tax lock date of the company covers the period, as set by the Tax Closing.")
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    adjustment_count = fields.Integer(compute='_compute_adjustment_count')
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Periods
    # ------------------------------------------------------------------

    @api.model
    def _om_period_start(self, company, day, period_type):
        """First day of the tax period of `company` that contains `day`."""
        start = day.replace(day=1)
        if period_type == 'quarterly':
            first_month = int(company.om_ae_vat_first_month or 1)
            start -= relativedelta(months=(start.month - first_month) % 3)
        return start

    @api.model
    def _default_date_from(self):
        company = self.env.company
        period_type = company.om_ae_vat_period or 'quarterly'
        current = self._om_period_start(company, fields.Date.context_today(self), period_type)
        return self._om_period_start(company, current - relativedelta(days=1), period_type)

    @api.depends('date_from', 'period_type')
    def _compute_date_to(self):
        for record in self:
            if not record.date_from:
                record.date_to = record.due_date = False
                continue
            months = 3 if record.period_type == 'quarterly' else 1
            record.date_to = record.date_from.replace(day=1) + relativedelta(months=months, days=-1)
            record.due_date = record.date_to + relativedelta(days=28)

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            if not record.date_from or not record.date_to:
                record.name = self.env._("VAT 201")
            elif record.period_type == 'quarterly':
                record.name = self.env._("VAT 201 %(start)s - %(end)s", start=record.date_from.strftime('%b'),
                                         end=record.date_to.strftime('%b %Y'))
            else:
                record.name = self.env._("VAT 201 %(period)s", period=record.date_from.strftime('%b %Y'))

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(self.env._("A tax period starts on the first day of a month."))
            if record.period_type == 'quarterly' and \
                    record._om_period_start(record.company_id, record.date_from, 'quarterly') != record.date_from:
                first_month = int(record.company_id.om_ae_vat_first_month or 1)
                months = [fields.Date.today().replace(month=(first_month - 1 + 3 * index) % 12 + 1, day=1)
                          for index in range(4)]
                raise ValidationError(self.env._(
                    "The quarterly tax periods of %(company)s start in %(months)s (Accounting settings, UAE VAT "
                    "tax period).", company=record.company_id.name,
                    months=', '.join(month.strftime('%B') for month in sorted(months, key=lambda d: d.month))))

    @api.depends('line_ids.vat', 'line_ids.box')
    def _compute_payable(self):
        for record in self:
            record.payable = sum(record.line_ids.filtered(lambda line: line.box == '14').mapped('vat'))

    @api.depends('company_id', 'date_to')
    def _compute_period_closed(self):
        for record in self:
            record.period_closed = record._om_period_closed()

    def _om_period_closed(self):
        self.ensure_one()
        if not self.date_to or not self.company_id:
            return False
        lock_date = self.company_id.with_context(ignore_exceptions=True).user_tax_lock_date
        return bool(lock_date and lock_date >= self.date_to)

    @api.depends('check_ids.severity')
    def _compute_check_counts(self):
        for record in self:
            record.error_count = len(record.check_ids.filtered(lambda check: check.severity == 'error'))
            record.warning_count = len(record.check_ids.filtered(lambda check: check.severity == 'warning'))

    def _compute_adjustment_count(self):
        for record in self:
            record.adjustment_count = record.date_from and record.date_to and \
                self.env['account.report.external.value'].search_count(record._om_adjustment_domain()) or 0

    # ------------------------------------------------------------------
    # Figures: the VAT201 tax report of l10n_ae
    # ------------------------------------------------------------------

    @api.model
    def _om_report(self):
        return self.env.ref('l10n_ae.tax_report')

    def _om_evaluator(self):
        self.ensure_one()
        return _Evaluator(self.env, self._om_report(), {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'target_move': 'posted',
            'used_context': {'company_id': self.company_id.id},
        })

    @api.model
    def _om_box(self, report_line):
        """Box number of a line of the VAT201 report: '1a' for uae_1a, '14' for "14. Payable tax..."."""
        if report_line.code and report_line.code.startswith('uae_'):
            return report_line.code[4:]
        match = re.match(r'\s*(\d+)\.', report_line.name or '')
        return match.group(1) if match else ''

    def _om_figures(self):
        """[(report line, {field: value})] of the VAT201 report for the period, in the order of the report."""
        self.ensure_one()
        evaluator = self._om_evaluator()
        currency = self.currency_id
        rows = []

        def walk(report_lines):
            for report_line in report_lines.sorted(lambda line: (line.sequence, line.id)):
                values = {}
                for expression in report_line.expression_ids:
                    if expression.label in COLUMNS:
                        values[COLUMNS[expression.label]] = currency.round(evaluator.value(expression) or 0.0)
                rows.append((report_line, values))
                walk(report_line.children_ids)

        walk(self._om_report().line_ids.filtered(lambda line: not line.parent_id))
        return rows

    def _om_differences(self):
        """Boxes whose stored figures differ from the books and adjustments today."""
        self.ensure_one()
        stored = {line.report_line_id.id: line for line in self.line_ids}
        currency = self.currency_id
        boxes = []
        for report_line, values in self._om_figures():
            line = stored.get(report_line.id)
            if not line:
                boxes.append(self._om_box(report_line) or report_line.name)
                continue
            if any(not currency.is_zero(line[name] - value) for name, value in values.items()):
                boxes.append(line.box or line.name)
        return boxes

    def action_compute(self):
        Line = self.env['om.l10n.ae.vat.return.line']
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            record.line_ids.unlink()
            vals_list = []
            for sequence, (report_line, values) in enumerate(record._om_figures(), start=1):
                vals_list.append({
                    'return_id': record.id,
                    'sequence': sequence,
                    'report_line_id': report_line.id,
                    'box': record._om_box(report_line),
                    'name': report_line.name,
                    'level': report_line.hierarchy_level,
                    'display_type': False if values else 'line_section',
                    'has_base': 'base' in values,
                    'has_vat': 'vat' in values,
                    'has_adjustment': 'adjustment' in values,
                    **values,
                })
            Line.create(vals_list)
            record.write({'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
            record._om_run_checks()
        return True

    # ------------------------------------------------------------------
    # Adjustments: core account.report.external.value of the VAT201 report
    # ------------------------------------------------------------------

    def _om_adjustment_expressions(self):
        return self._om_report().line_ids.expression_ids.filtered(lambda expression: expression.engine == 'external')

    def _om_adjustment_domain(self):
        self.ensure_one()
        return [
            ('company_id', '=', self.company_id.id),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('target_report_expression_id', 'in', self._om_adjustment_expressions().ids),
        ]

    def action_open_adjustments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Adjustments of %(name)s", name=self.name),
            'res_model': 'account.report.external.value',
            'view_mode': 'list',
            'views': [(self.env.ref('om_l10n_ae_vat.view_external_value_list').id, 'list')],
            'domain': self._om_adjustment_domain(),
            'context': {
                'default_company_id': self.company_id.id,
                'default_date': self.date_to,
                'om_ae_report_id': self._om_report().id,
            },
        }

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_tags(self, code, label='base'):
        """Tax tags of a tax_tags expression of the VAT201 report."""
        report = self._om_report()
        expressions = report.line_ids.filtered(lambda line: line.code == code).expression_ids.filtered(
            lambda expression: expression.label == label and expression.engine == 'tax_tags')
        Tag = self.env['account.account.tag']
        return Tag.union(Tag._get_tax_tags(expression.formula, report.country_id.id) for expression in expressions)

    def _om_check_values(self):
        """[{severity, code, name, move_id, partner_id}] of the documents and settings of the period."""
        self.ensure_one()
        company = self.company_id
        checks = []

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'name': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        _ = self.env._
        if not self.compute_date:
            add('error', 'compute', _("Compute the return first."))
        problem = trn.problem(company.vat)
        if problem == 'missing':
            add('error', 'company_trn', _("The Tax Registration Number (TRN) of %(company)s is missing.",
                                          company=company.name), partner=company.partner_id)
        elif problem == 'format':
            add('warning', 'company_trn', _("The TRN %(vat)s of %(company)s is not 15 digits.", vat=company.vat,
                                            company=company.name), partner=company.partner_id)
        if company.state_id.country_id.code != 'AE':
            add('warning', 'company_emirate', _("The emirate (state) of %(company)s is not set: the default sales "
                                                "tax and the box 1 emirate depend on it.", company=company.name),
                partner=company.partner_id)

        MoveLine = self.env['account.move.line']
        period = [('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
                  ('date', '>=', self.date_from), ('date', '<=', self.date_to)]

        # box 1: standard rated supplies by emirate
        emirate_of_tag = {}
        for code, state_code in EMIRATE_BOXES.items():
            for tag in self._om_tags(code):
                emirate_of_tag[tag.id] = state_code
        lines = MoveLine.search(period + [('tax_tag_ids', 'in', list(emirate_of_tag))], order='move_id, id')
        for move, move_lines in lines.grouped('move_id').items():
            if not move.is_sale_document(include_receipts=True):
                continue
            partner = move.commercial_partner_id
            emirates = {emirate_of_tag[tag] for tag in move_lines.tax_tag_ids.ids if tag in emirate_of_tag}
            if partner.country_id and partner.country_id.code != 'AE':
                add('warning', 'foreign_emirate', _(
                    "%(move)s: %(partner)s is outside the UAE but the invoice carries a 5 %% emirate tax (box 1); "
                    "an export is zero rated (box 4).", move=move.name, partner=partner.name), move)
                continue
            if not partner.state_id:
                add('warning', 'emirate_missing', _("%(move)s: the emirate of %(partner)s is not set.",
                                                    move=move.name, partner=partner.name), move)
            elif partner.state_id.code not in emirates:
                add('warning', 'emirate_mismatch', _(
                    "%(move)s: %(partner)s is in %(state)s but the tax is reported in another emirate.",
                    move=move.name, partner=partner.name, state=partner.state_id.name), move)
            # a customer without a TRN is taken as not registered (simplified tax invoice): only the format is checked
            if partner.vat and trn.problem(partner.vat):
                add('warning', 'partner_trn', _(
                    "%(move)s: the TRN %(vat)s of %(partner)s is not 15 digits.", move=move.name, vat=partner.vat,
                    partner=partner.name), move)
            if abs(move.amount_total_signed) > FULL_INVOICE_LIMIT and not (partner.street or partner.city):
                add('warning', 'full_invoice', _(
                    "%(move)s: a full tax invoice (above AED 10,000) needs the address of %(partner)s.",
                    move=move.name, partner=partner.name), move)

        # reverse charge on a bill of a UAE supplier: only for some goods (gold, diamonds, oil, electronics...)
        reverse_charge = self._om_tags('uae_3')
        if reverse_charge:
            lines = MoveLine.search(period + [('tax_tag_ids', 'in', reverse_charge.ids)], order='move_id, id')
            for move in lines.move_id:
                if move.commercial_partner_id.country_id.code == 'AE':
                    add('warning', 'domestic_reverse_charge', _(
                        "%(move)s: reverse charge on a bill of the UAE supplier %(partner)s. Within the UAE it "
                        "applies only to some goods (gold and diamonds, crude oil and natural gas, electronic "
                        "devices...): check the tax.", move=move.name, partner=move.commercial_partner_id.name),
                        move)

        # imports: the customs declaration number is expected in the reference of the bill
        imports = self._om_tags('uae_6')
        if imports:
            lines = MoveLine.search(period + [('tax_tag_ids', 'in', imports.ids)], order='move_id, id')
            for move in lines.move_id.filtered(lambda m: not m.ref):
                add('warning', 'import_reference', _(
                    "%(move)s: import without a customs declaration number in its reference.", move=move.name), move)

        # credit notes without the invoice they correct
        tagged = self._om_report_tags()
        refunds = MoveLine.search(period + [('tax_tag_ids', 'in', tagged.ids),
                                            ('move_id.move_type', 'in', ('out_refund', 'in_refund')),
                                            ('move_id.reversed_entry_id', '=', False)]).move_id
        for move in refunds:
            add('warning', 'refund_origin', _("%(move)s: credit note without the original invoice.",
                                              move=move.name), move)

        # taxes that reach no box: out of scope, purchases at 0 % or exempt, import VAT paid at customs
        lines = MoveLine.search(period + [('display_type', '=', 'product'), ('tax_ids', '!=', False),
                                          ('tax_tag_ids', '=', False),
                                          ('journal_id.type', 'in', ('sale', 'purchase'))])
        for move in lines.move_id:
            taxes = lines.filtered(lambda line: line.move_id == move).tax_ids
            add('info', 'no_box', _("%(move)s: %(taxes)s reach no box of the return.", move=move.name,
                                    taxes=', '.join(taxes.mapped('name'))), move)

        # documents of the period not posted
        drafts = self.env['account.move'].search([
            ('company_id', 'child_of', company.id), ('state', '=', 'draft'),
            ('move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund', 'out_receipt', 'in_receipt')),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
        for move in drafts:
            add('warning', 'draft', _("%(move)s is a draft dated in the period: it is not in the return.",
                                      move=move.display_name), move)

        # excess recoverable tax carried forward for more than five years
        old = self.search([('company_id', '=', company.id), ('state', '=', 'filed'), ('payable', '<', 0),
                           ('refund_request', '=', False), ('id', '!=', self.id),
                           ('date_to', '<', self.date_to - relativedelta(years=5))])
        for record in old:
            add('info', 'old_credit', _(
                "%(name)s: the excess recoverable tax of this period was carried forward more than five years "
                "ago: check whether it can still be claimed.", name=record.name))

        if not self._om_period_closed():
            add('info', 'tax_closing', _("Close the taxes of the period (Tax Closing) before marking the return as "
                                         "filed."))
        return checks

    def _om_report_tags(self):
        """All the tax tags of the VAT201 report."""
        report = self._om_report()
        Tag = self.env['account.account.tag']
        return Tag.union(Tag._get_tax_tags(expression.formula, report.country_id.id) for expression in
                         report.line_ids.expression_ids.filtered(lambda e: e.engine == 'tax_tags'))

    def _om_run_checks(self):
        for record in self:
            record.check_ids.unlink()
            self.env['om.l10n.ae.vat.check'].create([
                {**values, 'return_id': record.id, 'sequence': index}
                for index, values in enumerate(record._om_check_values(), start=1)])

    def action_run_checks(self):
        if any(record.state != 'draft' for record in self):
            raise UserError(self.env._("The checks run on draft returns."))
        self._om_run_checks()
        return True

    # ------------------------------------------------------------------
    # Filing
    # ------------------------------------------------------------------

    def action_close_taxes(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Tax Closing"),
            'res_model': 'account.tax.closing.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_company_id': self.company_id.id,
                'default_date_from': self.date_from,
                'default_date_to': self.date_to,
            },
        }

    def action_file(self):
        for record in self:
            if record.state != 'draft':
                continue
            if not record.compute_date:
                raise UserError(self.env._("Compute the return before marking it as filed."))
            if not record.fta_reference or not record.filing_date:
                raise UserError(self.env._("Give the FTA reference and the filing date of the return first."))
            record._om_run_checks()
            errors = record.check_ids.filtered(lambda check: check.severity == 'error')
            if errors:
                raise UserError(self.env._("The return cannot be filed:\n%(errors)s",
                                           errors='\n'.join(errors.mapped('name'))))
            boxes = record._om_differences()
            if boxes:
                raise UserError(self.env._(
                    "The books or the adjustments changed since the return was computed (boxes %(boxes)s): compute "
                    "it again before filing.", boxes=', '.join(boxes)))
            if not record._om_period_closed():
                raise UserError(self.env._(
                    "Close the taxes of the period first (Close Taxes): the tax lock date keeps the figures of a "
                    "filed return from changing."))
            record.write({'state': 'filed'})
        return True

    def action_draft(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._("Only an accounting administrator can reset a filed return."))
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        locked = set(vals) - {'state', 'message_main_attachment_id', 'xlsx_file', 'xlsx_filename'}
        if locked and vals.get('state') != 'draft' and any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()

    # ------------------------------------------------------------------
    # Exports
    # ------------------------------------------------------------------

    def _om_box_items(self, report_line, evaluator=None):
        """Journal items of a box: those carrying the tax tags of its tax_tags expressions."""
        self.ensure_one()
        expressions = report_line.expression_ids.filtered(lambda expression: expression.engine == 'tax_tags')
        if not expressions:
            return self.env['account.move.line']
        Tag = self.env['account.account.tag']
        country = self._om_report().country_id
        tags = Tag.union(Tag._get_tax_tags(expression.formula, country.id) for expression in expressions)
        evaluator = evaluator or self._om_evaluator()
        domain = evaluator._domain('strict_range') & Domain('tax_tag_ids', 'in', tags.ids)
        return self.env['account.move.line'].search(domain, order='date, move_id, id')

    def _om_export_data(self):
        self.ensure_one()
        company = self.company_id
        boxes = []
        details = []
        evaluator = self._om_evaluator()
        for line in self.line_ids:
            boxes.append({
                'box': line.box, 'name': line.name, 'section': line.display_type == 'line_section',
                'base': line.base if line.has_base else None, 'vat': line.vat if line.has_vat else None,
                'adjustment': line.adjustment if line.has_adjustment else None,
            })
            if not line.can_drill:
                continue
            tag_sign = {}
            for expression in line.report_line_id.expression_ids.filtered(lambda e: e.engine == 'tax_tags'):
                sign = -1 if expression.formula.startswith('-') else 1
                for tag in self.env['account.account.tag']._get_tax_tags(expression.formula,
                                                                         self._om_report().country_id.id):
                    tag_sign[tag.id] = (expression.label, sign)
            for item in self._om_box_items(line.report_line_id, evaluator):
                amounts = {'base': 0.0, 'tax': 0.0}
                for tag in item.tax_tag_ids:
                    if tag.id in tag_sign:
                        label, sign = tag_sign[tag.id]
                        amounts[label] = sign * item.balance
                partner = item.move_id.commercial_partner_id
                details.append({
                    'box': line.box, 'date': item.date, 'move': item.move_id.name, 'ref': item.move_id.ref or '',
                    'partner': partner.name or '', 'trn': partner.vat or '', 'label': item.name or '',
                    'account': item.account_id.code or '', 'base': amounts['base'], 'vat': amounts['tax'],
                })
        reasons = dict(self.env['account.report.external.value']._fields['om_ae_reason']._description_selection(
            self.env))
        adjustments = [{
            'box': self._om_box(value.target_report_line_id), 'date': value.date, 'name': value.name,
            'reason': reasons.get(value.om_ae_reason, ''), 'value': value.value,
        } for value in self.env['account.report.external.value'].search(self._om_adjustment_domain())]
        severities = dict(SEVERITIES)
        return {
            'title': self.name,
            'company': company.name,
            'trn': company.vat or '',
            'date_from': self.date_from,
            'date_to': self.date_to,
            'due_date': self.due_date,
            'state': dict(self._fields['state']._description_selection(self.env))[self.state],
            'fta_reference': self.fta_reference or '',
            'currency': self.currency_id.name,
            'refund_request': self.refund_request,
            'profit_margin_scheme': self.profit_margin_scheme,
            'boxes': boxes,
            'details': details,
            'adjustments': adjustments,
            'checks': [{'severity': severities[check.severity], 'name': check.name} for check in self.check_ids],
            'labels': {
                'box': self.env._("Box"), 'description': self.env._("Description"), 'base': self.env._("Amount"),
                'vat': self.env._("VAT Amount"), 'adjustment': self.env._("Adjustment"),
                'date': self.env._("Date"), 'move': self.env._("Entry"), 'ref': self.env._("Reference"),
                'partner': self.env._("Partner"), 'trn': self.env._("TRN"), 'label': self.env._("Label"),
                'account': self.env._("Account"), 'reason': self.env._("Reason"), 'value': self.env._("Value"),
                'severity': self.env._("Level"), 'check': self.env._("Check"),
                'company': self.env._("Company"), 'period': self.env._("Period"), 'due': self.env._("Due Date"),
                'status': self.env._("Status"), 'reference': self.env._("FTA Reference"),
                'refund': self.env._("Box 15 - Refund requested"),
                'pms': self.env._("Profit margin scheme used"), 'yes': self.env._("Yes"), 'no': self.env._("No"),
                'sheet_return': self.env._("VAT 201"), 'sheet_details': self.env._("Transactions"),
                'sheet_adjustments': self.env._("Adjustments"), 'sheet_checks': self.env._("Checks"),
            },
        }

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = 'VAT201_%s_%s.xlsx' % (trn.clean(self.company_id.vat) or self.company_id.id,
                                          self.date_to.strftime('%Y%m'))
        self.write({
            'xlsx_file': BinaryBytes(vat_file.build_xlsx(self._om_export_data()), filename),
            'xlsx_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    def action_print_pdf(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        return self.env.ref('om_l10n_ae_vat.action_report_vat_return').report_action(self)


class L10nAeVatReturnLine(models.Model):
    _name = 'om.l10n.ae.vat.return.line'
    _description = 'UAE VAT 201 Return Box'
    _order = 'return_id, sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.ae.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    sequence = fields.Integer(default=100)
    report_line_id = fields.Many2one('account.report.line', string='Report Line', ondelete='set null')
    box = fields.Char(string='Box')
    name = fields.Char(string='Description', required=True)
    level = fields.Integer()
    display_type = fields.Selection([('line_section', 'Section')])
    base = fields.Monetary(string='Amount', readonly=True)
    vat = fields.Monetary(string='VAT Amount', readonly=True)
    adjustment = fields.Monetary(
        string='Adjustment', readonly=True,
        help="Sum of the adjustments of the box (Adjustments button) when the return was computed.")
    has_base = fields.Boolean()
    has_vat = fields.Boolean()
    has_adjustment = fields.Boolean()
    can_drill = fields.Boolean(compute='_compute_can_drill')

    @api.depends('report_line_id')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = any(expression.engine == 'tax_tags' for expression in line.report_line_id.expression_ids)

    def action_open_items(self):
        self.ensure_one()
        items = self.return_id._om_box_items(self.report_line_id)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Box %(box)s", box=self.box) if self.box else self.name,
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class L10nAeVatCheck(models.Model):
    _name = 'om.l10n.ae.vat.check'
    _description = 'UAE VAT 201 Return Check'
    _order = 'return_id, sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.ae.vat.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
    sequence = fields.Integer(default=100)
    severity = fields.Selection(SEVERITIES, string='Level', required=True, default='warning')
    code = fields.Char(string='Check')
    name = fields.Char(string='Message', required=True)
    move_id = fields.Many2one('account.move', string='Document', ondelete='cascade')
    partner_id = fields.Many2one('res.partner', string='Partner', ondelete='set null')

    def action_open(self):
        self.ensure_one()
        record = self.move_id or self.partner_id
        if not record:
            return self.return_id.get_formview_action()
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'view_mode': 'form',
        }

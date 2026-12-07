"""The monthly sales tax return of Pakistan (Sales Tax Act, 1990) on the tax return frame of om_account_tax_return:
the boxes of the report om_l10n_pk_sales_tax.sales_tax_report, read from the taxes set to each box (the taxes of the
Pakistani chart of accounts have no tax grids), the 90% limit of the input tax (section 8B), the balance brought
forward from the previous return, the due dates (tax paid by the 15th, return filed by the 18th of the next month,
Sales Tax Rules 2006, rule 18) and the Pakistani checks.

The Annex-A and Annex-C files of the return are not produced: SRO 2271(I)/2026 replaced their templates and the new
layouts are not published yet."""
import ast

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

PAYMENT_DAY = 15
FILING_DAY = 18
# the codes of the report lines the return reads
BROUGHT_FORWARD = 'PKST_19'
CARRIED_FORWARD = 'PKST_21'
PAYABLE = 'PKST_23'
OUTPUT_TAX = 'PKST_9'
ABOVE_LIMIT = 'PKST_15'
WITHHELD_AS_AGENT = 'PKST_18'
REASONS = [
    ('debit_note', 'Debit or credit note of an earlier period'),
    ('input_late', 'Input tax of an earlier period (within six months)'),
    ('capital_asset', 'Input tax on capital goods'),
    ('apportionment', 'Input tax apportionment (exempt supplies)'),
    ('bad_debt', 'Bad debt'),
    ('correction', 'Correction of an earlier period'),
    ('other', 'Other'),
]


class OmL10nPkSalesTaxReturn(models.Model):
    """The sales tax return of a company and a month, on the tax return frame."""
    _name = 'om.l10n.pk.sales.tax.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Pakistan Sales Tax Return'

    _om_line_model = 'om.l10n.pk.sales.tax.return.line'
    _om_adjustment_model = 'om.l10n.pk.sales.tax.adjustment'
    _om_check_model = 'om.l10n.pk.sales.tax.check'

    vat = fields.Char(string='NTN')
    strn = fields.Char(string='STRN', related='company_id.om_pk_strn')
    period_type = fields.Selection(default='monthly')
    date_due = fields.Date(string='Filing Due Date', help="The return is filed by the 18th of the next month.")
    payment_due = fields.Date(string='Payment Due Date', compute='_compute_dates', store=True,
                              help="The tax is paid by the 15th of the next month, before the return is filed.")
    reference = fields.Char(string='Filing Reference',
                            help="The reference of the return filed in IRIS, or the computer payment receipt (CPR).")
    payment_reference = fields.Char(string='CPR / PSID', tracking=True, copy=False,
                                    help="The payment slip ID (PSID) or the computer payment receipt of the tax paid.")
    line_ids = fields.One2many('om.l10n.pk.sales.tax.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.pk.sales.tax.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.pk.sales.tax.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    output_tax = fields.Monetary(string='Output Tax', compute='_compute_figures', store=True)
    tax_payable = fields.Monetary(string='Sales Tax Payable', compute='_compute_figures', store=True,
                                  help="Box 23: the tax to pay for the month, the tax withheld as withholding agent "
                                       "included.")
    carried_forward = fields.Monetary(string='Carried Forward', compute='_compute_figures', store=True,
                                      help="Box 21: the input tax left over, brought forward to the next return.")
    above_limit = fields.Monetary(
        string='Input Tax Above the 90% Limit', compute='_compute_figures', store=True,
        help="Box 15: the input tax above 90% of the output tax (section 8B). It is not carried forward: it may be "
             "adjusted or refunded later under section 8B(2).")

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('date_from', 'period_type')
    def _compute_dates(self):
        super()._compute_dates()
        for record in self:
            record.payment_due = record.date_to + relativedelta(days=1) + relativedelta(day=PAYMENT_DAY) if record.date_to else False

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type != 'monthly':
                raise ValidationError(self.env._("The sales tax return is monthly."))
        return super()._check_period()

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_figures(self):
        for record in self:
            figures = record._om_pk_figures()
            record.output_tax = figures.get(OUTPUT_TAX, 0.0)
            record.tax_payable = figures.get(PAYABLE, 0.0)
            record.carried_forward = figures.get(CARRIED_FORWARD, 0.0)
            record.above_limit = figures.get(ABOVE_LIMIT, 0.0)

    def _om_pk_figures(self):
        """{report line code: tax} of the boxes of the return."""
        self.ensure_one()
        return {line.report_line_id.code: line.tax for line in self.line_ids if line.report_line_id and line.has_tax}

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("Sales Tax Return")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('om_l10n_pk_sales_tax.sales_tax_report', raise_if_not_found=False) \
            or self.env['account.report']

    @api.model
    def _om_due_date(self, date_to):
        """The 18th of the month after the period."""
        return date_to + relativedelta(days=1) + relativedelta(day=FILING_DAY)

    def _om_result_line(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda line: line.report_line_id.code == PAYABLE)[:1] or super()._om_result_line()

    def _om_previous(self):
        """The return of the month before, of the same company."""
        self.ensure_one()
        if not self.date_from:
            return self.browse()
        return self.search([('company_id', '=', self.company_id.id), ('id', '!=', self.id or 0),
                            ('date_from', '=', self.date_from - relativedelta(months=1))], limit=1)

    def _om_evaluator(self, overrides=None):
        """The balance brought forward is the balance carried forward by the return of the month before."""
        evaluator = super()._om_evaluator()
        expression = self._om_report().line_ids.filtered(
            lambda line: line.code == BROUGHT_FORWARD).expression_ids.filtered(lambda e: e.label == 'tax')
        if expression:
            previous = self._om_previous()
            evaluator.cache[expression.id] = previous._om_pk_figures().get(CARRIED_FORWARD, 0.0) if previous else 0.0
        evaluator.cache.update(overrides or {})
        return evaluator

    def _om_box_items(self, report_line, evaluator=None):
        """The journal items of the taxes set to the box."""
        self.ensure_one()
        evaluator = evaluator or self._om_evaluator()
        found = []
        for column, expression in self._om_line_expressions(report_line).items():
            if expression.engine != 'domain':
                continue
            sign = -1 if (expression.subformula or '').startswith('-') else 1
            items = self.env['account.move.line'].search(
                evaluator._domain(expression.date_scope) & Domain(ast.literal_eval(expression.formula)),
                order='date, move_id, id')
            found += [(item, column, sign * item.balance) for item in items]
        return found

    def _om_xlsx_filename(self):
        self.ensure_one()
        ntn = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'Sales_Tax_Return_%s_%s.xlsx' % (ntn, self.date_to.strftime('%Y%m'))

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'payment_reference'}

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_pk_mapped_taxes(self):
        return self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', 'parent_of', self.company_id.id), ('om_pk_st_box', '!=', False)])

    def _om_check_values(self):
        _ = self.env._
        company = self.company_id
        # the generic checks read the tax grids of the report, which this report has none of: drop those
        checks = [check for check in super()._om_check_values()
                  if check['code'] not in ('no_box', 'refund_origin', 'after_filing')]

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        for check in checks:
            if check['code'] == 'company_vat':
                check['message'] = _("The NTN of %(company)s is missing.", company=company.name)
        if not company.om_pk_strn:
            add('warning', 'strn', _("The sales tax registration number (STRN) of %(company)s is missing: set it in "
                                     "the Accounting settings.", company=company.name), partner=company.partner_id)
        MoveLine = self.env['account.move.line']
        period = self._om_period_domain()
        mapped = self._om_pk_mapped_taxes()
        # sales and purchases with a sales tax set to no box of the return
        lines = MoveLine.search(period + [
            ('parent_state', '=', 'posted'), ('display_type', '=', 'product'), ('tax_ids', '!=', False),
            ('journal_id.type', 'in', ('sale', 'purchase')),
        ])
        for move, move_lines in lines.grouped('move_id').items():
            missing = move_lines.tax_ids.filtered(
                lambda tax: tax not in mapped and not tax.is_withholding_tax and tax.amount_type != 'group')
            if missing:
                add('warning', 'no_box', _("%(move)s: %(taxes)s go to no box of the sales tax return (Sales Tax "
                                           "Mapping).", move=move.name, taxes=', '.join(missing.mapped('name'))), move)
        # credit notes without the invoice they correct (a debit or credit note names the original invoice)
        refunds = MoveLine.search(period + [
            ('parent_state', '=', 'posted'), ('tax_line_id', 'in', mapped.ids),
            ('move_id.move_type', 'in', ('out_refund', 'in_refund')), ('move_id.reversed_entry_id', '=', False),
        ]).move_id
        for move in refunds:
            add('warning', 'refund_origin', _("%(move)s: credit note without the invoice it corrects.",
                                              move=move.name), move)
        # documents entered in a filed month after it was filed
        filed = self.search([('company_id', '=', company.id), ('state', '=', 'filed'), ('id', '!=', self.id or 0),
                             ('filed_on', '!=', False)])
        for other in filed:
            late = MoveLine.search([
                ('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
                ('date', '>=', other.date_from), ('date', '<=', other.date_to),
                ('move_id.create_date', '>', other.filed_on), ('tax_line_id', 'in', mapped.ids),
            ]).move_id
            for move in late:
                add('error', 'after_filing', _("%(move)s was entered after %(name)s was filed: it is not in that "
                                               "return.", move=move.name, name=other.name), move)
        # the balance brought forward differs from the one the previous return carried forward
        previous = self._om_previous()
        if self.line_ids:
            brought = self.line_ids.filtered(lambda line: line.report_line_id.code == BROUGHT_FORWARD)
            if previous and brought and not self.currency_id.is_zero(
                    brought.tax - previous._om_pk_figures().get(CARRIED_FORWARD, 0.0)):
                add('warning', 'brought_forward', _(
                    "The balance brought forward differs from the balance carried forward by %(name)s.",
                    name=previous.name))
            elif not previous and self.search_count([('company_id', '=', company.id),
                                                     ('date_from', '<', self.date_from)], limit=1):
                add('warning', 'previous_missing', _(
                    "There is no return for the month before: the balance brought forward is not known."))
        if self.above_limit:
            add('info', 'input_limit', _(
                "Input tax of %(amount)s is above 90%% of the output tax (section 8B): it is not adjusted in this "
                "return.", amount=self._om_pk_money(self.above_limit)))
        if self.tax_payable and not self.payment_reference:
            add('info', 'payment', _("No CPR or PSID yet: the tax is paid by %(date)s.",
                                     date=self.payment_due and fields.Date.to_string(self.payment_due)))
        return checks

    def _om_pk_money(self, amount):
        return '%s %s' % (self.currency_id.name, '{:,.2f}'.format(amount))

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        data['labels'].update(vat=_("NTN"), sheet_return=_("Sales Tax Return"))
        if self.line_ids:
            notes = [_("STRN: %(strn)s", strn=self.company_id.om_pk_strn or '-'),
                     _("Tax paid by %(payment)s, return filed by %(filing)s.",
                       payment=fields.Date.to_string(self.payment_due), filing=fields.Date.to_string(self.date_due))]
            if self.payment_reference:
                notes.append(_("CPR / PSID: %(reference)s", reference=self.payment_reference))
            data['boxes'] += [{'box': '', 'name': name, 'level': 0, 'section': section, 'manual': False, 'note': '',
                               'base': None, 'tax': None, 'adjustment': None}
                              for name, section in [(_("FBR"), True)] + [(text, False) for text in notes]]
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_pk_sales_tax.action_report_sales_tax_return').report_action(self)


class OmL10nPkSalesTaxReturnLine(models.Model):
    _name = 'om.l10n.pk.sales.tax.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Pakistan Sales Tax Return Box'

    return_id = fields.Many2one('om.l10n.pk.sales.tax.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    base = fields.Monetary(string='Value')
    tax = fields.Monetary(string='Sales Tax')

    @api.depends('report_line_id')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = any(expression.engine == 'domain' for expression in line.report_line_id.expression_ids)


class OmL10nPkSalesTaxAdjustment(models.Model):
    _name = 'om.l10n.pk.sales.tax.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Pakistan Sales Tax Return Adjustment'

    return_id = fields.Many2one('om.l10n.pk.sales.tax.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.pk.sales.tax.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Monetary(string='Value', help="Added to the value of the box; negative to reduce it.")
    tax = fields.Monetary(string='Sales Tax', help="Added to the sales tax of the box; negative to reduce it.")

    @api.model
    def _om_selection_reason(self):
        return REASONS

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nPkSalesTaxCheck(models.Model):
    _name = 'om.l10n.pk.sales.tax.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Pakistan Sales Tax Return Check'

    return_id = fields.Many2one('om.l10n.pk.sales.tax.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')

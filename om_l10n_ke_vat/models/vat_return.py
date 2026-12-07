"""The monthly VAT return of Kenya (VAT3, filed on iTax) on the tax return frame of om_account_tax_return: the boxes
of the Kenyan tax report of Odoo Community (``l10n_ke.tax_report_ke``, boxes 1 to 26), the credit brought forward
from the return of the month before (box 19), the withholding VAT credits (box 20) with the withholding certificates
of the customers, the due date (the 20th of the next month), the Kenyan checks and the iTax sheets: the CSV files
of the sales, purchases and withholding credits sections of the VAT3 template of KRA (``itax_file.py``)."""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from . import itax_file

FILING_DAY = 20
BROUGHT_FORWARD = 'box_19'
WITHHOLDING_CREDIT = 'box_20'
OUTPUT_VAT = 'box_6'
DEDUCTIBLE = 'box_17'
NET = 'box_26'
REASONS = [
    ('credit_note', 'Credit or debit note of an earlier period'),
    ('input_late', 'Input VAT of an earlier period'),
    ('apportionment', 'Input VAT apportionment (exempt supplies)'),
    ('bad_debt', 'Bad debt relief'),
    ('correction', 'Correction of an earlier period'),
    ('other', 'Other'),
]


class OmL10nKeVatReturn(models.Model):
    """The VAT3 return of a company and a month, on the tax return frame."""
    _name = 'om.l10n.ke.vat.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Kenya VAT3 Return'

    _om_line_model = 'om.l10n.ke.vat.return.line'
    _om_adjustment_model = 'om.l10n.ke.vat.adjustment'
    _om_check_model = 'om.l10n.ke.vat.check'

    vat = fields.Char(string='KRA PIN')
    period_type = fields.Selection(default='monthly')
    date_due = fields.Date(help="The VAT3 return is filed and the VAT paid by the 20th of the next month.")
    reference = fields.Char(help="The acknowledgement receipt number of the return filed on iTax.")
    payment_reference = fields.Char(string='Payment Registration Number', tracking=True, copy=False,
                                    help="The payment registration number (PRN) of the VAT paid.")
    line_ids = fields.One2many('om.l10n.ke.vat.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.ke.vat.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.ke.vat.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    output_vat = fields.Monetary(string='Output VAT', compute='_compute_figures', store=True)
    deductible_vat = fields.Monetary(string='Deductible Input VAT', compute='_compute_figures', store=True)
    withholding_credit = fields.Monetary(string='Withholding VAT Credit', compute='_compute_figures', store=True,
                                         help="Box 20: the VAT withheld by the customers of the period.")
    net_vat = fields.Monetary(string='Net VAT Payable', compute='_compute_figures', store=True,
                              help="Box 26: the VAT to pay; negative, the credit carried forward to the next month.")
    itax_file = fields.Binary(string='iTax Sheets', readonly=True, attachment=True, copy=False)
    itax_filename = fields.Char(readonly=True, copy=False)

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type != 'monthly':
                raise ValidationError(self.env._("The VAT3 return is monthly."))
        return super()._check_period()

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_figures(self):
        for record in self:
            figures = record._om_ke_figures()
            record.output_vat = figures.get(OUTPUT_VAT, 0.0)
            record.deductible_vat = figures.get(DEDUCTIBLE, 0.0)
            record.withholding_credit = figures.get(WITHHOLDING_CREDIT, 0.0)
            record.net_vat = figures.get(NET, 0.0)

    def _om_ke_figures(self):
        """{report line code: VAT} of the boxes of the return."""
        self.ensure_one()
        return {line.report_line_id.code: line.tax for line in self.line_ids if line.report_line_id and line.has_tax}

    def _om_ke_carried_forward(self):
        """The credit the return carries forward to the next month (box 26 below zero), as a positive amount."""
        self.ensure_one()
        return max(0.0, -self._om_ke_figures().get(NET, 0.0))

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("VAT3 Return")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_ke.tax_report_ke', raise_if_not_found=False) or self.env['account.report']

    @api.model
    def _om_due_date(self, date_to):
        """The 20th of the month after the period."""
        return date_to + relativedelta(days=1) + relativedelta(day=FILING_DAY)

    def _om_result_line(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda line: line.report_line_id.code == NET)[:1] or super()._om_result_line()

    def _om_previous(self):
        """The return of the month before, of the same company."""
        self.ensure_one()
        if not self.date_from:
            return self.browse()
        return self.search([('company_id', '=', self.company_id.id), ('id', '!=', self.id or 0),
                            ('date_from', '=', self.date_from - relativedelta(months=1))], limit=1)

    def _om_evaluator(self, overrides=None):
        """The credit brought forward (box 19) is the credit carried forward by the return of the month before."""
        evaluator = super()._om_evaluator()
        expression = self._om_report().line_ids.filtered(
            lambda line: line.code == BROUGHT_FORWARD).expression_ids.filtered(lambda e: e.label == 'tax')
        if expression:
            previous = self._om_previous()
            evaluator.cache[expression.id] = previous._om_ke_carried_forward() if previous else 0.0
        evaluator.cache.update(overrides or {})
        return evaluator

    def _om_xlsx_filename(self):
        self.ensure_one()
        return 'VAT3_%s_%s.xlsx' % (self._om_ke_pin_or_id(), self.date_to.strftime('%Y%m'))

    def _om_ke_pin_or_id(self):
        return ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'payment_reference', 'itax_file', 'itax_filename'}

    # ------------------------------------------------------------------
    # Withholding VAT credits and the iTax sheets
    # ------------------------------------------------------------------

    def _om_ke_withholding_credits(self):
        """[{'invoice', 'partner', 'amount'}] of the VAT withheld by the customers in the period (box 20, the tax
        grid "WH Sales" of the Kenyan withholding VAT tax), one per invoice, with its withholding certificate."""
        self.ensure_one()
        report_line = self._om_report().line_ids.filtered(lambda line: line.code == WITHHOLDING_CREDIT)
        credits = {}
        for item, column, value in self._om_box_items(report_line):
            if column != 'tax':
                continue
            move = item.move_id
            invoice = move.tax_cash_basis_origin_move_id or move
            credit = credits.setdefault(invoice, {'invoice': invoice, 'partner': invoice.commercial_partner_id,
                                                  'amount': 0.0})
            credit['amount'] += value
        return [credit for credit in credits.values() if not self.currency_id.is_zero(credit['amount'])]

    def _om_ke_sheet_items(self):
        """{report line code: {move: {'base', 'tax'}}} of the sales and purchase boxes read by the iTax sheets."""
        self.ensure_one()
        evaluator = self._om_evaluator()
        codes = itax_file.BOXES_OF_SHEETS
        found = {}
        for report_line in self._om_report().line_ids.filtered(lambda line: line.code in codes):
            moves = found.setdefault(report_line.code, {})
            for item, column, value in self._om_box_items(report_line, evaluator):
                figures = moves.setdefault(item.move_id, {'base': 0.0, 'tax': 0.0})
                figures[column] = figures.get(column, 0.0) + value
        return found

    def action_export_itax(self):
        """The CSV files of the sections of the VAT3 template of iTax, in one ZIP file."""
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        content = itax_file.build_zip(self)
        filename = 'VAT3_iTax_%s_%s.zip' % (self._om_ke_pin_or_id(), self.date_to.strftime('%Y%m'))
        self.with_context(**{self._om_compute_key: True}).write({
            'itax_file': BinaryBytes(content, filename), 'itax_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/itax_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        _ = self.env._
        company = self.company_id
        checks = super()._om_check_values()

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        for check in checks:
            if check['code'] == 'company_vat':
                check['message'] = self.env._("The KRA PIN of %(company)s is missing.", company=company.name)
        if self.line_ids:
            # withholding VAT credits without the certificate of the customer
            for credit in self._om_ke_withholding_credits():
                invoice = credit['invoice']
                if not invoice.l10n_ke_wh_certificate_number or not invoice.l10n_ke_wh_certificate_date:
                    add('warning', 'wh_certificate', self.env._(
                        "%(move)s: VAT withheld by %(partner)s without the withholding certificate number and date: "
                        "the credit is claimed with the certificate.", move=invoice.name,
                        partner=credit['partner'].name), invoice)
            # the credit brought forward differs from the credit the previous return carried forward
            previous = self._om_previous()
            brought = self.line_ids.filtered(lambda line: line.report_line_id.code == BROUGHT_FORWARD)
            if previous and brought and not self.currency_id.is_zero(
                    brought.tax - previous._om_ke_carried_forward()):
                add('warning', 'brought_forward', self.env._(
                    "The credit brought forward differs from the credit carried forward by %(name)s.",
                    name=previous.name))
            elif not previous and self.search_count([('company_id', '=', company.id),
                                                     ('date_from', '<', self.date_from)], limit=1):
                add('warning', 'previous_missing', self.env._(
                    "There is no return for the month before: the credit brought forward is not known."))
        if self.net_vat > 0 and not self.payment_reference:
            add('info', 'payment', self.env._("No payment registration number yet: the VAT is paid by %(date)s.",
                                     date=self.date_due and fields.Date.to_string(self.date_due)))
        return checks

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        data['labels'].update(vat=self.env._("KRA PIN"), sheet_return=self.env._("VAT3 Return"))
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_ke_vat.action_report_vat_return').report_action(self)


class OmL10nKeVatReturnLine(models.Model):
    _name = 'om.l10n.ke.vat.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Kenya VAT3 Return Box'

    return_id = fields.Many2one('om.l10n.ke.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    base = fields.Monetary(string='Value')
    tax = fields.Monetary(string='VAT')


class OmL10nKeVatAdjustment(models.Model):
    _name = 'om.l10n.ke.vat.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Kenya VAT3 Return Adjustment'

    return_id = fields.Many2one('om.l10n.ke.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.ke.vat.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Monetary(string='Value', help="Added to the value of the box; negative to reduce it.")
    tax = fields.Monetary(string='VAT', help="Added to the VAT of the box; negative to reduce it.")

    @api.model
    def _om_selection_reason(self):
        return REASONS

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nKeVatCheck(models.Model):
    _name = 'om.l10n.ke.vat.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Kenya VAT3 Return Check'

    return_id = fields.Many2one('om.l10n.ke.vat.return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')

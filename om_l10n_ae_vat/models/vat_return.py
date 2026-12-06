from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.om_l10n_gcc.models import gcc
from .account_report_external_value import ADJUSTMENT_REASONS

# box 1 lines of the VAT201 report -> emirate (code of res.country.state)
EMIRATE_BOXES = {'uae_1a': 'AZ', 'uae_1b': 'DU', 'uae_1c': 'SH', 'uae_1d': 'AJ', 'uae_1e': 'UQ', 'uae_1f': 'RK',
                 'uae_1g': 'FU'}
# a full tax invoice is needed above this value (in AED) even for a recipient who is not registered
FULL_INVOICE_LIMIT = 10000.0


class L10nAeVatReturn(models.Model):
    """The VAT 201 return of a company and a tax period, on the tax return frame: the boxes of the VAT201 tax report
    of l10n_ae, its Adjustment column read from the core external values, the UAE checks and the filing after the Tax
    Closing."""
    _name = 'om.l10n.ae.vat.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'UAE VAT 201 Return'

    _om_line_model = 'om.l10n.ae.vat.return.line'
    _om_adjustment_model = 'om.l10n.ae.vat.adjustment'
    _om_check_model = 'om.l10n.ae.vat.check'

    vat = fields.Char(string='TRN', help="Tax Registration Number of the company.")
    date_due = fields.Date(help="The 28th day after the end of the tax period: last day to file and pay.")
    reference = fields.Char(string='FTA Reference', help="Reference number given by EmaraTax when the return is "
                                                         "submitted.")
    refund_request = fields.Boolean(
        string='Refund Requested', tracking=True,
        help="Box 15: the excess recoverable tax of the period is claimed back instead of carried forward.")
    profit_margin_scheme = fields.Boolean(
        string='Profit Margin Scheme Used', tracking=True,
        help="The company applied the profit margin scheme to supplies of the period.")
    line_ids = fields.One2many('om.l10n.ae.vat.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.ae.vat.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.ae.vat.check', 'return_id', string='Checks')
    payable = fields.Monetary(
        string='Payable Tax', compute='_compute_payable', store=True,
        help="Box 14: tax payable for the period (negative when the recoverable tax is higher).")
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    adjustment_count = fields.Integer(compute='_compute_adjustment_count')

    @api.constrains('period_type')
    def _check_period_type(self):
        if any(record.period_type == 'yearly' for record in self):
            raise ValidationError(self.env._("The tax period of the VAT 201 return is monthly or quarterly."))

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_payable(self):
        for record in self:
            record.payable = sum(record.line_ids.filtered(lambda line: line.box == '14').mapped('tax'))

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    def _compute_adjustment_count(self):
        for record in self:
            record.adjustment_count = record.date_from and record.date_to and \
                self.env['account.report.external.value'].search_count(record._om_adjustment_domain()) or 0

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("VAT 201")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_ae.tax_report')

    @api.model
    def _om_close_before_filing(self):
        return True

    def _om_overlap_domain(self):
        # a return of another period length may cover the same months (a change from monthly to quarterly filing):
        # only the same tax period twice is refused
        return [('date_from', '=', self.date_from), ('date_to', '=', self.date_to)]

    def _om_xlsx_filename(self):
        self.ensure_one()
        vat = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'VAT201_%s_%s.xlsx' % (vat, self.date_to.strftime('%Y%m'))

    # ------------------------------------------------------------------
    # Adjustments: core account.report.external.value of the VAT201 report (its Adjustment column)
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

    @api.model
    def _om_tags(self, code, label='base'):
        """Tax tags of a tax_tags expression of the VAT201 report."""
        report = self._om_default_report(self.env.company)
        expressions = report.line_ids.filtered(lambda line: line.code == code).expression_ids.filtered(
            lambda expression: expression.label == label and expression.engine == 'tax_tags')
        Tag = self.env['account.account.tag']
        return Tag.union([Tag._get_tax_tags(expression.formula, report.country_id.id) for expression in expressions])

    def _om_check_values(self):
        # the TRN replaces the checks of the tax number of the frame
        checks = [check for check in super()._om_check_values()
                  if check['code'] not in ('company_vat', 'gcc_company_vat')]
        company = self.company_id
        _ = self.env._

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        problem = gcc.tax_number_problem('ae', company.vat)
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
            if partner.vat and gcc.tax_number_problem('ae', partner.vat):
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

        # excess recoverable tax carried forward for more than five years
        old = self.search([('company_id', '=', company.id), ('state', '=', 'filed'), ('payable', '<', 0),
                           ('refund_request', '=', False), ('id', '!=', self.id),
                           ('date_to', '<', self.date_to - relativedelta(years=5))])
        for record in old:
            add('info', 'old_credit', _(
                "%(name)s: the excess recoverable tax of this period was carried forward more than five years "
                "ago: check whether it can still be claimed.", name=record.name))
        return checks

    # ------------------------------------------------------------------
    # Working papers
    # ------------------------------------------------------------------

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        yes, no = _("Yes"), _("No")
        # the additional reporting of the return, below the boxes
        extra = [('', _("Profit margin scheme used in the period: %(answer)s",
                        answer=yes if self.profit_margin_scheme else no))]
        if self.payable < 0:
            extra.insert(0, ('15', _("Refund of the excess recoverable tax requested: %(answer)s",
                                     answer=yes if self.refund_request else no)))
        data['boxes'] += [{'box': box, 'name': name, 'level': 0, 'section': section, 'manual': False, 'note': '',
                           'base': None, 'tax': None, 'adjustment': None}
                          for box, name, section in [('', _("Additional Reporting"), True)] +
                          [(box, name, False) for box, name in extra]]
        # the adjustments of the Adjustment column: core external values of the period
        reasons = dict(ADJUSTMENT_REASONS)
        for value in self.env['account.report.external.value'].search(self._om_adjustment_domain()):
            column = self._om_column_of(value.target_report_expression_id) or 'adjustment'
            data['adjustments'].append({
                'box': self._om_box(value.target_report_line_id), 'reason': reasons.get(value.om_ae_reason, ''),
                'base': 0.0, 'tax': 0.0, 'adjustment': 0.0, column: value.value,
                'note': '%s (%s)' % (value.name, value.date.strftime('%d/%m/%Y')),
            })
        columns = {**data['labels']['columns'], 'tax': _("VAT Amount")}
        data['labels'].update(columns=columns, tax=columns['tax'], vat=_("TRN"), reference=_("FTA Reference"),
                              sheet_return=_("VAT 201"))
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_ae_vat.action_report_vat_return').report_action(self)


class L10nAeVatReturnLine(models.Model):
    _name = 'om.l10n.ae.vat.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'UAE VAT 201 Return Box'

    return_id = fields.Many2one('om.l10n.ae.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    tax = fields.Monetary(string='VAT Amount')
    adjustment = fields.Monetary(help="Sum of the adjustments of the box (Adjustments button) when the return was "
                                      "computed.")


class L10nAeVatAdjustment(models.Model):
    """An adjustment entered on the return (the frame); the UAE adjustments are the core external values of the
    VAT201 report (Adjustments button), which feed its Adjustment column."""
    _name = 'om.l10n.ae.vat.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'UAE VAT 201 Return Adjustment'

    return_id = fields.Many2one('om.l10n.ae.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.ae.vat.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")

    @api.model
    def _om_selection_reason(self):
        return ADJUSTMENT_REASONS

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class L10nAeVatCheck(models.Model):
    _name = 'om.l10n.ae.vat.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'UAE VAT 201 Return Check'

    return_id = fields.Many2one('om.l10n.ae.vat.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')

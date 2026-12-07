"""The monthly VAT return of Indonesia (SPT Masa PPN) on the tax return frame of om_account_tax_return: the boxes of
the report om_l10n_id_ppn.spt_ppn_report, read from the taxes set to each box (the taxes of the Indonesian chart of
accounts have no tax grids), in whole rupiah, the overpayment brought forward from the previous return (kompensasi)
or asked back (restitusi), the due date (the end of the month after the period: payment and filing) and the
Indonesian checks before the filing in Coretax. The e-Faktur output stays with l10n_id_efaktur_coretax.

UNCONFIRMED (secondary sources, see the README): the due date for payment and filing in Coretax, the numbering of
the boxes of the Coretax form, the crediting of input VAT in a later period."""
import ast
from collections import Counter

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.binary import BinaryBytes

from . import ppn_files
from .account_move import faktur_problem

# the codes of the report lines the return reads
BROUGHT_FORWARD = 'IDPPN_C3'
OVERPAID = 'IDPPN_C5'
PAYABLE = 'IDPPN_C6'
PPNBM = 'IDPPN_C7'
OUTPUT_VAT = 'IDPPN_C1'
INPUT_VAT = 'IDPPN_C2'
REASONS = [
    ('retur', 'Return of goods (Retur) of an earlier period'),
    ('correction', 'Correction of an earlier period (pembetulan)'),
    ('input_late', 'Input VAT of an earlier period'),
    ('bad_debt', 'Bad debt'),
    ('other', 'Other'),
]


class OmL10nIdPpnReturn(models.Model):
    """The SPT Masa PPN of a company and a month, on the tax return frame."""
    _name = 'om.l10n.id.ppn.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Indonesia SPT Masa PPN'

    _om_line_model = 'om.l10n.id.ppn.return.line'
    _om_adjustment_model = 'om.l10n.id.ppn.adjustment'
    _om_check_model = 'om.l10n.id.ppn.check'

    vat = fields.Char(string='NPWP')
    period_type = fields.Selection(default='monthly')
    reference = fields.Char(string='Filing Reference',
                            help="The number of the electronic receipt (BPE) of the return filed in Coretax.")
    payment_reference = fields.Char(string='Billing Code (NTPN)', tracking=True, copy=False,
                                    help="The billing code or the state revenue number (NTPN) of the VAT paid.")
    overpaid_treatment = fields.Selection(
        [('carry', 'Carry Forward (Kompensasi)'), ('refund', 'Ask for a Refund (Restitusi)')],
        string='Overpayment', default='carry', required=True, tracking=True,
        help="What happens to the VAT overpaid in this month: set off in the return of the next month, or asked "
             "back.")
    line_ids = fields.One2many('om.l10n.id.ppn.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.id.ppn.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.id.ppn.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    output_vat = fields.Monetary(string='Output VAT', compute='_compute_figures', store=True,
                                 help="Box C1: the output VAT the company pays, without the VAT the VAT collectors "
                                      "withhold.")
    input_vat = fields.Monetary(string='Input VAT Credited', compute='_compute_figures', store=True)
    vat_payable = fields.Monetary(string='VAT Payable', compute='_compute_figures', store=True)
    vat_overpaid = fields.Monetary(string='VAT Overpaid', compute='_compute_figures', store=True)
    ppnbm_payable = fields.Monetary(string='PPnBM Payable', compute='_compute_figures', store=True)
    retur_file = fields.Binary(string='Retur Faktur Masukan XML', readonly=True, attachment=True, copy=False)
    retur_filename = fields.Char(readonly=True, copy=False)

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type != 'monthly':
                raise ValidationError(self.env._("The SPT Masa PPN is monthly."))
        return super()._check_period()

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_figures(self):
        for record in self:
            figures = record._om_id_figures()
            record.output_vat = figures.get(OUTPUT_VAT, 0.0)
            record.input_vat = figures.get(INPUT_VAT, 0.0)
            record.vat_payable = figures.get(PAYABLE, 0.0)
            record.vat_overpaid = figures.get(OVERPAID, 0.0)
            record.ppnbm_payable = figures.get(PPNBM, 0.0)

    def _om_id_figures(self):
        """{report line code: tax} of the boxes of the return."""
        self.ensure_one()
        return {line.report_line_id.code: line.tax for line in self.line_ids if line.report_line_id and line.has_tax}

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("SPT Masa PPN")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('om_l10n_id_ppn.spt_ppn_report', raise_if_not_found=False) or self.env['account.report']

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

    def _om_brought_forward(self):
        """The overpayment carried forward by the return of the month before (none when it was asked back)."""
        previous = self._om_previous()
        if not previous or previous.overpaid_treatment != 'carry':
            return 0.0
        return previous._om_id_figures().get(OVERPAID, 0.0)

    def _om_evaluator(self, overrides=None):
        """The overpayment brought forward is the one carried forward by the return of the month before."""
        evaluator = super()._om_evaluator()
        expression = self._om_report().line_ids.filtered(
            lambda line: line.code == BROUGHT_FORWARD).expression_ids.filtered(lambda e: e.label == 'tax')
        if expression:
            evaluator.cache[expression.id] = self._om_brought_forward()
        evaluator.cache.update(overrides or {})
        return evaluator

    def _om_books(self):
        """The figures of the books in whole rupiah, as the return is filed."""
        books = super()._om_books()
        return {report_line: {column: float(ppn_files.whole_rupiah(value)) for column, value in values.items()}
                for report_line, values in books.items()}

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
        npwp = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'SPT_Masa_PPN_%s_%s.xlsx' % (npwp, self.date_to.strftime('%Y%m'))

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'payment_reference', 'retur_file', 'retur_filename'}

    # ------------------------------------------------------------------
    # Documents of the period
    # ------------------------------------------------------------------

    def _om_id_mapped_taxes(self):
        return self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', 'parent_of', self.company_id.id), ('om_id_ppn_box', '!=', False)])

    def _om_id_documents(self, boxes, move_types):
        """The posted documents of the period with a base line of a tax set to one of ``boxes``."""
        self.ensure_one()
        return self.env['account.move.line'].search(self._om_period_domain() + [
            ('parent_state', '=', 'posted'), ('display_type', '=', 'product'),
            ('tax_ids.om_id_ppn_box', 'in', boxes), ('move_id.move_type', 'in', move_types),
        ]).move_id

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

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
                check['message'] = _("The NPWP of %(company)s is missing.", company=company.name)
        MoveLine = self.env['account.move.line']
        period = self._om_period_domain()
        mapped = self._om_id_mapped_taxes()
        # sales and purchases with a VAT set to no box of the return
        lines = MoveLine.search(period + [
            ('parent_state', '=', 'posted'), ('display_type', '=', 'product'), ('tax_ids', '!=', False),
            ('journal_id.type', 'in', ('sale', 'purchase')),
        ])
        for move, move_lines in lines.grouped('move_id').items():
            missing = move_lines.tax_ids.filtered(lambda tax: tax not in mapped and not tax.is_withholding_tax)
            if missing:
                add('warning', 'no_box', _("%(move)s: %(taxes)s go to no box of the VAT return (SPT Masa PPN "
                                           "Mapping).", move=move.name, taxes=', '.join(missing.mapped('name'))), move)
        # customer invoices with VAT but no e-Faktur generated for Coretax
        sales = self._om_id_documents(['out_taxable', 'out_stlg', 'out_not_collected', 'out_exempt'],
                                      ['out_invoice'])
        for move in sales.filtered(lambda move: not move.l10n_id_coretax_document):
            add('warning', 'no_efaktur', _("%(move)s: no e-Faktur generated for Coretax yet.", move=move.name), move)
        # VAT collector taxes on an invoice without the transaction code of a VAT collector
        collected = MoveLine.search(period + [
            ('parent_state', '=', 'posted'), ('tax_line_id.om_id_ppn_box', 'in', ('out_by_collector',
                                                                                 'out_stlg_by_collector')),
            ('move_id.l10n_id_kode_transaksi', 'not in', ('02', '03')),
        ]).move_id
        for move in collected:
            add('warning', 'collector_code', _(
                "%(move)s: VAT collected by a VAT collector, but the transaction code is not 02 or 03.",
                move=move.name), move)
        # vendor bills whose input VAT is credited: the tax invoice of the supplier or the import document
        domestic = self._om_id_documents(['in_domestic'], ['in_invoice']).filtered('om_id_ppn_creditable')
        for move in domestic:
            problem = faktur_problem(move.om_id_faktur_number)
            if problem:
                add('error', 'faktur_number', _(
                    "%(move)s: the input VAT is credited but the supplier e-Faktur number is missing or wrong.",
                    move=move.name), move)
        imports = self._om_id_documents(['in_import'], ['in_invoice']).filtered('om_id_ppn_creditable')
        for move in imports.filtered(lambda move: not move.om_id_import_doc_number and not move.om_id_faktur_number):
            add('error', 'import_document', _(
                "%(move)s: the input VAT on the import is credited but the import document (PIB) is missing.",
                move=move.name), move)
        # the same supplier e-Faktur credited twice
        numbers = (domestic | imports).filtered('om_id_faktur_number')
        if numbers:
            others = self.env['account.move'].search([
                ('company_id', 'child_of', company.id), ('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
                ('om_id_faktur_number', 'in', numbers.mapped('om_id_faktur_number'))])
            count = Counter(others.mapped('om_id_faktur_number'))
            for move in numbers.filtered(lambda move: count[move.om_id_faktur_number] > 1):
                add('error', 'faktur_duplicate', _("%(move)s: the supplier e-Faktur %(number)s is on another bill.",
                                                   move=move.name, number=move.om_id_faktur_number), move)
        # supplier refunds: the Retur Faktur Masukan names the returned e-Faktur
        refunds = self._om_id_documents(['in_domestic', 'in_import'], ['in_refund']).filtered('om_id_ppn_creditable')
        for move in refunds.filtered(lambda move: faktur_problem(move.om_id_faktur_number)):
            add('warning', 'retur_number', _(
                "%(move)s: give the number of the returned supplier e-Faktur for the Retur Faktur Masukan.",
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
        # the overpayment brought forward differs from the one the previous return carried forward
        previous = self._om_previous()
        if self.line_ids:
            brought = self.line_ids.filtered(lambda line: line.report_line_id.code == BROUGHT_FORWARD)
            if previous and brought and not self.currency_id.is_zero(brought.tax - self._om_brought_forward()):
                add('warning', 'brought_forward', _(
                    "The overpayment brought forward differs from the one carried forward by %(name)s.",
                    name=previous.name))
            elif not previous and self.search_count([('company_id', '=', company.id),
                                                     ('date_from', '<', self.date_from)], limit=1):
                add('warning', 'previous_missing', _(
                    "There is no return for the month before: the overpayment brought forward is not known."))
        if self.vat_payable and not self.payment_reference:
            add('info', 'payment', _("No billing code or NTPN yet: the VAT is paid by %(date)s.",
                                     date=self.date_due and fields.Date.to_string(self.date_due)))
        return checks

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        data['labels'].update(vat=_("NPWP"), sheet_return=_("SPT Masa PPN"), base=_("Tax Base (DPP)"),
                              tax=_("VAT / PPnBM"))
        data['labels']['columns'].update(base=_("Tax Base (DPP)"), tax=_("VAT / PPnBM"))
        if self.line_ids:
            overpaid = dict(self._fields['overpaid_treatment']._description_selection(self.env))
            notes = [_("Amounts in whole rupiah. VAT paid and the return filed by %(date)s.",
                       date=fields.Date.to_string(self.date_due)),
                     _("Overpayment: %(treatment)s", treatment=overpaid[self.overpaid_treatment])]
            if self.payment_reference:
                notes.append(_("Billing code / NTPN: %(reference)s", reference=self.payment_reference))
            data['boxes'] += [{'box': '', 'name': name, 'level': 0, 'section': section, 'manual': False, 'note': '',
                               'base': None, 'tax': None, 'adjustment': None}
                              for name, section in [(_("Coretax"), True)] + [(text, False) for text in notes]]
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_id_ppn.action_report_ppn_return').report_action(self)

    def _om_id_retur_data(self):
        """The data of the Retur Faktur Masukan XML: the vendor refunds of the month with VAT credited and the
        number of the returned e-Faktur."""
        self.ensure_one()
        company = self.company_id
        chart = self.env['account.chart.template'].with_company(company)
        non_luxury = chart.ref('l10n_id_tax_group_non_luxury_goods', raise_if_not_found=False)
        refunds = self._om_id_documents(['in_domestic', 'in_import'], ['in_refund']).filtered(
            lambda move: move.om_id_ppn_creditable and not faktur_problem(move.om_id_faktur_number))
        goods_code = self.env.ref('l10n_id_efaktur_coretax.product_code_000000_goods', raise_if_not_found=False)
        unit_code = self.env.ref('l10n_id_efaktur_coretax.uom_code_0018', raise_if_not_found=False)
        returns, errors = [], []
        for refund in refunds.sorted(lambda move: (move.invoice_date or move.date, move.id)):
            seller_tin = ''.join(char for char in (refund.commercial_partner_id.vat or '') if char.isdigit())
            if not seller_tin:
                errors.append(self.env._("%(move)s: the supplier has no NPWP.", move=refund.display_name))
                continue
            rows = []
            for line in refund.invoice_line_ids.filtered(lambda line: line.display_type == 'product'):
                vat_taxes = line.tax_ids.filtered(lambda tax: tax.om_id_ppn_box in ('in_domestic', 'in_import'))
                stlg_taxes = line.tax_ids.filtered(lambda tax: tax.om_id_ppn_box == 'in_stlg')
                if not vat_taxes and not stlg_taxes:
                    continue
                base = abs(line.balance)
                other = base * 11 / 12 if non_luxury and non_luxury in vat_taxes.tax_group_id else base
                vat = sum(base * tax.amount / 100 for tax in vat_taxes)
                stlg_rate = sum(stlg_taxes.mapped('amount'))
                gross = line.price_unit * line.quantity
                rows.append({
                    'type': 'B' if line.product_id.type == 'service' else 'A',
                    'name': (line.name or line.product_id.name or '').replace('\n', ' '),
                    'code': line.product_id.l10n_id_product_code.code or (goods_code and goods_code.code) or
                            '000000',
                    'quantity': line.quantity,
                    'unit': line.product_uom_id.l10n_id_uom_code.code or (unit_code and unit_code.code) or '',
                    'unit_price': line.price_unit,
                    'stlg_rate': stlg_rate,
                    'discount': max(gross - line.price_subtotal, 0.0),
                    'tax_base': base,
                    'other_tax_base': other,
                    'other_check': other != base,
                    'vat': vat,
                    'stlg': base * stlg_rate / 100,
                })
            if not rows:
                continue
            returns.append({
                'number': refund.om_id_faktur_number,
                'seller_tin': seller_tin,
                'date': refund.invoice_date or refund.date,
                'tax_base': sum(row['tax_base'] for row in rows),
                'other_tax_base': sum(row['other_tax_base'] for row in rows),
                'vat': sum(row['vat'] for row in rows),
                'stlg': sum(row['stlg'] for row in rows),
                'rows': rows,
            })
        company_tin = ''.join(char for char in (company.vat or '') if char.isdigit())
        return {'tin': company_tin, 'returns': returns}, errors

    def action_export_retur(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        data, errors = self._om_id_retur_data()
        if errors:
            raise UserError(self.env._("The Retur Faktur Masukan cannot be created:\n%(errors)s",
                                       errors='\n'.join(errors)))
        if not data['returns']:
            raise UserError(self.env._("No vendor refund of the period returns a supplier e-Faktur."))
        filename = 'Retur_Faktur_Masukan_%s_%s.xml' % (data['tin'] or self.company_id.id,
                                                       self.date_to.strftime('%Y%m'))
        self.with_context(**{self._om_compute_key: True}).write({
            'retur_file': BinaryBytes(ppn_files.build_retur_xml(data), filename),
            'retur_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/retur_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }


class OmL10nIdPpnReturnLine(models.Model):
    _name = 'om.l10n.id.ppn.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Indonesia SPT Masa PPN Box'

    return_id = fields.Many2one('om.l10n.id.ppn.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    base = fields.Monetary(string='Tax Base (DPP)')
    tax = fields.Monetary(string='VAT / PPnBM')

    @api.depends('report_line_id')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = any(expression.engine == 'domain' for expression in line.report_line_id.expression_ids)


class OmL10nIdPpnAdjustment(models.Model):
    _name = 'om.l10n.id.ppn.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Indonesia SPT Masa PPN Adjustment'

    return_id = fields.Many2one('om.l10n.id.ppn.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.id.ppn.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Monetary(string='Tax Base (DPP)', help="Added to the tax base of the box; negative to reduce it.")
    tax = fields.Monetary(string='VAT / PPnBM', help="Added to the tax of the box; negative to reduce it.")

    @api.model
    def _om_selection_reason(self):
        return REASONS

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nIdPpnCheck(models.Model):
    _name = 'om.l10n.id.ppn.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Indonesia SPT Masa PPN Check'

    return_id = fields.Many2one('om.l10n.id.ppn.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')

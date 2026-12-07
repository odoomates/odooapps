"""The monthly SPT Masa PPh Unifikasi on the tax return frame of om_account_tax_return: the income tax withheld per
article (4(2), 15, 22, 23, 26) read from the bukti potong of the month, the payment by the 15th and the filing by
the 20th of the next month (UNCONFIRMED, secondary sources), the checks of the slips before the upload to Coretax,
and the BPPU and BPNR XML files of the slips."""
from collections import defaultdict

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from .kop import ARTICLES

PAYMENT_DAY = 15
FILING_DAY = 20
TOTAL = 'IDPPH_TOTAL'
XSI = 'http://www.w3.org/2001/XMLSchema-instance'


class OmL10nIdPphReturn(models.Model):
    _name = 'om.l10n.id.pph.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Indonesia SPT Masa PPh Unifikasi'

    _om_line_model = 'om.l10n.id.pph.return.line'
    _om_adjustment_model = 'om.l10n.id.pph.adjustment'
    _om_check_model = 'om.l10n.id.pph.check'

    vat = fields.Char(string='NPWP')
    period_type = fields.Selection(default='monthly')
    date_due = fields.Date(string='Filing Due Date', help="The return is filed by the 20th of the next month.")
    payment_due = fields.Date(string='Payment Due Date', compute='_compute_dates', store=True,
                              help="The tax withheld is paid by the 15th of the next month.")
    reference = fields.Char(string='Filing Reference',
                            help="The number of the electronic receipt (BPE) of the return filed in Coretax.")
    payment_reference = fields.Char(string='Billing Code (NTPN)', tracking=True, copy=False)
    line_ids = fields.One2many('om.l10n.id.pph.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.id.pph.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.id.pph.check', 'return_id', string='Checks')
    bupot_ids = fields.One2many('om.l10n.id.bupot', 'return_id', string='Bukti Potong')
    bupot_count = fields.Integer(compute='_compute_bupot_count')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    tax_payable = fields.Monetary(string='Income Tax to Pay', compute='_compute_figures', store=True)
    bppu_file = fields.Binary(string='BPPU XML', readonly=True, attachment=True, copy=False)
    bppu_filename = fields.Char(readonly=True, copy=False)
    bpnr_file = fields.Binary(string='BPNR XML', readonly=True, attachment=True, copy=False)
    bpnr_filename = fields.Char(readonly=True, copy=False)

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('bupot_ids')
    def _compute_bupot_count(self):
        for record in self:
            record.bupot_count = len(record._om_id_slips())

    @api.depends('date_from', 'period_type')
    def _compute_dates(self):
        super()._compute_dates()
        for record in self:
            record.payment_due = record.date_to + relativedelta(days=1) + relativedelta(day=PAYMENT_DAY) \
                if record.date_to else False

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type != 'monthly':
                raise ValidationError(self.env._("The SPT Masa PPh Unifikasi is monthly."))
        return super()._check_period()

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_figures(self):
        for record in self:
            record.tax_payable = sum(line.tax for line in record.line_ids
                                     if line.report_line_id.code == TOTAL and line.has_tax)

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("SPT Masa PPh")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('om_l10n_id_pph.spt_pph_report', raise_if_not_found=False) or self.env['account.report']

    @api.model
    def _om_due_date(self, date_to):
        """The 20th of the month after the period."""
        return date_to + relativedelta(days=1) + relativedelta(day=FILING_DAY)

    def _om_result_line(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda line: line.report_line_id.code == TOTAL)[:1] or super()._om_result_line()

    def _om_id_slips(self):
        """The bukti potong of the month: filed with this return, else the slips of the month not cancelled."""
        self.ensure_one()
        if self.state == 'filed' and self.bupot_ids:
            return self.bupot_ids
        if not self.date_from:
            return self.env['om.l10n.id.bupot']
        return self.env['om.l10n.id.bupot'].search([
            ('company_id', 'child_of', self.company_id.id), ('state', '!=', 'cancel'),
            ('withholding_date', '>=', self.date_from), ('withholding_date', '<=', self.date_to),
            '|', ('return_id', '=', False), ('return_id', '=', self.id or 0)])

    def _om_evaluator(self, overrides=None):
        """The boxes of the articles are the totals of the bukti potong of the month."""
        evaluator = super()._om_evaluator()
        totals = defaultdict(float)
        for slip in self._om_id_slips():
            totals[('IDPPH_%s' % slip.article.upper(), 'base')] += slip.tax_base
            totals[('IDPPH_%s' % slip.article.upper(), 'tax')] += slip.tax_amount
        for report_line in self._om_report().line_ids:
            for expression in report_line.expression_ids.filtered(lambda e: e.engine == 'external'):
                evaluator.cache[expression.id] = totals.get((report_line.code, expression.label), 0.0)
        evaluator.cache.update(overrides or {})
        return evaluator

    def _om_box_items(self, report_line, evaluator=None):
        """The journal items of the tax withheld on the payments behind the slips of the box."""
        self.ensure_one()
        article = (report_line.code or '').replace('IDPPH_', '').lower()
        slips = self._om_id_slips().filtered(lambda slip: slip.article == article)
        items = slips.payment_id.move_id.line_ids.filtered(lambda item: item.tax_line_id in slips.tax_id)
        return [(item, 'tax', -item.balance) for item in items]

    def _om_xlsx_filename(self):
        self.ensure_one()
        npwp = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'SPT_Masa_PPh_%s_%s.xlsx' % (npwp, self.date_to.strftime('%Y%m'))

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'payment_reference', 'bppu_file', 'bppu_filename', 'bpnr_file',
                                            'bpnr_filename', 'bupot_ids'}

    def action_compute(self):
        """Build the slips of the payments of the month first, then the boxes."""
        for record in self.filtered(lambda record: record.state == 'draft'):
            self.env['om.l10n.id.bupot']._om_generate_from_payments(record.company_id, record.date_from,
                                                                    record.date_to)
        return super().action_compute()

    def action_file(self):
        """The slips of the month go with the filed return. The withholding taxes are not closed by the Tax
        Closing of the VAT: no closing wizard here."""
        super().action_file()
        for record in self.filtered(lambda record: record.state == 'filed'):
            record._om_id_slips().write({'return_id': record.id, 'state': 'reported'})
        return True

    def action_draft(self):
        result = super().action_draft()
        self.bupot_ids.write({'state': 'draft'})
        return result

    def action_open_bupot(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Bukti Potong"),
            'res_model': 'om.l10n.id.bupot',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._om_id_slips().ids)],
            'context': {'default_company_id': self.company_id.id, 'default_withholding_date': self.date_from},
        }

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        _ = self.env._
        company = self.company_id
        checks = [check for check in super()._om_check_values()
                  if check['code'] not in ('no_box', 'refund_origin', 'after_filing', 'draft', 'tax_closing')]

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        for check in checks:
            if check['code'] == 'company_vat':
                check['message'] = _("The NPWP of %(company)s is missing.", company=company.name)
        for slip in self._om_id_slips():
            for issue in slip._om_issues():
                add('error', 'slip', issue, partner=slip.partner_id)
        # vendor payments of the month with PPh not on a slip (no tax object code on the tax)
        lines = self.env['account.payment.withholding.line'].search([
            ('company_id', 'child_of', company.id), ('payment_id.state', 'in', ('paid', 'reconciled')),
            ('payment_id.date', '>=', self.date_from), ('payment_id.date', '<=', self.date_to),
            ('tax_id.type_tax_use', '=', 'purchase'), ('tax_id.om_id_kop_id', '=', False),
        ])
        for line in lines:
            add('warning', 'no_kop', _("%(payment)s: %(tax)s has no tax object code: it is on no bukti potong.",
                                       payment=line.payment_id.name, tax=line.tax_id.name),
                partner=line.payment_id.partner_id)
        if self.tax_payable and not self.payment_reference:
            add('info', 'payment', _("No billing code or NTPN yet: the tax withheld is paid by %(date)s.",
                                     date=self.payment_due and fields.Date.to_string(self.payment_due)))
        return checks

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        data['labels'].update(vat=_("NPWP"), sheet_return=_("SPT Masa PPh"), base=_("Tax Base (DPP)"),
                              tax=_("Income Tax (PPh)"))
        data['labels']['columns'].update(base=_("Tax Base (DPP)"), tax=_("Income Tax (PPh)"))
        articles = dict(ARTICLES)
        data['details'] = [{
            'box': articles.get(slip.article, ''), 'column': 'tax', 'date': slip.withholding_date,
            'move': slip.name, 'ref': slip.document_number or '', 'partner': slip.counterpart_name or '',
            'vat': slip.counterpart_tin or '', 'label': '%s %s' % (slip.kop_id.code, slip.facility),
            'account': '%g%%' % slip.rate, 'value': slip.tax_amount,
        } for slip in self._om_id_slips()]
        if self.line_ids:
            notes = [_("Tax withheld paid by %(payment)s, return filed by %(filing)s.",
                       payment=fields.Date.to_string(self.payment_due), filing=fields.Date.to_string(self.date_due))]
            if self.payment_reference:
                notes.append(_("Billing code / NTPN: %(reference)s", reference=self.payment_reference))
            data['boxes'] += [{'box': '', 'name': name, 'level': 0, 'section': section, 'manual': False, 'note': '',
                               'base': None, 'tax': None, 'adjustment': None}
                              for name, section in [(_("Coretax"), True)] + [(text, False) for text in notes]]
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_id_pph.action_report_pph_return').report_action(self)

    def _om_id_company_tku(self):
        """ID TKU of the company withholding: NPWP + the 6-digit branch number (000000 = head office)."""
        partner = self.company_id.partner_id
        tin = ''.join(char for char in (self.company_id.vat or '') if char.isdigit())
        return tin + partner._l10n_id_efaktur_tku_branch() if tin else ''

    def _om_id_slips_xml(self, kind):
        """The BpuBulk (residents) or BpnrBulk (non-residents) XML of the slips of the month, as bytes."""
        self.ensure_one()
        slips = self._om_id_slips().filtered(lambda slip: slip.kind == kind)
        tags = {'bppu': ('BpuBulk', 'ListOfBpu', 'Bpu'), 'bpnr': ('BpnrBulk', 'ListOfBpnr', 'Bpnr')}[kind]
        root = etree.Element(tags[0], nsmap={'xsi': XSI})
        etree.SubElement(root, 'TIN').text = ''.join(char for char in (self.company_id.vat or '') if char.isdigit())
        items = etree.SubElement(root, tags[1])
        company_tku = self._om_id_company_tku()
        for slip in slips.sorted(lambda slip: (slip.withholding_date, slip.id)):
            node = etree.SubElement(items, tags[2])
            for tag, value in slip._om_coretax_values(company_tku):
                child = etree.SubElement(node, tag)
                if value is None:
                    child.set('{%s}nil' % XSI, 'true')
                else:
                    child.text = value
        return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True, pretty_print=True)

    def action_export_slips(self):
        """The BPPU and BPNR XML files of the slips of the month, for the import in Coretax (e-Bupot Unifikasi)."""
        self.ensure_one()
        slips = self._om_id_slips()
        if not slips:
            raise UserError(self.env._("There is no bukti potong in this month."))
        issues = [issue for slip in slips for issue in slip._om_issues()]
        if issues:
            raise UserError(self.env._("The slips cannot be exported:\n%(issues)s", issues='\n'.join(issues)))
        npwp = ''.join(char for char in (self.company_id.vat or '') if char.isdigit()) or str(self.company_id.id)
        values = {'bppu_file': False, 'bppu_filename': False, 'bpnr_file': False, 'bpnr_filename': False}
        for kind in ('bppu', 'bpnr'):
            if slips.filtered(lambda slip, kind=kind: slip.kind == kind):
                filename = '%s_%s_%s.xml' % (kind.upper(), npwp, self.date_to.strftime('%Y%m'))
                values.update({'%s_file' % kind: BinaryBytes(self._om_id_slips_xml(kind), filename),
                               '%s_filename' % kind: filename})
        self.with_context(**{self._om_compute_key: True}).write(values)
        return True


class OmL10nIdPphReturnLine(models.Model):
    _name = 'om.l10n.id.pph.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Indonesia SPT Masa PPh Box'

    return_id = fields.Many2one('om.l10n.id.pph.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    base = fields.Monetary(string='Tax Base (DPP)')
    tax = fields.Monetary(string='Income Tax (PPh)')

    @api.depends('report_line_id')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = any(expression.engine == 'external' for expression in line.report_line_id.expression_ids)


class OmL10nIdPphAdjustment(models.Model):
    _name = 'om.l10n.id.pph.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Indonesia SPT Masa PPh Adjustment'

    return_id = fields.Many2one('om.l10n.id.pph.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.id.pph.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Monetary(string='Tax Base (DPP)', help="Added to the tax base of the box; negative to reduce it.")
    tax = fields.Monetary(string='Income Tax (PPh)', help="Added to the tax of the box; negative to reduce it.")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nIdPphCheck(models.Model):
    _name = 'om.l10n.id.pph.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Indonesia SPT Masa PPh Check'

    return_id = fields.Many2one('om.l10n.id.pph.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')

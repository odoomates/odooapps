import io
from datetime import date, timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from . import tds_file
from .account_move_line import REASONS
from .tds_section import NEW_ACT_START

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None

QUARTERS = {'Q1': (4, 6), 'Q2': (7, 9), 'Q3': (10, 12), 'Q4': (1, 3)}


class OmL10nInTdsReturn(models.Model):
    _name = 'om.l10n.in.tds.return'
    _description = 'Quarterly TDS / TCS Statement'
    _inherit = ['mail.thread']
    _order = 'date_from desc, form_type'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    form_type = fields.Selection([
        ('26Q', 'TDS on residents (26Q / 140)'),
        ('27Q', 'TDS on non-residents (27Q / 144)'),
        ('27EQ', 'TCS (27EQ / 143)'),
    ], string='Statement', required=True, default='26Q', tracking=True)
    year_start = fields.Integer(
        string='Financial Year', required=True, default=lambda self: self._default_year_start(), tracking=True,
        help="First year of the financial (tax) year, e.g. 2026 for 2026-27.")
    quarter = fields.Selection([(q, q) for q in QUARTERS], required=True, default='Q1', tracking=True)
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    form_number = fields.Char(compute='_compute_dates', store=True, string='Form No.')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Filed')], default='draft', tracking=True)
    filed_earlier = fields.Boolean(
        string='Statement Filed for an Earlier Period',
        help="A regular statement of this form was filed for an earlier period.")
    previous_token = fields.Char(string='Token of the Previous Statement', size=15)
    address_changed = fields.Boolean(string='Deductor Address Changed')
    responsible_address_changed = fields.Boolean(string='Responsible Person Address Changed')
    token_number = fields.Char(string='Token Number of this Statement', tracking=True)
    line_ids = fields.One2many('om.l10n.in.tds.return.line', 'return_id', string='Deductees')
    challan_ids = fields.Many2many('om.l10n.in.tds.challan', compute='_compute_challans', string='Challans')
    line_count = fields.Integer(compute='_compute_totals')
    amount_total = fields.Monetary(string='Amount Paid / Credited', compute='_compute_totals')
    tax_total = fields.Monetary(string='Tax', compute='_compute_totals')
    issues = fields.Text(compute='_compute_issues')
    file_data = fields.Binary(string='Statement File', attachment=True, copy=False, readonly=True)
    file_name = fields.Char(copy=False)
    excel_data = fields.Binary(string='Excel', attachment=True, copy=False, readonly=True)
    excel_name = fields.Char(copy=False)

    _period_uniq = models.Constraint(
        'unique (company_id, form_type, year_start, quarter)',
        'A statement for this form and quarter already exists.',
    )

    @api.model
    def _default_year_start(self):
        today = fields.Date.context_today(self)
        return today.year if today.month >= 4 else today.year - 1

    @api.depends('form_number', 'quarter', 'year_start')
    def _compute_name(self):
        for statement in self:
            statement.name = '%s %s %s-%02d' % (statement.form_number or statement.form_type, statement.quarter,
                                                statement.year_start, (statement.year_start + 1) % 100)

    @api.depends('year_start', 'quarter', 'form_type')
    def _compute_dates(self):
        for statement in self:
            first, last = QUARTERS[statement.quarter or 'Q1']
            year = statement.year_start + (1 if statement.quarter == 'Q4' else 0)
            statement.date_from = date(year, first, 1)
            statement.date_to = (date(year, last + 1, 1) if last < 12 else date(year + 1, 1, 1)) \
                - timedelta(days=1)
            new = statement.date_from >= NEW_ACT_START
            statement.form_number = tds_file.NEW_FORMS[statement.form_type] if new else statement.form_type

    @api.depends('line_ids.challan_id')
    def _compute_challans(self):
        for statement in self:
            statement.challan_ids = statement.line_ids.challan_id

    @api.depends('line_ids.amount_paid', 'line_ids.tax_amount')
    def _compute_totals(self):
        for statement in self:
            statement.line_count = len(statement.line_ids)
            statement.amount_total = sum(statement.line_ids.mapped('amount_paid'))
            statement.tax_total = sum(statement.line_ids.mapped('tax_amount'))

    @api.depends('line_ids', 'line_ids.issue', 'company_id')
    def _compute_issues(self):
        for statement in self:
            issues = statement._check_deductor()
            issues += ['%s: %s' % (line.partner_id.display_name or line.pan, line.issue)
                       for line in statement.line_ids if line.issue]
            statement.issues = '\n'.join(issues) or False

    def _check_deductor(self):
        self.ensure_one()
        company = self.company_id
        issues = []
        if not company.l10n_in_tan:
            issues.append(self.env._("The company has no TAN."))
        if not company.l10n_in_pan_entity_id:
            issues.append(self.env._("The company has no PAN."))
        if not company.om_tds_responsible_id:
            issues.append(self.env._("Set the person responsible for TDS in the settings."))
        elif not company.om_tds_responsible_id.l10n_in_pan_entity_id:
            issues.append(self.env._("The person responsible for TDS has no PAN."))
        if company.state_id.code not in tds_file.STATE_CODES:
            issues.append(self.env._("The company state has no statement code."))
        return issues

    # ------------------------------------------------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------------------------------------------------

    def _row_form(self, section, partner):
        """ Statement a row belongs to: the section's, with payments to non-residents in 27Q. """
        if section.form == '26Q' and partner.country_id and partner.country_id.code != 'IN':
            return '27Q'
        return section.form

    def _source_bill_lines(self, line):
        """ Vendor bill lines a TDS journal item was withheld for (through the reconciliation of the payment). """
        move = line.move_id
        bills = self.env['account.move']
        for term in move.line_ids.filtered(lambda l: l.account_id.account_type in ('liability_payable',
                                                                                     'asset_receivable')):
            bills |= term.matched_debit_ids.debit_move_id.move_id | term.matched_credit_ids.credit_move_id.move_id
        bills = bills.filtered(lambda m: m.is_invoice(include_receipts=True))
        return bills.invoice_line_ids.filtered(lambda l: l.om_tds_tax_id == line.tax_line_id or (
            line.tax_line_id in l.tax_ids))

    def _row_values(self, partner, section, day, base, tax, **extra):
        pan = partner.l10n_in_pan_entity_id
        reported = section._for_date(day, pan.type if pan else False, abs(extra.pop('tax_rate', 0.0)))
        values = {
            'partner_id': partner.id,
            'pan': pan.name if pan and pan.om_pan_status == 'operative' else False,
            'pan_type': pan.type if pan else False,
            'section_id': reported.id,
            'section_code': reported.return_code,
            'date_paid': day,
            'amount_paid': base,
            'tax_amount': tax,
            'rate': round(tax / base * 100.0, 4) if base and tax else 0.0,
            'non_resident': bool(partner.country_id and partner.country_id.code != 'IN'),
        }
        values.update(extra)
        return values

    def _collect_rows(self):
        self.ensure_one()
        MoveLine = self.env['account.move.line']
        kind = 'tcs' if self.form_type == '27EQ' else 'tds'
        rows = []
        items = MoveLine.search(MoveLine._om_tds_deduction_domain(self.company_id, kind) + [
            ('date', '>=', self.date_from), ('date', '<=', self.date_to)], order='date, id')
        for item in items:
            section = item.tax_line_id.om_tds_section_id
            partner = item.partner_id.commercial_partner_id
            if self._row_form(section, partner) != self.form_type:
                continue
            tax = -item.balance
            base = abs(item.tax_base_amount)
            reason = certificate = False
            day = item.date
            if kind == 'tds':
                sources = self._source_bill_lines(item)
                if sources:
                    # paid or credited: the earlier of the bill and the payment
                    day = min(sources.mapped('date') + [item.date])
                    with_reason = sources.filtered('om_tds_reason')[:1]
                    reason = with_reason.om_tds_reason
                    certificate = with_reason.om_tds_certificate_id.name
            rows.append(self._row_values(
                partner, section, day, base, tax, tax_rate=item.tax_line_id.amount, move_line_id=item.id,
                date_deducted=item.date, reason=reason, certificate_number=certificate,
                challan_id=item.om_tds_challan_id.id))
        if kind == 'tds':
            # Amounts with no deduction (threshold, declaration, certificate at 0 %, transporter) are reported too.
            zero = MoveLine.search([
                ('company_id', 'child_of', self.company_id.root_id.id), ('parent_state', '=', 'posted'),
                ('move_id.move_type', '=', 'in_invoice'), ('om_tds_applied', '=', True),
                ('om_tds_amount', '=', 0.0), ('om_tds_reason', '!=', False),
                ('date', '>=', self.date_from), ('date', '<=', self.date_to)], order='date, id')
            for line in zero:
                section = line.om_tds_section_id
                partner = line.move_id.commercial_partner_id
                if not section or self._row_form(section, partner) != self.form_type:
                    continue
                rows.append(self._row_values(
                    partner, section, line.date, line.om_tds_base or abs(line.balance), 0.0,
                    tax_rate=line.om_tds_tax_id.amount, source_line_id=line.id, reason=line.om_tds_reason,
                    certificate_number=line.om_tds_certificate_id.name))
        return rows

    def action_compute(self):
        for statement in self:
            if statement.state == 'done':
                raise UserError(self.env._("A filed statement cannot be computed again."))
            statement.line_ids = [Command.clear()] + [Command.create(values)
                                                      for values in statement._collect_rows()]
        return True

    def action_done(self):
        self.state = 'done'

    def action_draft(self):
        self.state = 'draft'

    # ------------------------------------------------------------------------------------------------------------
    # Exports
    # ------------------------------------------------------------------------------------------------------------

    def _statement_data(self):
        self.ensure_one()
        company = self.company_id
        responsible = company.om_tds_responsible_id
        challans = []
        nil_rows = []
        for challan in self.line_ids.challan_id.sorted(lambda c: (c.date, c.id)):
            rows = self.line_ids.filtered(lambda line: line.challan_id == challan)
            challans.append({
                'nil': False, 'serial': challan.serial, 'bsr': challan.bsr_code, 'date': challan.date,
                'tax': challan.tax_amount, 'surcharge': challan.surcharge_amount, 'cess': challan.cess_amount,
                'interest': challan.interest_amount, 'fee': challan.fee_amount, 'others': challan.other_amount,
                'minor_head': challan.minor_head, 'rows': [line._file_row() for line in rows],
            })
        for line in self.line_ids.filtered(lambda line: not line.challan_id):
            nil_rows.append(line._file_row())
        if nil_rows:
            challans.append({
                'nil': True, 'serial': '', 'bsr': '', 'date': self.date_to, 'tax': 0.0, 'surcharge': 0.0,
                'cess': 0.0, 'interest': 0.0, 'fee': 0.0, 'others': 0.0, 'minor_head': '', 'rows': nil_rows,
            })
        return {
            'form': self.form_type, 'new': self.date_from >= NEW_ACT_START, 'year_start': self.year_start,
            'quarter': self.quarter, 'created': fields.Date.context_today(self), 'sequence': 1,
            'software': 'Odoo Mates TDS', 'tan': company.l10n_in_tan or '',
            'pan': company.l10n_in_pan_entity_id.name or '', 'name': company.name,
            'branch': company.city or 'NA', 'address': [company.street or '', company.street2 or '',
                                                         company.city or '', '', ''],
            'state': tds_file.STATE_CODES.get(company.state_id.code, ''), 'pin': company.zip or '',
            'email': company.email or '', 'phone': company.phone or '', 'mobile': company.phone or '',
            'deductor_type': company.om_tds_deductor_type or 'K', 'gstin': company.vat or '',
            'address_changed': 'Y' if self.address_changed else 'N',
            'resp_name': responsible.name or '', 'resp_designation': company.om_tds_responsible_designation or '',
            'resp_address': [responsible.street or '', responsible.street2 or '', responsible.city or '', '', ''],
            'resp_state': tds_file.STATE_CODES.get(responsible.state_id.code, ''), 'resp_pin': responsible.zip or '',
            'resp_email': responsible.email or '', 'resp_mobile': responsible.phone or '',
            'resp_pan': responsible.l10n_in_pan_entity_id.name or '',
            'resp_address_changed': 'Y' if self.responsible_address_changed else 'N',
            'filed_earlier': self.filed_earlier, 'previous_token': self.previous_token or '',
            'challans': challans,
        }

    def action_export_file(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("Compute the statement first: it has no deductee."))
        text = tds_file.build(self._statement_data())
        self.write({
            'file_data': BinaryBytes(text.encode('ascii'), '%s.txt' % self.name.replace(' ', '_')),
            'file_name': '%s.txt' % self.name.replace(' ', '_'),
        })
        return self._download('file_data', self.file_name)

    def action_export_excel(self):
        self.ensure_one()
        if xlsxwriter is None:
            raise UserError(self.env._("The Python library xlsxwriter is needed for the Excel export."))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        bold = workbook.add_format({'bold': True})
        money = workbook.add_format({'num_format': '#,##0.00'})
        day = workbook.add_format({'num_format': 'dd/mm/yyyy'})
        sheet = workbook.add_worksheet(self.env._("Deductees"))
        headers = [self.env._("Sr. No."), self.env._("Challan Serial"), self.env._("PAN"), self.env._("Name"),
                   self.env._("Section Code"), self.env._("Section"), self.env._("Date Paid / Credited"),
                   self.env._("Amount Paid / Credited"), self.env._("Tax"), self.env._("Date of Deduction"),
                   self.env._("Rate"), self.env._("Reason"), self.env._("Certificate")]
        sheet.write_row(0, 0, headers, bold)
        for row, line in enumerate(self.line_ids, start=1):
            sheet.write(row, 0, row)
            sheet.write(row, 1, line.challan_id.serial or '')
            sheet.write(row, 2, line.pan or 'PANNOTAVBL')
            sheet.write(row, 3, line.partner_id.name or '')
            sheet.write(row, 4, line.section_code or '')
            sheet.write(row, 5, line.section_id.code or '')
            if line.date_paid:
                sheet.write_datetime(row, 6, line.date_paid, day)
            sheet.write_number(row, 7, line.amount_paid, money)
            sheet.write_number(row, 8, line.tax_amount, money)
            if line.date_deducted:
                sheet.write_datetime(row, 9, line.date_deducted, day)
            sheet.write_number(row, 10, line.rate)
            sheet.write(row, 11, line.reason or '')
            sheet.write(row, 12, line.certificate_number or '')
        sheet.set_column(0, 12, 16)
        challan_sheet = workbook.add_worksheet(self.env._("Challans"))
        challan_sheet.write_row(0, 0, [
            self.env._("Serial"), self.env._("BSR Code"), self.env._("Date"), self.env._("Minor Head"),
            self.env._("Tax"), self.env._("Surcharge"), self.env._("Cess"), self.env._("Interest"),
            self.env._("Fee"), self.env._("Others"), self.env._("Total"), self.env._("Allocated in Statement")], bold)
        for row, challan in enumerate(self.challan_ids, start=1):
            challan_sheet.write_row(row, 0, [challan.serial, challan.bsr_code])
            challan_sheet.write_datetime(row, 2, challan.date, day)
            challan_sheet.write(row, 3, challan.minor_head)
            for col, value in enumerate((challan.tax_amount, challan.surcharge_amount, challan.cess_amount,
                                         challan.interest_amount, challan.fee_amount, challan.other_amount,
                                         challan.total_amount), start=4):
                challan_sheet.write_number(row, col, value, money)
            challan_sheet.write_number(row, 11, sum(self.line_ids.filtered(
                lambda line: line.challan_id == challan).mapped('tax_amount')), money)
        challan_sheet.set_column(0, 11, 14)
        if self.issues:
            issue_sheet = workbook.add_worksheet(self.env._("Issues"))
            for row, issue in enumerate(self.issues.splitlines()):
                issue_sheet.write(row, 0, issue)
            issue_sheet.set_column(0, 0, 120)
        workbook.close()
        name = '%s.xlsx' % self.name.replace(' ', '_')
        self.write({'excel_data': BinaryBytes(output.getvalue(), name), 'excel_name': name})
        return self._download('excel_data', name)

    def _download(self, field, name):
        return {
            'type': 'ir.actions.act_url', 'target': 'self',
            'url': '/web/content/%s/%s/%s/%s?download=true' % (self._name, self.id, field, name),
        }


class OmL10nInTdsReturnLine(models.Model):
    _name = 'om.l10n.in.tds.return.line'
    _description = 'Quarterly Statement Deductee Row'
    _order = 'return_id, date_paid, id'

    return_id = fields.Many2one('om.l10n.in.tds.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    move_line_id = fields.Many2one('account.move.line', string='Deduction', readonly=True, index='btree_not_null')
    source_line_id = fields.Many2one('account.move.line', string='Bill Line', readonly=True, index='btree_not_null')
    partner_id = fields.Many2one('res.partner', string='Deductee', readonly=True)
    pan = fields.Char(string='PAN', readonly=True)
    pan_type = fields.Char(readonly=True)
    non_resident = fields.Boolean(readonly=True)
    section_id = fields.Many2one('om.l10n.in.tds.section', string='Section', readonly=True)
    section_code = fields.Char(string='Code', readonly=True)
    date_paid = fields.Date(string='Paid / Credited On', readonly=True)
    date_deducted = fields.Date(string='Deducted On', readonly=True)
    amount_paid = fields.Monetary(string='Amount Paid / Credited', readonly=True)
    tax_amount = fields.Monetary(string='Tax', readonly=True)
    rate = fields.Float(digits=(16, 4), readonly=True)
    reason = fields.Selection(REASONS, string='Reason')
    certificate_number = fields.Char(string='Certificate')
    challan_id = fields.Many2one('om.l10n.in.tds.challan', string='Challan')
    issue = fields.Char(compute='_compute_issue')

    @api.depends('pan', 'section_id', 'section_code', 'challan_id', 'tax_amount', 'reason', 'certificate_number',
                 'amount_paid', 'non_resident', 'return_id.form_type')
    def _compute_issue(self):
        for line in self:
            issues = []
            if not line.pan and line.reason != 'C':
                issues.append(self.env._("no valid PAN"))
            if not line.section_code:
                issues.append(self.env._("no statement code for section %s", line.section_id.code or ''))
            if line.tax_amount > 0.0 and not line.challan_id:
                issues.append(self.env._("not allocated to a challan"))
            if line.tax_amount < 0.0 or line.amount_paid <= 0.0:
                issues.append(self.env._("negative or zero amount: correct it in the statement utility"))
            if line.reason == 'A' and not line.certificate_number:
                issues.append(self.env._("certificate number missing"))
            if line.return_id.form_type == '27Q' and line.section_id.form == '26Q':
                issues.append(self.env._("tax of a section for residents on a non-resident: use the section for "
                                         "non-residents"))
            if line.non_resident and line.return_id.form_type == '27Q':
                issues.append(self.env._("add the nature of remittance and the country code in the statement "
                                         "utility"))
            line.issue = ', '.join(issues) or False

    def _file_row(self):
        self.ensure_one()
        partner = self.partner_id
        return {
            'pan': self.pan or '', 'pan_type': self.pan_type, 'ref': partner.ref or str(partner.id),
            'name': partner.name, 'tax': self.tax_amount, 'amount': self.amount_paid, 'date_paid': self.date_paid,
            'date_deducted': self.date_deducted, 'rate': self.rate, 'reason': self.reason,
            'section_code': self.section_code or '', 'certificate': self.certificate_number or '',
            'non_resident': self.non_resident,
        }

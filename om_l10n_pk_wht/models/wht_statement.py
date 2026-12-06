"""The withholding statement of section 165 of the Income Tax Ordinance, 2001: each quarter, the payments the company
made with the income tax it deducted from them, by payee and payment code, filed in IRIS by the 20th day of the month
after the quarter (also when nothing was deducted)."""
import io

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

FILING_DAY = 20
COLUMNS = ['Registration No', 'Identification No', 'Name', 'Transaction Date', 'Code', 'Amount', 'Exemption Code',
           'Tax Collectible/Deductible']


class OmL10nPkWhtStatement(models.Model):
    _name = 'om.l10n.pk.wht.statement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Pakistan Withholding Statement (Section 165)'
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Quarter', required=True, tracking=True,
                            default=lambda self: self._default_date_from(),
                            help="Any day of the quarter; the quarter ends in March, June, September or December.")
    date_to = fields.Date(compute='_compute_dates', store=True)
    date_due = fields.Date(string='Due Date', compute='_compute_dates', store=True,
                           help="The 20th day of the month after the quarter (section 165(2)).")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True, tracking=True)
    filed_on = fields.Date(tracking=True, copy=False)
    reference = fields.Char(string='Filing Reference', tracking=True, copy=False)
    revised = fields.Boolean(string='Revised Statement',
                             help="A revised statement corrects a filed one, within sixty days of its filing "
                                  "(section 165(2A)).")
    line_ids = fields.One2many('om.l10n.pk.wht.statement.line', 'statement_id', string='Lines', copy=False)
    line_count = fields.Integer(compute='_compute_totals')
    amount_total = fields.Monetary(string='Payments', compute='_compute_totals')
    tax_total = fields.Monetary(string='Tax Deducted', compute='_compute_totals')
    compute_date = fields.Datetime(readonly=True, copy=False)
    warning = fields.Text(compute='_compute_totals')

    @api.model
    def _default_date_from(self):
        today = fields.Date.context_today(self)
        return self._quarter_start(today) - relativedelta(months=3)

    @api.model
    def _quarter_start(self, date):
        return date + relativedelta(day=1, month=(date.month - 1) // 3 * 3 + 1)

    @api.depends('date_from')
    def _compute_dates(self):
        for record in self:
            if record.date_from:
                start = self._quarter_start(record.date_from)
                record.date_to = start + relativedelta(months=3, days=-1)
                record.date_due = start + relativedelta(months=3, day=FILING_DAY)
            else:
                record.date_to = record.date_due = False

    @api.depends('date_from', 'revised')
    def _compute_name(self):
        for record in self:
            if record.date_from:
                start = self._quarter_start(record.date_from)
                record.name = self.env._("Withholding Statement Q%(quarter)s %(year)s%(revised)s",
                                         quarter=(start.month - 1) // 3 + 1, year=start.year,
                                         revised=self.env._(" (revised)") if record.revised else '')
            else:
                record.name = False

    @api.depends('line_ids.amount', 'line_ids.tax_amount')
    def _compute_totals(self):
        for record in self:
            record.line_count = len(record.line_ids)
            record.amount_total = sum(record.line_ids.mapped('amount'))
            record.tax_total = sum(record.line_ids.mapped('tax_amount'))
            problems = []
            missing = record.line_ids.filtered(lambda line: not line.registration_no and not line.identification_no)
            if missing:
                problems.append(self.env._("%(count)s lines have neither NTN nor CNIC: %(names)s",
                                           count=len(missing), names=', '.join(sorted(set(missing.mapped('name'))))))
            no_code = record.line_ids.filtered(lambda line: not line.code)
            if no_code:
                problems.append(self.env._("%(count)s lines have no payment code: set it on the section.",
                                           count=len(no_code)))
            unchecked = record.line_ids.partner_id.filtered(lambda partner: not partner.om_pk_atl_status)
            if unchecked:
                problems.append(self.env._("ATL status not checked: %(names)s",
                                           names=', '.join(sorted(unchecked.mapped('name')))))
            record.warning = '\n'.join(problems) or False

    @api.constrains('date_to', 'company_id', 'revised')
    def _check_unique(self):
        for record in self:
            if not record.revised and self.search_count([
                    ('id', '!=', record.id), ('company_id', '=', record.company_id.id), ('revised', '=', False),
                    ('date_to', '=', record.date_to)]):
                raise ValidationError(self.env._("There is already a withholding statement for this quarter: make "
                                                 "a revised statement to correct it."))

    def _om_withholding_items(self):
        """The journal items of the income tax deducted in the quarter."""
        self.ensure_one()
        return self.env['account.move.line'].search([
            ('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
            ('date', '>=', self._quarter_start(self.date_from)), ('date', '<=', self.date_to),
            ('tax_line_id.om_pk_wht_section_id', '!=', False),
        ], order='date, move_id, id')

    def action_compute(self):
        """Reads the income tax deducted in the quarter from the books; the lines added by hand are kept."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("A filed statement is not computed again."))
            record.line_ids.filtered(lambda line: not line.manual).unlink()
            values = []
            cprs = self.env['om.l10n.pk.wht.cpr'].search([('company_id', '=', record.company_id.id),
                                                          ('month', '>=', self._quarter_start(record.date_from)),
                                                          ('month', '<=', record.date_to)])
            for item in record._om_withholding_items():
                partner = (item.partner_id or item.move_id.partner_id).commercial_partner_id
                section = item.tax_line_id.om_pk_wht_section_id
                exemption = partner._om_pk_wht_exemption(section, item.date, record.company_id) if partner \
                    else self.env['om.l10n.pk.wht.exemption']
                cpr = cprs.filtered(lambda c: c.payment_code == section.payment_code
                                    and (c.month.year, c.month.month) == (item.date.year, item.date.month))[:1]
                values.append({
                    'statement_id': record.id,
                    'move_line_id': item.id,
                    'partner_id': partner.id,
                    'registration_no': partner._om_pk_ntn() if partner else False,
                    'identification_no': partner._om_pk_cnic() if partner else False,
                    'name': partner.name or item.name,
                    'date': item.date,
                    'section_id': section.id,
                    'code': section.payment_code,
                    'amount': abs(item.tax_base_amount),
                    'tax_amount': -item.balance,
                    'exemption_code': exemption.exemption_code,
                    'cpr_id': cpr.id,
                })
            self.env['om.l10n.pk.wht.statement.line'].create(values)
            record.compute_date = fields.Datetime.now()
        return True

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(self.env._("Compute the statement before filing it."))
            record.write({'state': 'filed', 'filed_on': record.filed_on or fields.Date.context_today(self)})
        return True

    def action_draft(self):
        self.write({'state': 'draft', 'filed_on': False})
        return True

    def action_open_items(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Income Tax Deducted"),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._om_withholding_items().ids)],
            'context': {'create': False},
        }

    def _om_rows(self):
        """The rows of the statement in the columns of the withholding statement of IRIS."""
        self.ensure_one()
        return [[line.registration_no or '', line.identification_no or '', line.name or '',
                 line.date.strftime('%d/%m/%Y') if line.date else '', line.code or '', line.amount,
                 line.exemption_code or '', line.tax_amount] for line in self.line_ids]

    def action_export_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Withholding_Tax_Statement')
        bold = workbook.add_format({'bold': True})
        money = workbook.add_format({'num_format': '0.00'})
        sheet.write_row(0, 0, COLUMNS, bold)
        for row, values in enumerate(self._om_rows(), 1):
            for column, value in enumerate(values):
                if column in (5, 7):
                    sheet.write_number(row, column, value, money)
                else:
                    sheet.write_string(row, column, value)
        sheet.set_column(0, 1, 18)
        sheet.set_column(2, 2, 36)
        sheet.set_column(3, 7, 16)
        workbook.close()
        ntn = self.company_id.partner_id._om_pk_ntn() or str(self.company_id.id)
        filename = 'Withholding_Tax_Statement_%s_%s.xlsx' % (ntn, self.date_to.strftime('%Y%m'))
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'raw': output.getvalue(), 'res_model': self._name,
            'res_id': self.id, 'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def action_print_certificates(self):
        self.ensure_one()
        return self.env.ref('om_l10n_pk_wht.action_report_wht_certificate').report_action(self)

    def _om_certificates(self):
        """[(partner, lines)] of the statement, one certificate of deduction per payee."""
        self.ensure_one()
        lines = self.line_ids.filtered('tax_amount')
        return [(partner, lines.filtered(lambda line: line.partner_id == partner))
                for partner in lines.partner_id.sorted('name')]


class OmL10nPkWhtStatementLine(models.Model):
    _name = 'om.l10n.pk.wht.statement.line'
    _description = 'Pakistan Withholding Statement Line'
    _order = 'date, id'

    statement_id = fields.Many2one('om.l10n.pk.wht.statement', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='statement_id.company_id', store=True)
    currency_id = fields.Many2one(related='statement_id.currency_id')
    move_line_id = fields.Many2one('account.move.line', string='Journal Item', readonly=True)
    move_id = fields.Many2one(related='move_line_id.move_id', string='Entry')
    manual = fields.Boolean(compute='_compute_manual', store=True, readonly=False,
                            help="Added by hand (e.g. a payment exempt from withholding): kept on recompute.")
    partner_id = fields.Many2one('res.partner', string='Payee')
    registration_no = fields.Char(string='Registration No', help="The NTN of the payee.")
    identification_no = fields.Char(string='Identification No', help="The CNIC of the payee (individuals).")
    name = fields.Char(string='Name', required=True)
    date = fields.Date(string='Transaction Date', required=True)
    section_id = fields.Many2one('om.l10n.pk.wht.section', string='Section')
    code = fields.Char(string='Code', help="The payment code of the section.")
    amount = fields.Monetary(string='Amount', help="The amount paid, the tax base.")
    exemption_code = fields.Char()
    tax_amount = fields.Monetary(string='Tax Deducted')
    cpr_id = fields.Many2one('om.l10n.pk.wht.cpr', string='CPR')

    @api.depends('move_line_id')
    def _compute_manual(self):
        for line in self:
            line.manual = not line.move_line_id

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        partner = self.partner_id.commercial_partner_id
        if partner:
            self.name = partner.name
            self.registration_no = partner._om_pk_ntn()
            self.identification_no = partner._om_pk_cnic()

    @api.onchange('section_id')
    def _onchange_section_id(self):
        if self.section_id.payment_code:
            self.code = self.section_id.payment_code

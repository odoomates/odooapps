import csv
import io
import math
import re
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .res_partner import CIS_RATES, CIS_STATUSES, VERIFICATION_PATTERN

# 123/AB456: the tax office number and the reference of the employer PAYE scheme
EMPLOYER_REF_PATTERN = re.compile(r'\d{3}/[A-Z0-9]{1,10}')
# 123PA00012345: the Accounts Office reference
ACCOUNTS_OFFICE_PATTERN = re.compile(r'\d{3}P[A-Z]\d{7}[0-9X]')


def tax_month(day):
    """(first day, last day) of the CIS tax month of ``day``: from the 6th of a month to the 5th of the next."""
    start = day.replace(day=6) if day.day >= 6 else day.replace(day=6) - relativedelta(months=1)
    return start, start + relativedelta(months=1, days=-1)


class OmL10nUkCisReturn(models.Model):
    _name = 'om.l10n.uk.cis.return'
    _description = "UK CIS Monthly Return"
    _inherit = ['mail.thread']
    _order = 'date_to desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string="From", required=True, default=lambda self: self._default_month()[0])
    date_to = fields.Date(string="Tax Month Ending", required=True, default=lambda self: self._default_month()[1])
    due_date = fields.Date(compute='_compute_due_date', store=True,
                           help="The return is due on the 19th after the end of the tax month; the deductions are "
                                "paid to HMRC by the 22nd when paid electronically.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True,
                             tracking=True, copy=False)
    line_ids = fields.One2many('om.l10n.uk.cis.return.line', 'return_id', string="Subcontractors", copy=False)
    nil_return = fields.Boolean(compute='_compute_totals', store=True,
                                help="No subcontractor was paid in the tax month: a nil return tells HMRC so.")
    total_gross = fields.Monetary(string="Total Payments", compute='_compute_totals', store=True)
    total_materials = fields.Monetary(string="Total Materials", compute='_compute_totals', store=True)
    total_deduction = fields.Monetary(string="Total Deductions", compute='_compute_totals', store=True)
    compute_date = fields.Datetime(string="Computed On", readonly=True, copy=False)
    declaration_employment = fields.Boolean(
        string="Employment Status Declared", copy=False,
        help="The employment status of each subcontractor on the return was considered and the payments are not "
             "made under contracts of employment.")
    declaration_verification = fields.Boolean(
        string="Verification Declared", copy=False,
        help="Every subcontractor on the return who had to be verified has been verified.")
    declaration_inactivity = fields.Boolean(
        string="No Payments for 6 Months", copy=False,
        help="Nil return only: no payments will be made to subcontractors in the next 6 months.")
    check_message = fields.Text(string="Checks", readonly=True, copy=False)
    check_errors = fields.Boolean(readonly=True, copy=False)
    filing_reference = fields.Char(string="HMRC Submission Reference", copy=False, tracking=True)
    filing_date = fields.Date(string="Filed On", copy=False, readonly=True, tracking=True)

    _unique_month = models.Constraint('unique(company_id, date_to)', "There is already a CIS return for this tax month.")

    @api.model
    def _default_month(self):
        # the last tax month that ended
        return tax_month(fields.Date.context_today(self) - relativedelta(months=1))

    @api.depends('date_to')
    def _compute_name(self):
        for record in self:
            record.name = record.date_to and self.env._(
                "CIS Return %(month)s", month=record.date_to.strftime('%m/%Y')) or False

    @api.depends('date_to')
    def _compute_due_date(self):
        for record in self:
            record.due_date = record.date_to and record.date_to.replace(day=19)

    @api.depends('line_ids.gross', 'line_ids.materials', 'line_ids.deduction')
    def _compute_totals(self):
        for record in self:
            record.total_gross = sum(record.line_ids.mapped('gross'))
            record.total_materials = sum(record.line_ids.mapped('materials'))
            record.total_deduction = sum(record.line_ids.mapped('deduction'))
            record.nil_return = not record.line_ids

    @api.onchange('date_from')
    def _onchange_date_from(self):
        if self.date_from:
            self.date_from, self.date_to = tax_month(self.date_from)

    @api.constrains('date_from', 'date_to')
    def _check_tax_month(self):
        for record in self:
            if (record.date_from, record.date_to) != tax_month(record.date_from):
                raise UserError(self.env._("A CIS return covers one tax month, from the 6th to the 5th of the next "
                                           "month."))

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _payments(self):
        """The posted payments to suppliers of the tax month whose partner is a CIS subcontractor."""
        self.ensure_one()
        payments = self.env['account.payment'].search([
            ('company_id', '=', self.company_id.id),
            ('payment_type', '=', 'outbound'),
            ('partner_type', '=', 'supplier'),
            ('state', 'in', ('paid', 'reconciled')),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ])
        company = self.company_id
        return payments.filtered(lambda payment: payment.partner_id.commercial_partner_id.with_company(company)
                                 .om_cis_status)

    def _payment_split(self, payment):
        """(labour, materials, deduction, unallocated) of a payment in the currency of the company: the labour and
        materials (net of VAT) of the bills it paid, in the share of each bill it paid, and the CIS withheld."""
        cis_taxes = self.company_id._om_cis_taxes()
        deduction = sum(line.amount for line in payment.withholding_line_ids if line.tax_id in cis_taxes)
        if payment.currency_id != self.company_id.currency_id:
            deduction = payment.currency_id._convert(deduction, self.company_id.currency_id, self.company_id,
                                                     payment.date)
        labour = materials = paid = 0.0
        payable = payment.move_id.line_ids.filtered(lambda line: line.account_id.account_type == 'liability_payable')
        for partial in payable.matched_credit_ids:
            bill = partial.credit_move_id.move_id
            if not bill.is_purchase_document(include_receipts=True) or not bill.amount_total_signed:
                continue
            share = min(partial.amount / abs(bill.amount_total_signed), 1.0)
            paid += partial.amount
            for line in bill.invoice_line_ids.filtered(lambda line: line.display_type == 'product'):
                amount = line.balance * share
                if line.product_id.om_cis_labour or line.tax_ids & cis_taxes:
                    labour += amount
                else:
                    materials += amount
        # the part not matched with a bill (an advance) counts as labour until the bill comes
        unallocated = max(abs(payment.amount_company_currency_signed) - paid, 0.0)
        return labour + unallocated, materials, deduction, unallocated

    def action_compute(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Only a draft CIS return can be computed again."))
            totals = defaultdict(lambda: {'labour': 0.0, 'materials': 0.0, 'deduction': 0.0, 'unallocated': 0.0,
                                          'payments': self.env['account.payment']})
            for payment in record._payments():
                labour, materials, deduction, unallocated = record._payment_split(payment)
                values = totals[payment.partner_id.commercial_partner_id]
                values['labour'] += labour
                values['materials'] += materials
                values['deduction'] += deduction
                values['unallocated'] += unallocated
                values['payments'] |= payment
            record.line_ids.unlink()
            company = record.company_id
            record.line_ids = [fields.Command.create({
                'partner_id': partner.id,
                'cis_status': partner.with_company(company).om_cis_status,
                'verification_number': partner.with_company(company).om_cis_verification_number,
                'labour': company.currency_id.round(values['labour']),
                'materials': company.currency_id.round(values['materials']),
                'deduction': company.currency_id.round(values['deduction']),
                'unallocated': company.currency_id.round(values['unallocated']),
                'payment_ids': [fields.Command.set(values['payments'].ids)],
            }) for partner, values in sorted(totals.items(), key=lambda item: item[0].name or '')]
            record.compute_date = fields.Datetime.now()
            record._run_checks()
        return True

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_check_values(self):
        """[(level, message)] of the problems HMRC would reject or a reviewer should see; level 'error' stops the
        filing."""
        self.ensure_one()
        company = self.company_id
        checks = []
        if not EMPLOYER_REF_PATTERN.fullmatch((company.om_cis_employer_ref or '').strip().upper()):
            checks.append(('error', self.env._("The employer reference of the company (123/AB456) is missing or "
                                               "wrong, in the Settings.")))
        if company.om_cis_accounts_office_ref and not ACCOUNTS_OFFICE_PATTERN.fullmatch(
                company.om_cis_accounts_office_ref.strip().upper()):
            checks.append(('warning', self.env._("The Accounts Office reference %s is not 13 characters like "
                                                 "123PA00012345.", company.om_cis_accounts_office_ref)))
        for line in self.line_ids:
            partner = line.partner_id
            if not (partner.additional_identifiers or {}).get('GB_UTR'):
                checks.append(('error', self.env._("%s has no UTR.", partner.display_name)))
            number = (line.verification_number or '').strip().upper()
            if line.cis_status in ('gross', 'net') and not number:
                checks.append(('error', self.env._("%s has no verification number.", partner.display_name)))
            elif number and not VERIFICATION_PATTERN.fullmatch(number):
                checks.append(('error', self.env._("The verification number of %s is wrong.", partner.display_name)))
            expected = line.labour * CIS_RATES.get(line.cis_status, 0) / 100
            if abs(line.deduction - expected) >= 1:
                checks.append(('warning', self.env._(
                    "%(partner)s: %(deduction).2f deducted, %(expected).2f expected at the %(status)s rate on "
                    "%(labour).2f of labour.", partner=partner.display_name, deduction=line.deduction,
                    expected=expected, status=dict(line._fields['cis_status'].selection).get(line.cis_status),
                    labour=line.labour)))
            if line.unallocated:
                checks.append(('warning', self.env._(
                    "%(partner)s: %(amount).2f paid is not matched with a bill: it is counted as labour.",
                    partner=partner.display_name, amount=line.unallocated)))
        previous = self.search([('company_id', '=', company.id), ('date_to', '<', self.date_to)], limit=1)
        if previous and previous.state != 'filed':
            checks.append(('warning', self.env._("The return of the previous tax month (%s) is not filed.",
                                                 previous.name)))
        return checks

    def _run_checks(self):
        for record in self:
            checks = record._om_check_values()
            record.check_errors = any(level == 'error' for level, _message in checks)
            record.check_message = '\n'.join(
                '%s: %s' % (self.env._("Error") if level == 'error' else self.env._("Warning"), message)
                for level, message in checks) or self.env._("No problem found.")

    def action_run_checks(self):
        self._run_checks()
        return True

    # ------------------------------------------------------------------
    # Filing
    # ------------------------------------------------------------------

    def action_file(self):
        """Mark the return as filed on the HMRC online service (manual filing)."""
        for record in self:
            if not record.compute_date:
                raise UserError(self.env._("Compute the return before filing it."))
            record._run_checks()
            if record.check_errors:
                raise UserError(self.env._("Fix the errors of the checks before filing:\n%s", record.check_message))
            if not record.nil_return and not (record.declaration_employment and record.declaration_verification):
                raise UserError(self.env._("Tick the employment status and verification declarations first."))
            record.write({'state': 'filed', 'filing_date': fields.Date.context_today(record)})
        return True

    def action_draft(self):
        self.write({'state': 'draft', 'filing_date': False})
        return True

    # ------------------------------------------------------------------
    # Exports
    # ------------------------------------------------------------------

    def _file_rows(self):
        """The rows of the CIS300 figures: payments and materials in whole pounds, deductions in pounds and
        pence, as HMRC asks for them."""
        self.ensure_one()
        rows = [[self.env._("Subcontractor"), self.env._("UTR"), self.env._("National Insurance Number"),
                 self.env._("Company Number"), self.env._("Verification Number"), self.env._("Status"),
                 self.env._("Total Payments (excl. VAT)"), self.env._("Cost of Materials"),
                 self.env._("Amount Deducted")]]
        status = dict(self.line_ids._fields['cis_status'].selection)
        for line in self.line_ids:
            identifiers = line.partner_id.additional_identifiers or {}
            rows.append([line.partner_id.name, identifiers.get('GB_UTR', ''), identifiers.get('GB_NINO', ''),
                         identifiers.get('GB_CRN', ''), line.verification_number or '',
                         status.get(line.cis_status, ''), line.gross_pounds, line.materials_pounds,
                         '%.2f' % line.deduction])
        return rows

    def action_export_csv(self):
        self.ensure_one()
        buffer = io.StringIO()
        csv.writer(buffer).writerows(self._file_rows())
        name = 'CIS300_%s.csv' % self.date_to.strftime('%Y-%m')
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': buffer.getvalue().encode(), 'mimetype': 'text/csv',
            'res_model': self._name, 'res_id': self.id,
        })
        self.message_post(body=self.env._("CIS300 figures exported."), attachment_ids=attachment.ids)
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def action_print(self):
        return self.env.ref('om_l10n_uk_cis.action_report_cis_return').report_action(self)

    def action_send_statements(self):
        """Email each subcontractor the statement of its payments and deductions of the tax month."""
        self.ensure_one()
        template = self.env.ref('om_l10n_uk_cis.mail_template_cis_statement')
        missing = self.line_ids.filtered(lambda line: not line.partner_id.email)
        for line in self.line_ids - missing:
            template.send_mail(line.id)
        message = self.env._("Payment and deduction statements sent to %s subcontractor(s).",
                             len(self.line_ids - missing))
        if missing:
            message += ' ' + self.env._("No email for: %s.", ', '.join(missing.mapped('partner_id.name')))
        self.message_post(body=message)
        return True


class OmL10nUkCisReturnLine(models.Model):
    _name = 'om.l10n.uk.cis.return.line'
    _description = "UK CIS Return Subcontractor"
    _order = 'return_id, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.uk.cis.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    date_to = fields.Date(related='return_id.date_to')
    partner_id = fields.Many2one('res.partner', string="Subcontractor", required=True)
    cis_status = fields.Selection(CIS_STATUSES, string="Status")
    verification_number = fields.Char()
    labour = fields.Monetary()
    materials = fields.Monetary()
    gross = fields.Monetary(string="Total Payments", compute='_compute_gross', store=True,
                            help="Labour and materials paid in the tax month, without VAT, before the deduction.")
    deduction = fields.Monetary()
    net_paid = fields.Monetary(string="Paid", compute='_compute_gross', store=True)
    unallocated = fields.Monetary(help="Paid but not matched with a bill.")
    gross_pounds = fields.Integer(compute='_compute_pounds')
    materials_pounds = fields.Integer(compute='_compute_pounds')
    payment_ids = fields.Many2many('account.payment', string="Payments")

    @api.depends('labour', 'materials', 'deduction')
    def _compute_gross(self):
        for line in self:
            line.gross = line.labour + line.materials
            line.net_paid = line.gross - line.deduction

    @api.depends('gross', 'materials')
    def _compute_pounds(self):
        for line in self:
            line.gross_pounds = math.floor(line.gross + 1e-6)
            line.materials_pounds = math.floor(line.materials + 1e-6)

    def action_print_statement(self):
        return self.env.ref('om_l10n_uk_cis.action_report_cis_statement').report_action(self)

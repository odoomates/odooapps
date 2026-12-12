"""Monthly withholding tax statement of Qatar: the tax withheld from the payments of a month to non-residents, per
payee and type of payment, prepared for the withholding tax statement filed on the Dhareeba portal, with the
reconciliation of the tax withheld to the balance of the withholding tax payable account.

The tax withheld is paid to the General Tax Authority with the monthly statement before the 16th day of the month
after the month of the payment (Income Tax Law No. 24 of 2018 and its Executive Regulations, as published in the
guides of the tax advisers; the layout of the Dhareeba statement is not public, so the Excel export is a plain
workbook)."""
import io
from collections import defaultdict

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .account_tax import WHT_TYPES

# last day to pay the tax and file the statement: before the 16th day of the next month
DUE_DAY = 15
CHECKS = [
    ('resident', 'Payee in Qatar'),
    ('country', 'Payee country missing'),
    ('tin', 'Payee tax number missing'),
    ('register', 'Statement differs from the register'),
    ('account', 'Payable account differs'),
    ('unpaid', 'Withholding not paid yet'),
]


class OmL10nQaWhtStatement(models.Model):
    _name = 'om.l10n.qa.wht.statement'
    _description = 'Qatar Monthly Withholding Tax Statement'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from)', "There is already a withholding tax statement of this company for this "
                                         "month.")

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Month', required=True, default=lambda self: self._default_date_from(),
                            help="First day of the month of the payments.")
    date_to = fields.Date(string='To', compute='_compute_dates', store=True)
    date_due = fields.Date(string='Due Date', compute='_compute_dates', store=True,
                           help="The statement and the tax withheld are due before the 16th day of the next month.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True,
                             tracking=True)
    reference = fields.Char(string='Dhareeba Reference', tracking=True, copy=False)
    filing_date = fields.Date(tracking=True, copy=False)
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    line_ids = fields.One2many('om.l10n.qa.wht.statement.line', 'statement_id', string='Payees')
    check_ids = fields.One2many('om.l10n.qa.wht.check', 'statement_id', string='Checks')
    check_count = fields.Integer(compute='_compute_check_count')
    base_total = fields.Monetary(string='Gross Amount Paid', compute='_compute_totals', store=True)
    tax_total = fields.Monetary(string='Tax Withheld', compute='_compute_totals', store=True)
    register_total = fields.Monetary(string='Tax Withheld (Register)', readonly=True, copy=False)
    payment_move_id = fields.Many2one(
        'account.move', string='Payment to the GTA', check_company=True, copy=False,
        domain="[('state', '=', 'posted'), ('company_id', 'child_of', company_id)]",
        help="Entry of the payment of the tax withheld to the General Tax Authority, debiting Withholding Tax "
             "Payable.")
    payment_date = fields.Date(related='payment_move_id.date', string='Paid On')
    paid_amount = fields.Monetary(compute='_compute_payment', string='Paid')
    days_late = fields.Integer(compute='_compute_payment')
    # reconciliation to the withholding tax payable account (credit balances positive)
    account_ids = fields.Many2many('account.account', string='Payable Accounts', readonly=True, copy=False)
    rec_opening = fields.Monetary(string='Opening Balance', readonly=True, copy=False)
    rec_withheld = fields.Monetary(string='Withheld in the Month', readonly=True, copy=False)
    rec_other = fields.Monetary(string='Other Credits', readonly=True, copy=False)
    rec_paid = fields.Monetary(string='Debits (Payments to the GTA)', readonly=True, copy=False)
    rec_closing = fields.Monetary(string='Closing Balance', readonly=True, copy=False)
    rec_expected = fields.Monetary(
        string='Tax Withheld Not Paid Yet', readonly=True, copy=False,
        help="Tax of this statement and of the earlier statements not paid by the end of the month.")
    rec_difference = fields.Monetary(
        string='Difference', readonly=True, copy=False,
        help="Closing balance of the payable account minus the tax withheld not paid yet.")

    @api.model
    def _default_date_from(self):
        return fields.Date.context_today(self).replace(day=1) - relativedelta(months=1)

    @api.depends('date_from')
    def _compute_dates(self):
        for record in self:
            if not record.date_from:
                record.date_to = record.date_due = False
                continue
            record.date_to = record.date_from + relativedelta(months=1, days=-1)
            record.date_due = record.date_from + relativedelta(months=1, day=DUE_DAY)

    @api.depends('date_from')
    def _compute_name(self):
        for record in self:
            record.name = self.env._("WHT Statement %(period)s", period=record.date_from.strftime('%m/%Y')) \
                if record.date_from else self.env._("WHT Statement")

    @api.depends('line_ids.base_amount', 'line_ids.tax_amount')
    def _compute_totals(self):
        for record in self:
            record.base_total = sum(record.line_ids.mapped('base_amount'))
            record.tax_total = sum(record.line_ids.mapped('tax_amount'))

    def _compute_check_count(self):
        for record in self:
            record.check_count = len(record.check_ids)

    @api.depends('payment_move_id', 'date_due')
    def _compute_payment(self):
        today = fields.Date.context_today(self)
        for record in self:
            accounts = record._om_payable_accounts()
            record.paid_amount = sum(record.payment_move_id.line_ids.filtered(
                lambda line: line.account_id in accounts).mapped('debit')) if record.payment_move_id else 0.0
            end = record.payment_date or today
            record.days_late = (end - record.date_due).days if record.date_due and end > record.date_due else 0

    @api.constrains('date_from')
    def _check_month(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(self.env._("The month starts on its first day."))

    # ------------------------------------------------------------------
    # Data of the month
    # ------------------------------------------------------------------

    def _om_taxes(self):
        self.ensure_one()
        return self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', 'parent_of', self.company_id.id), ('om_qa_wht_type', '!=', False)])

    def _om_payable_accounts(self):
        """Accounts the Qatari withholding taxes credit."""
        if not self.company_id:
            return self.env['account.account']
        return self._om_taxes().invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == 'tax').account_id

    def _om_withholding_lines(self):
        """Withholding lines of the Qatari withholding taxes on the posted payments of the month."""
        self.ensure_one()
        return self.env['account.payment.withholding.line'].search([
            ('company_id', 'child_of', self.company_id.id), ('om_qa_wht_type', '!=', False),
            ('payment_id.state', 'not in', ('draft', 'canceled')),
            ('payment_id.date', '>=', self.date_from), ('payment_id.date', '<=', self.date_to),
        ]).sorted(lambda line: (line.payment_id.date, line.payment_id.id, line.id))

    def _om_company_amounts(self, line):
        """(gross amount, tax withheld) of a withholding line in the currency of the company."""
        payment = line.payment_id
        currency = payment.currency_id
        company_currency = self.currency_id
        if currency == company_currency:
            return abs(line.base_amount), abs(line.amount)
        tax_items = payment.move_id.line_ids.filtered(
            lambda aml: aml.tax_line_id == line.tax_id and aml.account_id == line.tax_id.invoice_repartition_line_ids
            .filtered(lambda rep: rep.repartition_type == 'tax').account_id[:1])
        tax = abs(sum(tax_items.mapped('balance'))) if tax_items else currency._convert(
            abs(line.amount), company_currency, payment.company_id, payment.date)
        base = currency._convert(abs(line.base_amount), company_currency, payment.company_id, payment.date)
        return base, tax

    def _om_register_rows(self):
        """One row per payment and withholding tax: the transaction-level register of the month."""
        self.ensure_one()
        rows = []
        for line in self._om_withholding_lines():
            payment = line.payment_id
            partner = payment.partner_id.commercial_partner_id
            base, tax = self._om_company_amounts(line)
            rows.append({
                'line': line, 'partner': partner, 'type': line.om_qa_wht_type, 'date': payment.date,
                'payment': payment, 'bills': payment.reconciled_bill_ids, 'base': base, 'tax': tax,
                'rate': abs(line.tax_id.amount),
            })
        return rows

    def _om_balance(self, accounts, domain):
        if not accounts:
            return 0.0, 0.0
        groups = self.env['account.move.line']._read_group(
            [('account_id', 'in', accounts.ids), ('company_id', 'child_of', self.company_id.id),
             ('parent_state', '=', 'posted')] + domain, aggregates=['debit:sum', 'credit:sum'])
        debit, credit = groups[0] if groups else (0.0, 0.0)
        return debit or 0.0, credit or 0.0

    def _om_reconciliation(self):
        """Values of the reconciliation of the tax withheld to the withholding tax payable account."""
        self.ensure_one()
        currency = self.currency_id
        accounts = self._om_payable_accounts()
        taxes = self._om_taxes()
        debit, credit = self._om_balance(accounts, [('date', '<', self.date_from)])
        opening = credit - debit
        month = [('date', '>=', self.date_from), ('date', '<=', self.date_to)]
        debit_month, credit_month = self._om_balance(accounts, month)
        w_debit, w_credit = self._om_balance(accounts, month + [('tax_line_id', 'in', taxes.ids)])
        withheld = w_credit - w_debit
        other = credit_month - w_credit
        paid = debit_month - w_debit
        closing = opening + withheld + other - paid
        earlier = self.search([
            ('company_id', '=', self.company_id.id), ('date_from', '<', self.date_from),
            '|', ('payment_move_id', '=', False), ('payment_move_id.date', '>', self.date_to)])
        expected = self.tax_total + sum(earlier.mapped('tax_total'))
        return {
            'account_ids': [fields.Command.set(accounts.ids)],
            'rec_opening': currency.round(opening), 'rec_withheld': currency.round(withheld),
            'rec_other': currency.round(other), 'rec_paid': currency.round(paid),
            'rec_closing': currency.round(closing), 'rec_expected': currency.round(expected),
            'rec_difference': currency.round(closing - expected),
        }

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def action_compute(self):
        Line = self.env['om.l10n.qa.wht.statement.line'].with_context(om_qa_wht_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the statement to draft to compute it again."))
            currency = record.currency_id
            empty = self.env['account.payment.withholding.line']
            groups = defaultdict(lambda: {'base': 0.0, 'tax': 0.0, 'lines': empty})
            rows = record._om_register_rows()
            for row in rows:
                group = groups[(row['partner'].id, row['type'])]
                group['base'] += row['base']
                group['tax'] += row['tax']
                group['lines'] |= row['line']
            existing = {(line.partner_id.id, line.wht_type): line for line in record.line_ids}
            for (partner_id, wht_type), group in groups.items():
                base, tax = currency.round(group['base']), currency.round(group['tax'])
                vals = {'computed_base': base, 'computed_tax': tax,
                        'withholding_line_ids': [fields.Command.set(group['lines'].ids)]}
                line = existing.pop((partner_id, wht_type), None)
                if line:
                    if not line.is_manual:
                        vals.update(base_amount=base, tax_amount=tax)
                    line.with_context(om_qa_wht_compute=True).write(vals)
                else:
                    Line.create({'statement_id': record.id, 'partner_id': partner_id, 'wht_type': wht_type,
                                 'base_amount': base, 'tax_amount': tax, **vals})
            for line in existing.values():
                if line.is_manual:
                    line.with_context(om_qa_wht_compute=True).write(
                        {'computed_base': 0.0, 'computed_tax': 0.0,
                         'withholding_line_ids': [fields.Command.clear()]})
                else:
                    line.with_context(om_qa_wht_compute=True).unlink()
            record.with_context(om_qa_wht_compute=True).write({
                'compute_date': fields.Datetime.now(),
                'register_total': currency.round(sum(row['tax'] for row in rows)),
            })
            record.with_context(om_qa_wht_compute=True).write(record._om_reconciliation())
            record.action_run_checks()
        return True

    def _om_check_values(self):
        """[(check, severity, partner, move, message)]"""
        self.ensure_one()
        found = []
        for partner in self.line_ids.partner_id:
            if partner.country_id.code == 'QA':
                found.append(('resident', 'warning', partner, False, self.env._(
                    "%(partner)s is in Qatar: the withholding tax applies to payments to non-residents without a "
                    "permanent establishment in Qatar.", partner=partner.name)))
            if not partner.country_id:
                found.append(('country', 'error', partner, False, self.env._(
                    "%(partner)s has no country.", partner=partner.name)))
            if not partner.vat:
                found.append(('tin', 'info', partner, False, self.env._(
                    "%(partner)s has no tax number in its own country (Tax ID).", partner=partner.name)))
        if self.currency_id.compare_amounts(self.tax_total, self.register_total):
            found.append(('register', 'warning', False, False, self.env._(
                "The tax of the statement (%(statement)s) differs from the tax withheld in the register "
                "(%(register)s): lines were changed by hand.",
                statement=self._om_format(self.tax_total), register=self._om_format(self.register_total))))
        if self.currency_id.compare_amounts(self.rec_withheld, self.register_total):
            found.append(('account', 'warning', False, False, self.env._(
                "The withholding taxes credited %(books)s to the payable account in the month, the register shows "
                "%(register)s.", books=self._om_format(self.rec_withheld),
                register=self._om_format(self.register_total))))
        if not self.currency_id.is_zero(self.rec_difference):
            found.append(('account', 'warning', False, False, self.env._(
                "The balance of the withholding tax payable account (%(balance)s) differs from the tax withheld "
                "not paid yet (%(expected)s) by %(difference)s.", balance=self._om_format(self.rec_closing),
                expected=self._om_format(self.rec_expected), difference=self._om_format(self.rec_difference))))
        taxes = self._om_taxes()
        unpaid = self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id), ('state', '=', 'posted'),
            ('move_type', '=', 'in_invoice'), ('date', '<=', self.date_to),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('invoice_line_ids.tax_ids', 'in', taxes.ids),
        ])
        for move in unpaid:
            found.append(('unpaid', 'info', move.commercial_partner_id, move, self.env._(
                "Withholding tax on a bill not paid yet: it is withheld in the month of the payment.")))
        return found

    def _om_format(self, amount):
        return '%s %s' % (self.currency_id.name, f'{amount:,.2f}')

    def action_run_checks(self):
        for record in self:
            record.check_ids.unlink()
            self.env['om.l10n.qa.wht.check'].create([{
                'statement_id': record.id, 'check': check, 'severity': severity,
                'partner_id': partner.id if partner else False, 'move_id': move.id if move else False,
                'message': message,
            } for check, severity, partner, move, message in record._om_check_values()])
        return True

    # ------------------------------------------------------------------
    # Export, states
    # ------------------------------------------------------------------

    def _om_xlsx(self):
        """Plain workbook: the statement per payee and type, the register, the reconciliation."""
        self.ensure_one()
        types = dict(self.env['om.l10n.qa.wht.statement.line']._fields['wht_type']._description_selection(self.env))
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        bold = book.add_format({'bold': True})
        money = book.add_format({'num_format': '#,##0.00'})
        day = book.add_format({'num_format': 'dd/mm/yyyy'})

        sheet = book.add_worksheet(self.env._("Statement"))
        sheet.write_row(0, 0, [self.company_id.name, self.name], bold)
        headers = [self.env._("Payee"), self.env._("Country"), self.env._("Tax ID"), self.env._("Type of Payment"),
                   self.env._("Gross Amount"), self.env._("Rate (%)"), self.env._("Tax Withheld")]
        sheet.write_row(2, 0, headers, bold)
        row = 3
        for line in self.line_ids:
            sheet.write_row(row, 0, [line.partner_id.name, line.partner_id.country_id.name or '',
                                     line.partner_id.vat or '', types.get(line.wht_type, '')])
            sheet.write_number(row, 4, line.base_amount, money)
            sheet.write_number(row, 5, line.rate)
            sheet.write_number(row, 6, line.tax_amount, money)
            row += 1
        sheet.write(row, 0, self.env._("Total"), bold)
        sheet.write_number(row, 4, self.base_total, money)
        sheet.write_number(row, 6, self.tax_total, money)
        sheet.set_column(0, 3, 28)
        sheet.set_column(4, 6, 16)

        sheet = book.add_worksheet(self.env._("Register"))
        headers = [self.env._("Date of Payment"), self.env._("Payment"), self.env._("Payee"), self.env._("Country"),
                   self.env._("Tax ID"), self.env._("Type of Payment"), self.env._("Bills"),
                   self.env._("Gross Amount"), self.env._("Rate (%)"), self.env._("Tax Withheld")]
        sheet.write_row(0, 0, headers, bold)
        for index, item in enumerate(self._om_register_rows(), start=1):
            sheet.write_datetime(index, 0, fields.Datetime.to_datetime(item['date']), day)
            sheet.write_row(index, 1, [
                item['payment'].name or '', item['partner'].name or '', item['partner'].country_id.name or '',
                item['partner'].vat or '', types.get(item['type'], ''),
                ', '.join(bill.ref or bill.name for bill in item['bills'])])
            sheet.write_number(index, 7, item['base'], money)
            sheet.write_number(index, 8, item['rate'])
            sheet.write_number(index, 9, item['tax'], money)
        sheet.set_column(0, 6, 22)
        sheet.set_column(7, 9, 16)

        sheet = book.add_worksheet(self.env._("Reconciliation"))
        sheet.write_row(0, 0, [self.env._("Withholding Tax Payable"),
                               ', '.join(self.account_ids.mapped('display_name'))], bold)
        values = [
            (self.env._("Opening Balance"), self.rec_opening),
            (self.env._("Withheld in the Month"), self.rec_withheld),
            (self.env._("Other Credits"), self.rec_other),
            (self.env._("Debits (Payments to the GTA)"), -self.rec_paid),
            (self.env._("Closing Balance"), self.rec_closing),
            (self.env._("Tax Withheld Not Paid Yet"), self.rec_expected),
            (self.env._("Difference"), self.rec_difference),
        ]
        for index, (label, amount) in enumerate(values, start=2):
            sheet.write(index, 0, label)
            sheet.write_number(index, 1, amount, money)
        sheet.set_column(0, 0, 36)
        sheet.set_column(1, 1, 18)
        book.close()
        return output.getvalue()

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the statement first."))
        filename = 'WHT_%s_%s.xlsx' % (
            ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or self.company_id.id,
            self.date_from.strftime('%Y%m'))
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'raw': self._om_xlsx(), 'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def action_open_register(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_qa_wht.action_wht_register')
        action['domain'] = [('id', 'in', self._om_withholding_lines().ids)]
        action['context'] = {'create': False}
        return action

    def action_open_checks(self):
        self.ensure_one()
        domain = [('statement_id', '=', self.id)]
        return {'type': 'ir.actions.act_window', 'res_model': 'om.l10n.qa.wht.check', 'view_mode': 'list',
                'domain': domain, 'name': self.env._("Withholding Tax Checks")}

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(self.env._("Compute the statement before marking it as filed."))
            if not record.reference or not record.filing_date:
                raise UserError(self.env._("Give the Dhareeba reference and the filing date of the statement "
                                           "first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        if not self.env.context.get('om_qa_wht_compute'):
            free = {'state', 'reference', 'filing_date', 'payment_move_id', 'message_main_attachment_id'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(self.env._("A filed statement cannot be changed: reset it to draft first."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_filed(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed statement cannot be deleted: reset it to draft first."))


class OmL10nQaWhtStatementLine(models.Model):
    _name = 'om.l10n.qa.wht.statement.line'
    _description = 'Qatar Monthly Withholding Tax Statement Line'
    _order = 'statement_id, wht_type, partner_id, id'
    _check_company_auto = True

    statement_id = fields.Many2one('om.l10n.qa.wht.statement', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='statement_id.company_id', store=True)
    currency_id = fields.Many2one(related='statement_id.currency_id')
    state = fields.Selection(related='statement_id.state')
    partner_id = fields.Many2one('res.partner', string='Payee', required=True)
    country_id = fields.Many2one(related='partner_id.country_id', string='Country')
    vat = fields.Char(related='partner_id.vat', string='Tax ID')
    wht_type = fields.Selection(WHT_TYPES, string='Type of Payment', required=True)
    base_amount = fields.Monetary(string='Gross Amount')
    tax_amount = fields.Monetary(string='Tax Withheld')
    rate = fields.Float(string='Rate (%)', compute='_compute_rate', digits=(16, 2))
    computed_base = fields.Monetary(string='Gross Amount (Books)', readonly=True)
    computed_tax = fields.Monetary(string='Tax Withheld (Books)', readonly=True)
    withholding_line_ids = fields.Many2many(
        'account.payment.withholding.line', 'om_l10n_qa_wht_statement_line_withholding_rel', 'statement_line_id',
        'withholding_line_id', string='Withholdings', readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the figures are kept when the statement is computed again.")
    note = fields.Char()

    @api.depends('base_amount', 'tax_amount')
    def _compute_rate(self):
        for line in self:
            line.rate = 100.0 * line.tax_amount / line.base_amount if line.base_amount else 0.0

    def _om_check_editable(self):
        if not self.env.context.get('om_qa_wht_compute') and any(line.state == 'filed' for line in self):
            raise UserError(self.env._("A filed statement cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_qa_wht_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_qa_wht_compute') and {'base_amount', 'tax_amount'}.intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_books(self):
        for line in self:
            line._om_check_editable()
            line.with_context(om_qa_wht_compute=True).write(
                {'base_amount': line.computed_base, 'tax_amount': line.computed_tax, 'is_manual': False})
        return True


class OmL10nQaWhtCheck(models.Model):
    _name = 'om.l10n.qa.wht.check'
    _description = 'Qatar Withholding Tax Check'
    _order = 'severity_order, check, id'
    _check_company_auto = True

    statement_id = fields.Many2one('om.l10n.qa.wht.statement', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='statement_id.company_id', store=True)
    check = fields.Selection(CHECKS, required=True)
    severity = fields.Selection([('error', 'To Fix'), ('warning', 'Warning'), ('info', 'Information')],
                                required=True, default='warning')
    severity_order = fields.Integer(compute='_compute_severity_order', store=True)
    partner_id = fields.Many2one('res.partner', string='Payee')
    move_id = fields.Many2one('account.move', string='Document')
    message = fields.Char(required=True)

    @api.depends('severity')
    def _compute_severity_order(self):
        order = {'error': 1, 'warning': 2, 'info': 3}
        for check in self:
            check.severity_order = order.get(check.severity, 9)

    def action_open(self):
        self.ensure_one()
        if self.move_id:
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'form',
                    'res_id': self.move_id.id}
        if self.partner_id:
            return {'type': 'ir.actions.act_window', 'res_model': 'res.partner', 'view_mode': 'form',
                    'res_id': self.partner_id.id}
        return self.statement_id.action_open_register()

import math

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .wht_common import CATEGORIES

# delay fine: 1 % of the tax not paid for each 30 days (or part) of delay (Income Tax Law art. 68, ZATCA WHT guideline)
FINE_RATE = 1.0
FINE_DAYS = 30
CHECKS = [
    ('resident', 'Saudi payee'),
    ('country', 'Payee country missing'),
    ('tin', 'Payee tax number missing'),
    ('category', 'Same product in two categories'),
    ('unpaid', 'Withholding not paid yet'),
    ('certificate', 'Treaty certificate expired at payment'),
]


class SaWhtReturn(models.Model):
    _name = 'om.l10n.sa.wht.return'
    _description = 'Saudi Monthly WHT Return'
    _inherit = ['mail.thread', 'om.l10n.sa.wht.mixin']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from)', "There is already a WHT return of this company for this month.")

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Month', required=True, default=lambda self: self._default_date_from(),
                            help="First day of the month of the payments.")
    date_to = fields.Date(string='To', compute='_compute_dates', store=True)
    date_due = fields.Date(string='Due Date', compute='_compute_dates', store=True,
                           help="The return and the tax are due within the first 10 days of the next month.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True,
                             tracking=True)
    zatca_reference = fields.Char(string='ZATCA Reference', tracking=True, copy=False)
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    line_ids = fields.One2many('om.l10n.sa.wht.return.line', 'return_id', string='Payees')
    check_ids = fields.One2many('om.l10n.sa.wht.check', 'return_id', string='Checks')
    check_count = fields.Integer(compute='_compute_check_count')
    certificate_ids = fields.One2many('om.l10n.sa.wht.certificate', 'return_id', string='Certificates')
    certificate_count = fields.Integer(compute='_compute_certificate_count')
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    base_total = fields.Monetary(string='Amount Paid', compute='_compute_totals', store=True)
    tax_total = fields.Monetary(string='Tax Withheld', compute='_compute_totals', store=True)
    payment_move_id = fields.Many2one(
        'account.move', string='Payment to ZATCA', check_company=True, copy=False,
        domain="[('state', '=', 'posted'), ('company_id', 'child_of', company_id)]",
        help="Entry of the payment of the tax to ZATCA (SADAD), debiting the withholding tax payable.")
    payment_date = fields.Date(related='payment_move_id.date', string='Paid On')
    paid_amount = fields.Monetary(compute='_compute_payment', string='Paid')
    days_late = fields.Integer(compute='_compute_payment')
    fine_estimate = fields.Monetary(
        string='Late Payment Fine (Estimate)', compute='_compute_payment',
        help="1 % of the tax not paid on the due date for each 30 days of delay, up to the payment date (or today). "
             "For information: ZATCA computes the fine.")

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
            record.date_due = record.date_from + relativedelta(months=1, day=10)

    @api.depends('date_from')
    def _compute_name(self):
        for record in self:
            record.name = _("WHT Return %(period)s", period=record.date_from.strftime('%b %Y')) \
                if record.date_from else _("WHT Return")

    @api.depends('line_ids.base_amount', 'line_ids.tax_amount')
    def _compute_totals(self):
        for record in self:
            record.base_total = sum(record.line_ids.mapped('base_amount'))
            record.tax_total = sum(record.line_ids.mapped('tax_amount'))

    def _compute_check_count(self):
        for record in self:
            record.check_count = len(record.check_ids)

    def _compute_certificate_count(self):
        for record in self:
            record.certificate_count = len(record.certificate_ids)

    def _om_payable_accounts(self):
        """Accounts of the withholding tax payable: the accounts of the tax lines of the withholding grids."""
        taxes = self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', 'parent_of', self.company_id.id), ('country_id.code', '=', 'SA')])
        taxes = taxes.filtered(lambda tax: tax._om_sa_wht_category())
        return taxes.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == 'tax'
            and (line.factor_percent < 0 or line.tax_id.is_withholding_tax)).account_id

    @api.depends('payment_move_id', 'tax_total', 'date_due')
    def _compute_payment(self):
        today = fields.Date.context_today(self)
        for record in self:
            paid = 0.0
            if record.payment_move_id:
                accounts = record._om_payable_accounts()
                paid = sum(record.payment_move_id.line_ids.filtered(
                    lambda line: line.account_id in accounts).mapped('debit'))
            record.paid_amount = paid
            end = record.payment_date or today
            late = (end - record.date_due).days if record.date_due and end > record.date_due else 0
            record.days_late = late
            unpaid = record.tax_total if not record.payment_date or late else 0.0
            record.fine_estimate = record.currency_id.round(
                unpaid * FINE_RATE / 100.0 * math.ceil(late / FINE_DAYS)) if late and unpaid > 0 else 0.0

    @api.constrains('date_from')
    def _check_month(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(_("The month starts on its first day."))

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def action_compute(self):
        Line = self.env['om.l10n.sa.wht.return.line'].with_context(om_sa_wht_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the return to draft to compute it again."))
            groups = record._om_wht_group(
                record._om_wht_items(record.company_id, record.date_from, record.date_to), record.currency_id)
            existing = {(line.partner_id.id, line.category): line for line in record.line_ids}
            for key, group in groups.items():
                vals = {'computed_base': group['base'], 'computed_tax': group['tax'],
                        'move_line_ids': [fields.Command.set(group['lines'].ids)], 'payment_date': group['date']}
                line = existing.pop(key, None)
                if line:
                    if not line.is_manual:
                        vals.update(base_amount=group['base'], tax_amount=group['tax'])
                    line.with_context(om_sa_wht_compute=True).write(vals)
                else:
                    Line.create({'return_id': record.id, 'partner_id': group['partner'].id,
                                 'category': group['category'], 'base_amount': group['base'],
                                 'tax_amount': group['tax'], **vals})
            for line in existing.values():
                if line.is_manual:
                    line.with_context(om_sa_wht_compute=True).write(
                        {'computed_base': 0.0, 'computed_tax': 0.0, 'move_line_ids': [fields.Command.clear()]})
                else:
                    line.with_context(om_sa_wht_compute=True).unlink()
            record.with_context(om_sa_wht_compute=True).compute_date = fields.Datetime.now()
            record.action_run_checks()
        return True

    def _om_check_values(self):
        """[(check, severity, partner, move, message)]"""
        self.ensure_one()
        found = []
        for line in self.line_ids:
            partner = line.partner_id
            if partner.country_id.code == 'SA':
                found.append(('resident', 'error', partner, False, _(
                    "%(partner)s is in Saudi Arabia: withholding tax applies to payments to non-residents.",
                    partner=partner.name)))
            if not partner.country_id:
                found.append(('country', 'error', partner, False, _(
                    "%(partner)s has no country.", partner=partner.name)))
            if not partner.vat and not partner._get_additional_identifier('SA_TIN'):
                found.append(('tin', 'warning', partner, False, _(
                    "%(partner)s has no tax number (foreign TIN in the tax ID, or a Saudi TIN).",
                    partner=partner.name)))
            for move in line.move_line_ids.move_id:
                if partner.om_sa_wht_certificate_number and partner.om_sa_wht_certificate_date_to \
                        and move.date > partner.om_sa_wht_certificate_date_to:
                    found.append(('certificate', 'warning', partner, move, _(
                        "Paid after the end of the tax residency certificate of %(partner)s: the treaty rate may "
                        "not apply.", partner=partner.name)))
        # the same product withheld under two categories in the month
        products = {}
        for line in self.line_ids:
            for move_line in line.move_line_ids:
                for source in self._om_source_lines(move_line):
                    if source.product_id:
                        products.setdefault(source.product_id, set()).add(line.category)
        names = dict(CATEGORIES)
        for product, categories in products.items():
            if len(categories) > 1:
                found.append(('category', 'warning', False, False, _(
                    "%(product)s is withheld as %(categories)s: check the category of the tax.",
                    product=product.display_name, categories=', '.join(names[c] for c in sorted(categories)))))
        # grossed up taxes on bills of the month not paid yet: due when paid, not in this return
        unpaid = self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id), ('state', '=', 'posted'),
            ('move_type', 'in', ('in_invoice', 'in_refund')), ('date', '<=', self.date_to),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('invoice_line_ids.tax_ids.country_id.code', '=', 'SA'),
        ]).filtered(lambda move: any(tax._om_sa_wht_category() for tax in move.invoice_line_ids.tax_ids))
        for move in unpaid:
            found.append(('unpaid', 'info', move.commercial_partner_id, move, _(
                "Withholding tax on a bill not paid yet: it is due in the month of the payment.")))
        return found

    def _om_source_lines(self, move_line):
        """Bill lines behind a withholding journal item (cash basis entry or payment)."""
        move = move_line.move_id
        bills = move.tax_cash_basis_origin_move_id
        if not bills and move.origin_payment_id:
            bills = move.origin_payment_id.reconciled_bill_ids
        return bills.invoice_line_ids

    def action_run_checks(self):
        for record in self:
            record.with_context(om_sa_wht_compute=True).check_ids.unlink()
            self.env['om.l10n.sa.wht.check'].create([{
                'return_id': record.id, 'check': check, 'severity': severity,
                'partner_id': partner.id if partner else False, 'move_id': move.id if move else False,
                'message': message,
            } for check, severity, partner, move, message in record._om_check_values()])
        return True

    # ------------------------------------------------------------------
    # Certificates and states
    # ------------------------------------------------------------------

    def action_create_certificates(self, per_payment=False):
        Certificate = self.env['om.l10n.sa.wht.certificate']
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the return first."))
            done = {(cert.partner_id.id, cert.payment_move_id.id) for cert in record.certificate_ids}
            groups = {}
            for line in record.line_ids.filtered(lambda line: line.tax_amount):
                moves = line.move_line_ids.move_id if per_payment else [False]
                for move in moves:
                    lines = line.move_line_ids.filtered(lambda aml: aml.move_id == move) if move else line.move_line_ids
                    groups.setdefault((line.partner_id.id, move.id if move else False), []).append((line, lines))
            for (partner_id, move_id), parts in groups.items():
                if (partner_id, move_id) in done:
                    continue
                values = []
                for line, lines in parts:
                    if move_id:
                        items = [item for item in record._om_wht_items(record.company_id, record.date_from,
                                                                        record.date_to)
                                 if item['line'] in lines and item['category'] == line.category]
                        base = sum(item['value'] for item in items if item['grid'] == 'B')
                        tax = sum(item['value'] for item in items if item['grid'] == 'T')
                    else:
                        base, tax = line.base_amount, line.tax_amount
                    values.append(fields.Command.create({
                        'category': line.category, 'base_amount': base, 'tax_amount': tax,
                        'payment_date': max(lines.mapped('date')) if lines else line.payment_date}))
                Certificate.create({
                    'return_id': record.id, 'company_id': record.company_id.id, 'partner_id': partner_id,
                    'payment_move_id': move_id, 'date_from': record.date_from, 'date_to': record.date_to,
                    'line_ids': values,
                })
        return self.action_open_certificates()

    def action_create_certificates_per_payment(self):
        return self.action_create_certificates(per_payment=True)

    def action_open_certificates(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _("WHT Certificates"),
                'res_model': 'om.l10n.sa.wht.certificate', 'view_mode': 'list,form',
                'domain': [('return_id', '=', self.id)]}

    def action_open_checks(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _("WHT Checks"), 'res_model': 'om.l10n.sa.wht.check',
                'view_mode': 'list', 'domain': [('return_id', '=', self.id)]}

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the return before marking it as filed."))
            if not record.zatca_reference or not record.filing_date:
                raise UserError(_("Give the ZATCA reference and the filing date of the return first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        if not self.env.context.get('om_sa_wht_compute'):
            free = {'state', 'zatca_reference', 'filing_date', 'payment_move_id', 'message_main_attachment_id'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(_("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()


class SaWhtReturnLine(models.Model):
    _name = 'om.l10n.sa.wht.return.line'
    _description = 'Saudi Monthly WHT Return Line'
    _order = 'return_id, category, partner_id, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.wht.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    partner_id = fields.Many2one('res.partner', string='Payee', required=True)
    country_id = fields.Many2one(related='partner_id.country_id', string='Country')
    category = fields.Selection(CATEGORIES, required=True)
    base_amount = fields.Monetary(string='Amount Paid')
    tax_amount = fields.Monetary(string='Tax Withheld')
    rate = fields.Float(string='Rate (%)', compute='_compute_rate', digits=(16, 2))
    computed_base = fields.Monetary(string='Amount Paid (Books)', readonly=True)
    computed_tax = fields.Monetary(string='Tax Withheld (Books)', readonly=True)
    payment_date = fields.Date(string='Payment Date')
    move_line_ids = fields.Many2many('account.move.line', string='Journal Items', readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the figures are kept when the return is computed again.")
    note = fields.Char()

    @api.depends('base_amount', 'tax_amount')
    def _compute_rate(self):
        for line in self:
            line.rate = 100.0 * line.tax_amount / line.base_amount if line.base_amount else 0.0

    def _om_check_editable(self):
        if not self.env.context.get('om_sa_wht_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_sa_wht_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_sa_wht_compute') and {'base_amount', 'tax_amount'}.intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_books(self):
        for line in self:
            line._om_check_editable()
            line.with_context(om_sa_wht_compute=True).write(
                {'base_amount': line.computed_base, 'tax_amount': line.computed_tax, 'is_manual': False})
        return True

    def action_open_items(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _("Journal Items"), 'res_model': 'account.move.line',
                'view_mode': 'list,form', 'domain': [('id', 'in', self.move_line_ids.ids)],
                'context': {'create': False}}


class SaWhtCheck(models.Model):
    _name = 'om.l10n.sa.wht.check'
    _description = 'Saudi WHT Check'
    _order = 'severity_order, check, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.wht.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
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
        return {'type': 'ir.actions.act_window', 'res_model': 'res.partner', 'view_mode': 'form',
                'res_id': self.partner_id.id}

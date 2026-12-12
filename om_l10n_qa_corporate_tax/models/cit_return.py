import io
from datetime import timedelta

import xlsxwriter
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import cit_rules


class OmL10nQaCitReturn(models.Model):
    """The Qatari corporate income tax of a company for a tax year (its financial year): the accounting profit
    from the financial statements, the tax adjustments, the losses carried forward, the exempt share of the Qatari
    and GCC owners and the tax. Draft, then filed with the Dhareeba reference: a filed year is locked.

    A working paper for the return filed on Dhareeba: computed again on request, the lines changed by hand are
    kept. No journal entry is posted.
    """
    _name = 'om.l10n.qa.cit.return'
    _description = 'Qatar Corporate Income Tax Return'
    _inherit = ['mail.thread']
    _order = 'date_to desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from, date_to)',
        "There is already a corporate income tax return of this company for this tax year.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string="Tax Year", required=True, default=lambda self: self._default_dates()[0],
                            tracking=True)
    date_to = fields.Date(string="To", required=True, default=lambda self: self._default_dates()[1], tracking=True)
    due_date = fields.Date(compute='_compute_due_date', store=True,
                           help="Within four months of the end of the tax year.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], string="Status", default='draft',
                             required=True, tracking=True)
    reference = fields.Char(string="Dhareeba Reference", tracking=True, copy=False)
    filing_date = fields.Date(tracking=True, copy=False)
    compute_date = fields.Datetime(string="Computed On", readonly=True, copy=False)
    # from the books
    revenue = fields.Monetary(readonly=True)
    profit_before_tax = fields.Monetary(string="Accounting Profit before Tax", readonly=True)
    income_tax_expense = fields.Monetary(string="Income Tax in the Books", readonly=True)
    net_profit = fields.Monetary(string="Net Profit of the Accounts", readonly=True)
    # adjustments and losses
    line_ids = fields.One2many('om.l10n.qa.cit.return.line', 'return_id', string="Adjustments")
    loss_ids = fields.One2many('om.l10n.qa.cit.loss', 'return_id', string="Tax Losses")
    donation_percent = fields.Float(
        string="Donations Limit (%)", default=cit_rules.DONATION_PERCENT, digits=(16, 2),
        help="Donations to licensed charities are deductible up to this share of the net income.")
    loss_years = fields.Integer(
        string="Loss Carry-Forward (Years)", default=cit_rules.LOSS_YEARS,
        help="A loss is used against the income of the following years, up to this number of years.")
    adjustments_total = fields.Monetary(string="Total Adjustments", readonly=True)
    adjusted_income = fields.Monetary(string="Taxable Income before Losses", readonly=True)
    losses_used = fields.Monetary(string="Tax Losses Used", readonly=True)
    losses_cf = fields.Monetary(string="Tax Losses Carried Forward", readonly=True)
    taxable_income = fields.Monetary(readonly=True)
    # owners and tax
    exempt_percent = fields.Float(
        string="Exempt Share (%)", digits=(16, 4), tracking=True,
        help="The share of the profit of the Qatari owners and of the GCC nationals resident in Qatar, exempt from "
             "the tax. Taken from the previous return when there is one.")
    taxable_share = fields.Monetary(string="Taxable Share of the Income", readonly=True)
    rate = fields.Float(string="Tax Rate (%)", default=cit_rules.RATE, digits=(16, 2), tracking=True)
    tax = fields.Monetary(string="Corporate Income Tax", readonly=True)
    tax_paid = fields.Monetary(string="Tax Already Paid",
                               help="Tax paid for the year before the return (advance payments).")
    tax_payable = fields.Monetary(compute='_compute_tax_payable', store=True)
    difference_books = fields.Monetary(
        string="Difference to the Books", readonly=True,
        help="Income tax in the books minus the tax of the return: the provision to adjust.")
    checks_html = fields.Html(string="Checks", compute='_compute_checks_html', sanitize=False)
    reconciliation_html = fields.Html(string="Reconciliation", compute='_compute_reconciliation_html',
                                      sanitize=False)

    # ------------------------------------------------------------------
    # Defaults and computes
    # ------------------------------------------------------------------

    @api.model
    def _default_dates(self):
        """The last financial year that has ended."""
        today = fields.Date.context_today(self)
        current = self.env.company.compute_fiscalyear_dates(today)
        previous = self.env.company.compute_fiscalyear_dates(current['date_from'] - timedelta(days=1))
        return previous['date_from'], previous['date_to']

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for record in self:
            if not record.date_to:
                record.name = self.env._("Corporate Income Tax")
            elif record.date_from and record.date_from.year != record.date_to.year:
                record.name = self.env._("Corporate Income Tax %(start)s-%(end)s", start=record.date_from.year,
                                         end=record.date_to.year)
            else:
                record.name = self.env._("Corporate Income Tax %(year)s", year=record.date_to.year)

    @api.depends('date_to')
    def _compute_due_date(self):
        for record in self:
            record.due_date = cit_rules.due_date(record.date_to) if record.date_to else False

    @api.depends('tax', 'tax_paid')
    def _compute_tax_payable(self):
        for record in self:
            record.tax_payable = record.tax - record.tax_paid

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for record in self:
            if record.date_from > record.date_to:
                raise UserError(self.env._("The tax year ends before it starts."))

    @api.constrains('exempt_percent', 'rate')
    def _check_percents(self):
        for record in self:
            if not 0.0 <= record.exempt_percent <= 100.0 or record.rate < 0.0:
                raise UserError(self.env._("The exempt share is between 0 and 100 %, the rate is not negative."))

    @api.onchange('company_id', 'date_from')
    def _onchange_previous(self):
        previous = self._om_previous_return()
        if previous:
            self.exempt_percent = previous.exempt_percent

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _om_companies(self):
        self.ensure_one()
        return self.env['res.company'].browse(self.env['account.move.line']._branch_ids(self.company_id.ids))

    def _om_tag_balance(self, tag):
        """The balance (debit - credit) of the posted journal items of the year on the accounts carrying ``tag``,
        of the company and its branches."""
        groups = self.env['account.move.line']._read_group([
            ('company_id', 'in', self._om_companies().ids), ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to), ('account_id.tag_ids', 'in', tag.ids),
        ], [], ['balance:sum'])
        return (groups[0][0] or 0.0) if groups else 0.0

    def _om_previous_return(self):
        if not self.company_id or not self.date_from:
            return self.browse()
        return self.search([('company_id', '=', self.company_id.id), ('date_to', '<', self.date_from),
                            ('id', 'not in', self.ids)], order='date_to desc', limit=1)

    def _om_category_amounts(self):
        """{category: amount} of the adjustments read from the tagged accounts: the balance of the year, so an
        expense (debit) adds to the taxable income and an income (credit) deducts."""
        amounts = {}
        currency = self.currency_id
        for category in self.env['om.l10n.qa.cit.category'].search([('source', '=', 'tag')]):
            if not category.tag_id:
                continue
            amount = currency.round(self._om_tag_balance(category.tag_id))
            if not currency.is_zero(amount):
                amounts[category] = amount
        return amounts

    def _om_donation_amount(self, income_before_donations):
        """{category: amount} of the donations above the limit."""
        amounts = {}
        for category in self.env['om.l10n.qa.cit.category'].search([('source', '=', 'donations')]):
            if not category.tag_id:
                continue
            donations = self._om_tag_balance(category.tag_id)
            # the net income before the donations: the donations are an expense of the accounting profit
            amount = self.currency_id.round(cit_rules.donations_disallowed(
                donations, income_before_donations + donations, self.donation_percent))
            if not self.currency_id.is_zero(amount):
                amounts[category] = amount
        return amounts

    def _om_sync_lines(self, amounts):
        """Lines of the categories computed from the books; lines changed by hand keep their amount."""
        self.ensure_one()
        Line = self.env['om.l10n.qa.cit.return.line'].with_context(om_qa_cit_compute=True)
        lines = self.line_ids.with_context(om_qa_cit_compute=True)
        existing = {line.category_id: line for line in lines
                    if line.category_id and line.category_id.source != 'manual'}
        for category, amount in amounts.items():
            line = existing.pop(category, None)
            if line:
                update = {'computed_amount': amount}
                if not line.is_manual:
                    update['amount'] = amount
                line.write(update)
            else:
                Line.create({'return_id': self.id, 'category_id': category.id, 'name': category.name,
                             'sequence': category.sequence, 'amount': amount, 'computed_amount': amount})
        for line in existing.values():
            if line.is_manual:
                line.write({'computed_amount': 0.0})
            else:
                line.unlink()

    def action_compute(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            data = record.company_id._om_ifrs_financial_data(record.date_from, record.date_to)
            record.with_context(om_qa_cit_compute=True).write({
                'revenue': data['revenue'],
                'profit_before_tax': data['profit_before_tax'],
                'income_tax_expense': data['income_tax'],
                'net_profit': data['net_profit'],
            })
            # adjustments from the tags, then the donations above the limit of the income after them
            amounts = record._om_category_amounts()
            other = sum(amounts.values()) + sum(
                line.amount for line in record.line_ids
                if not line.category_id or line.category_id.source == 'manual')
            amounts.update(record._om_donation_amount(record.profit_before_tax + other))
            record._om_sync_lines(amounts)
            record._om_compute_tax()
            record.with_context(om_qa_cit_compute=True).compute_date = fields.Datetime.now()
        return True

    def _om_losses_brought_forward(self):
        """[(year of the loss, amount available)]: carried forward by the previous return, and the losses entered by
        hand for the years it does not have (the losses before the first return in Odoo)."""
        previous = self._om_previous_return()
        losses = {loss.loss_year: loss.amount_cf for loss in previous.loss_ids if loss.amount_cf}
        for loss in self.loss_ids.filtered('is_manual'):
            losses.setdefault(loss.loss_year, loss.amount_bf)
        return list(losses.items())

    def _om_compute_tax(self):
        """The taxable income and the tax from the accounting profit, the adjustments, the losses and the exempt
        share."""
        Loss = self.env['om.l10n.qa.cit.loss'].with_context(om_qa_cit_compute=True)
        for record in self:
            currency = record.currency_id
            adjustments = sum(record.line_ids.mapped('amount'))
            adjusted = currency.round(record.profit_before_tax + adjustments)
            losses = cit_rules.use_losses(adjusted, record._om_losses_brought_forward(), record.date_to.year,
                                          record.loss_years)
            manual = record.loss_ids.filtered('is_manual')
            (record.loss_ids - manual).with_context(om_qa_cit_compute=True).unlink()
            manual_years = {loss.loss_year: loss for loss in manual}
            for loss_year, available, used, expired, carried in losses['lines']:
                vals = {'amount_bf': available, 'amount_used': currency.round(used),
                        'amount_expired': currency.round(expired), 'amount_cf': currency.round(carried)}
                if loss_year in manual_years:
                    manual_years[loss_year].with_context(om_qa_cit_compute=True).write(vals)
                else:
                    Loss.create({'return_id': record.id, 'loss_year': loss_year, **vals})
            taxable = currency.round(losses['taxable_income'])
            share, tax = cit_rules.tax(taxable, record.exempt_percent, record.rate)
            tax = currency.round(tax)
            record.with_context(om_qa_cit_compute=True).write({
                'adjustments_total': adjustments, 'adjusted_income': adjusted,
                'losses_used': currency.round(losses['used']),
                'losses_cf': currency.round(sum(line[4] for line in losses['lines'])),
                'taxable_income': taxable, 'taxable_share': currency.round(share), 'tax': tax,
                'difference_books': currency.round(record.income_tax_expense - tax),
            })

    # ------------------------------------------------------------------
    # Checks, reconciliation, export
    # ------------------------------------------------------------------

    def _om_money(self, amount):
        return '%s %s' % (f'{amount:,.2f}', self.currency_id.name)

    def _om_notes(self):
        """[(level, message)] of the return."""
        self.ensure_one()
        notes = []
        if not self.compute_date:
            return notes
        if self.exempt_percent >= 100.0:
            notes.append(('info', self.env._(
                "The company is wholly owned by exempt owners: no tax is due, the return may still have to be "
                "filed.")))
        if not self.currency_id.is_zero(self.difference_books):
            notes.append(('warning', self.env._(
                "The income tax in the books (%(books)s) differs from the tax of the return (%(tax)s).",
                books=self._om_money(self.income_tax_expense), tax=self._om_money(self.tax))))
        expired = sum(self.loss_ids.mapped('amount_expired'))
        if not self.currency_id.is_zero(expired):
            notes.append(('warning', self.env._(
                "%(amount)s of tax losses expire this year.", amount=self._om_money(expired))))
        if not self.line_ids and not self.currency_id.is_zero(self.profit_before_tax):
            notes.append(('info', self.env._(
                "No adjustment: put the tags of the adjustment categories on the accounts of the non-deductible "
                "expenses and of the exempt income.")))
        return notes

    @api.depends('compute_date', 'income_tax_expense', 'tax', 'exempt_percent', 'loss_ids.amount_expired')
    def _compute_checks_html(self):
        templates = {'warning': Markup('<div class="alert alert-warning mb-1" role="alert">%s</div>'),
                     'info': Markup('<div class="alert alert-info mb-1" role="alert">%s</div>')}
        for record in self:
            notes = record._om_notes()
            record.checks_html = Markup('').join(templates[level] % message for level, message in notes) or False

    def _om_reconciliation(self):
        """[(label, amount, bold)] from the net profit of the accounts to the tax payable."""
        self.ensure_one()
        rows = [
            (self.env._("Net profit of the accounts"), self.net_profit, False),
            (self.env._("Income tax in the books"), self.income_tax_expense, False),
            (self.env._("Accounting profit before tax"), self.profit_before_tax, True),
        ]
        rows += [(line.name, line.amount, False) for line in self.line_ids]
        rows += [
            (self.env._("Taxable income before losses"), self.adjusted_income, True),
            (self.env._("Tax losses used"), -self.losses_used, False),
            (self.env._("Taxable income"), self.taxable_income, True),
            (self.env._("Exempt share of the Qatari and GCC owners (%(percent)s %%)",
                        percent=round(self.exempt_percent, 4)), self.taxable_share - self.taxable_income, False),
            (self.env._("Taxable share of the income"), self.taxable_share, True),
            (self.env._("Corporate income tax (%(rate)s %%)", rate=round(self.rate, 2)), self.tax, True),
            (self.env._("Tax already paid"), -self.tax_paid, False),
            (self.env._("Tax payable"), self.tax_payable, True),
        ]
        return rows

    @api.depends('compute_date', 'line_ids.amount', 'tax', 'tax_paid', 'exempt_percent', 'rate')
    def _compute_reconciliation_html(self):
        for record in self:
            if not record.compute_date:
                record.reconciliation_html = False
                continue
            bold = Markup('<tr class="fw-bold border-top"><td>%s</td><td class="text-end">%s</td></tr>')
            plain = Markup('<tr><td>%s</td><td class="text-end">%s</td></tr>')
            rows = Markup('').join((bold if strong else plain) % (label, f'{amount:,.2f}')
                                   for label, amount, strong in record._om_reconciliation())
            record.reconciliation_html = Markup('<table class="table table-sm"><tbody>%s</tbody></table>') % rows

    def _om_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        bold = book.add_format({'bold': True})
        money = book.add_format({'num_format': '#,##0.00'})
        money_bold = book.add_format({'num_format': '#,##0.00', 'bold': True})
        sheet = book.add_worksheet(self.env._("Working Paper"))
        sheet.write_row(0, 0, [self.company_id.name, self.name], bold)
        sheet.write_row(1, 0, [self.env._("Tax ID"), self.company_id.vat or ''])
        sheet.write_row(2, 0, [self.env._("Tax year"), '%s - %s' % (self.date_from, self.date_to)])
        sheet.write_row(3, 0, [self.env._("Due date"), str(self.due_date or '')])
        sheet.write(5, 0, self.env._("Revenue"))
        sheet.write_number(5, 1, self.revenue, money)
        row = 7
        for label, amount, strong in self._om_reconciliation():
            sheet.write(row, 0, label, bold if strong else None)
            sheet.write_number(row, 1, amount, money_bold if strong else money)
            row += 1
        sheet.set_column(0, 0, 52)
        sheet.set_column(1, 1, 20)

        sheet = book.add_worksheet(self.env._("Adjustments"))
        sheet.write_row(0, 0, [self.env._("Adjustment"), self.env._("Category"), self.env._("From the Books"),
                               self.env._("Amount"), self.env._("Note")], bold)
        for index, line in enumerate(self.line_ids, start=1):
            sheet.write_row(index, 0, [line.name, line.category_id.name or ''])
            sheet.write_number(index, 2, line.computed_amount, money)
            sheet.write_number(index, 3, line.amount, money)
            sheet.write(index, 4, line.note or '')
        sheet.set_column(0, 1, 40)
        sheet.set_column(2, 3, 18)
        sheet.set_column(4, 4, 40)

        sheet = book.add_worksheet(self.env._("Tax Losses"))
        sheet.write_row(0, 0, [self.env._("Year of the Loss"), self.env._("Brought Forward"), self.env._("Used"),
                               self.env._("Expired"), self.env._("Carried Forward")], bold)
        for index, loss in enumerate(self.loss_ids, start=1):
            sheet.write_number(index, 0, loss.loss_year)
            for column, amount in enumerate((loss.amount_bf, loss.amount_used, loss.amount_expired, loss.amount_cf),
                                            start=1):
                sheet.write_number(index, column, amount, money)
        sheet.set_column(0, 4, 18)
        book.close()
        return output.getvalue()

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = 'CIT_%s_%s.xlsx' % (
            ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or self.company_id.id,
            self.date_to.year)
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'raw': self._om_xlsx(), 'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    # ------------------------------------------------------------------
    # States
    # ------------------------------------------------------------------

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(self.env._("Compute the return before marking it as filed."))
            if not record.reference or not record.filing_date:
                raise UserError(self.env._("Give the Dhareeba reference and the filing date of the return first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        if not self.env.context.get('om_qa_cit_compute'):
            free = {'state', 'reference', 'filing_date', 'message_main_attachment_id'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(self.env._("A filed return is locked: reset it to draft first."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_filed(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be deleted: reset it to draft first."))


class OmL10nQaCitReturnLine(models.Model):
    _name = 'om.l10n.qa.cit.return.line'
    _description = 'Qatar Corporate Income Tax Adjustment'
    _order = 'return_id, sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.qa.cit.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=500)
    category_id = fields.Many2one('om.l10n.qa.cit.category', ondelete='restrict')
    name = fields.Char(string="Adjustment", required=True)
    amount = fields.Monetary(help="Positive adds to the taxable income, negative deducts.")
    computed_amount = fields.Monetary(string="From the Books", readonly=True)
    is_manual = fields.Boolean(string="Edited", readonly=True,
                               help="Changed by hand: the amount is kept when the return is computed again.")
    note = fields.Char()

    @api.onchange('category_id')
    def _onchange_category_id(self):
        if self.category_id and not self.name:
            self.name = self.category_id.name

    def _om_check_editable(self):
        if not self.env.context.get('om_qa_cit_compute') and any(line.state == 'filed' for line in self):
            raise UserError(self.env._("A filed return is locked: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_qa_cit_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_qa_cit_compute') and 'amount' in vals:
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_books(self):
        for line in self:
            line._om_check_editable()
            line.with_context(om_qa_cit_compute=True).write({'amount': line.computed_amount, 'is_manual': False})
        return True


class OmL10nQaCitLoss(models.Model):
    """A tax loss of an earlier year on the return: available, used against the income of the year, expired after
    the carry-forward years, carried forward. Lines entered by hand (the losses before the first return in Odoo)
    are kept; the others follow the previous return."""
    _name = 'om.l10n.qa.cit.loss'
    _description = 'Qatar Corporate Income Tax Loss'
    _order = 'return_id, loss_year, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.qa.cit.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    loss_year = fields.Integer(string="Year of the Loss", required=True)
    amount_bf = fields.Monetary(string="Brought Forward")
    amount_used = fields.Monetary(string="Used", readonly=True)
    amount_expired = fields.Monetary(string="Expired", readonly=True)
    amount_cf = fields.Monetary(string="Carried Forward", readonly=True)
    is_manual = fields.Boolean(string="Entered", readonly=True,
                               help="Entered by hand: a loss of a year before the first return in Odoo.")

    def _om_check_editable(self):
        if not self.env.context.get('om_qa_cit_compute') and any(line.state == 'filed' for line in self):
            raise UserError(self.env._("A filed return is locked: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_qa_cit_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        losses = super().create(vals_list)
        losses._om_check_editable()
        return losses

    def write(self, vals):
        self._om_check_editable()
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

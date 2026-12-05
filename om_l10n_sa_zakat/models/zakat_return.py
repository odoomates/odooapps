import io

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_l10n_sa_reports.models.ifrs import ASSET_CATEGORIES, CATEGORY_LABELS, EQUITY_CATEGORIES

# Zakat Implementing Regulations (Ministerial Resolution 1007, fiscal years from 1 January 2024), ZATCA Zakat
# General Guideline 1445H: indirect (sources of funds) method.
# equity and its equivalents at the end of the zakat year (art. 23)
EQUITY = EQUITY_CATEGORIES
# non-current liabilities, added within the limit of the deducted assets (art. 23, 29)
LIABILITIES = ('lt_borrowings', 'lt_lease', 'employee_benefits', 'deferred_tax_liab', 'other_nc_liab')
# assets deducted from the base (art. 26, 31, 32): net fixed assets and their equivalents, intangible assets,
# investments, deferred tax asset; materials not for sale, statutory deposits and partners' debit loans are
# entered by hand
DEDUCTIONS = ('ppe', 'right_of_use', 'investment_property', 'intangibles', 'goodwill', 'nc_investments',
              'deferred_tax_assets')
SECTIONS = [
    ('equity', 'Equity and its equivalents'),
    ('liability', 'Non-current liabilities'),
    ('deduction', 'Deducted assets'),
    ('adjustment', 'Adjustments to the net profit'),
]
# Hijri year: 2.5 %; another year: 2.5 % / days of the Hijri year x days of the zakat year (art. 15)
HIJRI_RATE = 2.5
HIJRI_DAYS = 354
# the zakat return is filed within 120 days after the end of the year
DUE_DAYS = 120
# income tax of the foreign shareholders' share (Income Tax Law)
INCOME_TAX_RATE = 20.0


class SaZakatReturn(models.Model):
    _name = 'om.l10n.sa.zakat.return'
    _description = 'Saudi Zakat Return'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from)', "There is already a zakat return of this company for this year.")

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="Its branches are included.")
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Zakat Year', required=True, default=lambda self: self._default_dates()[0])
    date_to = fields.Date(string='To', required=True, default=lambda self: self._default_dates()[1])
    date_due = fields.Date(string='Due Date', compute='_compute_date_due', store=True,
                           help="120 days after the end of the zakat year.")
    year_type = fields.Selection(
        [('gregorian', 'Gregorian'), ('hijri', 'Hijri')], string='Year', default='gregorian', required=True,
        help="A Hijri year pays 2.5 %; another year 2.5 % divided by the 354 days of the Hijri year and multiplied "
             "by the days of the zakat year.")
    rate = fields.Float(string='Zakat Rate (%)', digits=(16, 4), compute='_compute_rate', store=True,
                        readonly=False, tracking=True)
    income_tax_rate = fields.Float(string='Income Tax Rate (%)', digits=(16, 2), default=INCOME_TAX_RATE,
                                   help="Rate of the income tax on the share of the foreign shareholders.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True,
                             tracking=True)
    zatca_reference = fields.Char(string='ZATCA Reference', tracking=True, copy=False)
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    line_ids = fields.One2many('om.l10n.sa.zakat.line', 'return_id', string='Base')
    equity_line_ids = fields.One2many('om.l10n.sa.zakat.line', 'return_id', domain=[('section', '=', 'equity')])
    liability_line_ids = fields.One2many('om.l10n.sa.zakat.line', 'return_id',
                                         domain=[('section', '=', 'liability')])
    deduction_line_ids = fields.One2many('om.l10n.sa.zakat.line', 'return_id',
                                         domain=[('section', '=', 'deduction')])
    adjustment_line_ids = fields.One2many('om.l10n.sa.zakat.line', 'return_id',
                                          domain=[('section', '=', 'adjustment')])
    shareholder_ids = fields.One2many('om.l10n.sa.zakat.shareholder', 'return_id', string='Shareholders')
    net_profit = fields.Monetary(string='Net Book Profit', readonly=True,
                                 help="Profit for the year after zakat and income tax, from the books.")
    total_assets = fields.Monetary(string='Total Assets', readonly=True)
    equity_total = fields.Monetary(compute='_compute_base', store=True)
    liability_total = fields.Monetary(compute='_compute_base', store=True)
    liability_added = fields.Monetary(string='Liabilities Added', compute='_compute_base', store=True,
                                      help="The non-current liabilities, up to the deducted assets.")
    deduction_total = fields.Monetary(compute='_compute_base', store=True)
    adjustment_total = fields.Monetary(compute='_compute_base', store=True)
    adjusted_profit = fields.Monetary(string='Adjusted Net Profit', compute='_compute_base', store=True)
    undeducted_assets = fields.Monetary(compute='_compute_base', store=True)
    base_calculated = fields.Monetary(string='Calculated Base', compute='_compute_base', store=True)
    base_minimum = fields.Monetary(string='Minimum Limit', compute='_compute_base', store=True,
                                   help="Used when the calculated base is below the adjusted net profit: the lower "
                                        "of the assets not deducted plus the adjustments, and the adjusted net "
                                        "profit.")
    base_maximum = fields.Monetary(string='Maximum Limit', compute='_compute_base', store=True,
                                   help="Equity and its equivalents at the end of the year plus the adjustments "
                                        "to the net profit.")
    base_rule = fields.Selection([('calculated', 'Calculated'), ('minimum', 'Minimum limit'),
                                  ('maximum', 'Maximum limit')], string='Base Used', compute='_compute_base',
                                 store=True)
    zakat_base = fields.Monetary(compute='_compute_base', store=True)
    zakat_share = fields.Float(string='Zakat Share (%)', compute='_compute_base', store=True, digits=(16, 2),
                               help="Share of the Saudi and GCC shareholders (100 % without shareholder lines).")
    zakat_amount = fields.Monetary(string='Zakat Due', compute='_compute_base', store=True)
    income_tax_amount = fields.Monetary(string='Income Tax (Information)', compute='_compute_base', store=True,
                                        help="Income tax rate on the foreign shareholders' share of the adjusted "
                                             "net profit; the combined return is filed on the ZATCA portal.")
    provision_move_id = fields.Many2one('account.move', string='Provision Entry', readonly=True, copy=False,
                                        check_company=True)
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    @api.model
    def _default_dates(self):
        today = fields.Date.context_today(self)
        dates = self.env.company.compute_fiscalyear_dates(today - relativedelta(years=1))
        return dates['date_from'], dates['date_to']

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for record in self:
            if not record.date_to:
                record.name = _("Zakat Return")
            elif record.date_from and record.date_from.year != record.date_to.year:
                record.name = _("Zakat Return %(start)s - %(end)s", start=record.date_from.year,
                                end=record.date_to.year)
            else:
                record.name = _("Zakat Return %(year)s", year=record.date_to.year)

    @api.depends('date_to')
    def _compute_date_due(self):
        for record in self:
            record.date_due = record.date_to and record.date_to + relativedelta(days=DUE_DAYS)

    @api.depends('year_type', 'date_from', 'date_to')
    def _compute_rate(self):
        for record in self:
            if record.year_type == 'hijri' or not record.date_from or not record.date_to:
                record.rate = HIJRI_RATE
            else:
                days = (record.date_to - record.date_from).days + 1
                record.rate = round(HIJRI_RATE / HIJRI_DAYS * days, 4)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for record in self:
            if record.date_from > record.date_to:
                raise ValidationError(_("The zakat year ends before it starts."))

    @api.depends('line_ids.amount', 'line_ids.section', 'net_profit', 'total_assets', 'rate', 'income_tax_rate',
                 'shareholder_ids.share', 'shareholder_ids.kind')
    def _compute_base(self):
        for record in self:
            currency = record.currency_id
            totals = {section: sum(record.line_ids.filtered(lambda line: line.section == section).mapped('amount'))
                      for section, _label in SECTIONS}
            equity, liabilities = totals['equity'], totals['liability']
            deductions, adjustments = totals['deduction'], totals['adjustment']
            adjusted = record.net_profit + adjustments
            added = min(liabilities, deductions) if liabilities > 0 else liabilities
            calculated = equity + adjustments + added - deductions
            undeducted = record.total_assets - deductions
            minimum = min(undeducted + adjustments, adjusted)
            maximum = equity + adjustments
            base, rule = calculated, 'calculated'
            # minimum limit (art. 27): when the base falls below the adjusted net profit
            if currency.compare_amounts(calculated, adjusted) < 0 and currency.compare_amounts(adjusted, 0.0) > 0:
                base, rule = minimum, 'minimum'
            # maximum limit (art. 28): never above the equity and its equivalents plus the adjustments
            if currency.compare_amounts(base, maximum) > 0:
                base, rule = maximum, 'maximum'
            base = max(base, 0.0)
            if record.shareholder_ids:
                share = sum(record.shareholder_ids.filtered(lambda s: s.kind == 'saudi_gcc').mapped('share'))
                foreign = sum(record.shareholder_ids.filtered(lambda s: s.kind == 'foreign').mapped('share'))
            else:
                share, foreign = 100.0, 0.0
            record.update({
                'equity_total': equity,
                'liability_total': liabilities,
                'liability_added': added,
                'deduction_total': deductions,
                'adjustment_total': adjustments,
                'adjusted_profit': adjusted,
                'undeducted_assets': undeducted,
                'base_calculated': calculated,
                'base_minimum': minimum,
                'base_maximum': maximum,
                'base_rule': rule,
                'zakat_base': currency.round(base),
                'zakat_share': share,
                'zakat_amount': currency.round(base * share / 100.0 * record.rate / 100.0),
                'income_tax_amount': currency.round(
                    max(adjusted, 0.0) * foreign / 100.0 * record.income_tax_rate / 100.0),
            })

    # ------------------------------------------------------------------
    # Computation from the books
    # ------------------------------------------------------------------

    def _om_book_lines(self):
        """[(section, key, name, amount)] of the zakat base, from the IFRS statements of the company."""
        self.ensure_one()
        data = self.env['om.l10n.sa.report']._om_sa_financial_data(self.company_id, self.date_from, self.date_to)
        balances, pl = data['balances'], data['pl']
        lines = []
        for category in EQUITY:
            amount = -balances.get(category, 0.0)
            if category == 'retained_earnings':
                # retained earnings brought forward plus the profit of the year, as at the end of the year
                amount -= data['brought_forward']
                lines.append(('equity', category, str(CATEGORY_LABELS[category]), amount))
                comprehensive = data['net_profit'] - pl.get('oci_items', 0.0) - pl.get('oci_reclass', 0.0)
                lines.append(('equity', 'net_profit', _("Total comprehensive income for the year"), comprehensive))
                continue
            lines.append(('equity', category, str(CATEGORY_LABELS[category]), amount))
        for category in LIABILITIES:
            lines.append(('liability', category, str(CATEGORY_LABELS[category]), -balances.get(category, 0.0)))
        for category in DEDUCTIONS:
            lines.append(('deduction', category, str(CATEGORY_LABELS[category]), balances.get(category, 0.0)))
        charged = pl.get('zakat', 0.0) + pl.get('income_tax', 0.0)
        lines.append(('adjustment', 'zakat_tax', _("Zakat and income tax charged"), charged))
        total_assets = sum(balances.get(category, 0.0) for category in ASSET_CATEGORIES)
        return lines, data['net_profit'], total_assets

    def action_compute(self):
        Line = self.env['om.l10n.sa.zakat.line'].with_context(om_sa_zakat_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the return to draft to compute it again."))
            lines, net_profit, total_assets = record._om_book_lines()
            existing = {line.key: line for line in record.line_ids if line.key}
            for sequence, (section, key, name, amount) in enumerate(lines, start=1):
                amount = record.currency_id.round(amount)
                line = existing.pop(key, None)
                if line:
                    vals = {'computed_amount': amount}
                    if not line.is_manual:
                        vals['amount'] = amount
                    line.with_context(om_sa_zakat_compute=True).write(vals)
                else:
                    Line.create({'return_id': record.id, 'section': section, 'key': key, 'name': name,
                                 'sequence': sequence, 'computed_amount': amount, 'amount': amount})
            for line in existing.values():
                line.with_context(om_sa_zakat_compute=True).write({'computed_amount': 0.0})
            record.with_context(om_sa_zakat_compute=True).write({
                'net_profit': record.currency_id.round(net_profit),
                'total_assets': record.currency_id.round(total_assets),
                'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False,
            })
        return True

    # ------------------------------------------------------------------
    # Provision, files, states
    # ------------------------------------------------------------------

    def _om_account(self, template_xmlid):
        account = self.env['account.chart.template'].with_company(self.company_id).ref(
            template_xmlid, raise_if_not_found=False)
        if not account:
            raise UserError(_("The account %(account)s of the Saudi chart of accounts was not found in %(company)s.",
                              account=template_xmlid, company=self.company_id.name))
        return account

    def action_create_provision(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(_("Compute the return first."))
        if self.provision_move_id and self.provision_move_id.state != 'cancel':
            raise UserError(_("The provision entry exists already: delete it to create it again."))
        journal = self.env['account.journal'].search([
            ('company_id', '=', self.company_id.id), ('type', '=', 'general'), ('code', '=', 'ZAKAT')], limit=1) \
            or self.env['account.journal'].search([
                ('company_id', '=', self.company_id.id), ('type', '=', 'general')], limit=1)
        provision = self._om_account('sa_account_201019')
        lines = []
        for amount, expense, label in (
                (self.zakat_amount, 'sa_account_400072', _("Zakat %(name)s", name=self.name)),
                (self.income_tax_amount, 'sa_account_400055', _("Income tax %(name)s", name=self.name))):
            if self.currency_id.is_zero(amount):
                continue
            lines += [
                fields.Command.create({'name': label, 'account_id': self._om_account(expense).id, 'debit': amount}),
                fields.Command.create({'name': label, 'account_id': provision.id, 'credit': amount}),
            ]
        if not lines:
            raise UserError(_("No zakat or income tax to provide for."))
        move = self.env['account.move'].create({
            'journal_id': journal.id, 'date': self.date_to, 'ref': self.name, 'line_ids': lines,
        })
        self.with_context(om_sa_zakat_compute=True).provision_move_id = move
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'form',
                'res_id': move.id}

    def _om_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        title = book.add_format({'bold': True, 'font_size': 13})
        head = book.add_format({'bold': True, 'bg_color': '#E8DFEC', 'border': 1})
        money = book.add_format({'num_format': '#,##0.00'})
        bold_money = book.add_format({'num_format': '#,##0.00', 'bold': True})
        sheet = book.add_worksheet('Zakat Base')
        sheet.set_column(0, 0, 60)
        sheet.set_column(1, 2, 20)
        sheet.write(0, 0, '%s - %s' % (self.name, self.company_id.name), title)
        sheet.write(1, 0, 'Zakat year: %s - %s' % (self.date_from, self.date_to))
        row = 3
        sheet.write_row(row, 0, ['Item', 'Amount (SAR)', 'Books (SAR)'], head)
        row += 1
        sections = dict(SECTIONS)
        for section, label in SECTIONS:
            sheet.write(row, 0, label, head)
            row += 1
            for line in self.line_ids.filtered(lambda line: line.section == section).sorted('sequence'):
                sheet.write(row, 0, line.name)
                sheet.write_number(row, 1, line.amount, money)
                sheet.write_number(row, 2, line.computed_amount, money)
                row += 1
        row += 1
        for label, value in (
                ('Net book profit', self.net_profit), ('Adjusted net profit', self.adjusted_profit),
                ('Total %s' % sections['equity'].lower(), self.equity_total),
                ('Non-current liabilities added (within the deducted assets)', self.liability_added),
                ('Total deducted assets', self.deduction_total), ('Calculated base', self.base_calculated),
                ('Minimum limit', self.base_minimum), ('Maximum limit', self.base_maximum),
                ('Zakat base (%s)' % dict(self._fields['base_rule'].selection).get(self.base_rule, ''),
                 self.zakat_base),
                ('Zakat share %.2f %%, rate %.4f %%' % (self.zakat_share, self.rate), self.zakat_amount),
                ('Income tax (information)', self.income_tax_amount)):
            sheet.write(row, 0, label)
            sheet.write_number(row, 1, value or 0.0, bold_money)
            row += 1
        if self.shareholder_ids:
            row += 1
            sheet.write_row(row, 0, ['Shareholder', 'Share (%)', 'Group'], head)
            row += 1
            kinds = dict(self.env['om.l10n.sa.zakat.shareholder']._fields['kind'].selection)
            for shareholder in self.shareholder_ids:
                sheet.write_row(row, 0, [shareholder.name, shareholder.share, kinds[shareholder.kind]])
                row += 1
        book.close()
        return output.getvalue()

    def action_generate_xlsx(self):
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the return first."))
            filename = 'Zakat_%s_%s.xlsx' % (record.company_id.vat or record.company_id.id, record.date_to.year)
            record.with_context(om_sa_zakat_compute=True).write({
                'xlsx_file': BinaryBytes(record._om_xlsx(), filename), 'xlsx_filename': filename})
        return True

    def action_print(self):
        return self.env.ref('om_l10n_sa_zakat.action_report_zakat_return').report_action(self)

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
        if not self.env.context.get('om_sa_zakat_compute'):
            free = {'state', 'zatca_reference', 'filing_date', 'message_main_attachment_id'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(_("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()


class SaZakatLine(models.Model):
    _name = 'om.l10n.sa.zakat.line'
    _description = 'Saudi Zakat Base Line'
    _order = 'return_id, section, sequence, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.zakat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=100)
    section = fields.Selection(SECTIONS, required=True)
    key = fields.Char(readonly=True, help="Line computed from the books.")
    name = fields.Char(string='Item', required=True)
    amount = fields.Monetary()
    computed_amount = fields.Monetary(string='Books', readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed or added by hand: kept when the return is computed again.")
    note = fields.Char()

    def _om_check_editable(self):
        if not self.env.context.get('om_sa_zakat_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_sa_zakat_compute'):
            vals_list = [{**vals, 'is_manual': True, 'key': False} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_sa_zakat_compute') and 'amount' in vals:
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_books(self):
        for line in self.filtered('key'):
            line._om_check_editable()
            line.with_context(om_sa_zakat_compute=True).write({'amount': line.computed_amount, 'is_manual': False})
        return True


class SaZakatShareholder(models.Model):
    _name = 'om.l10n.sa.zakat.shareholder'
    _description = 'Saudi Zakat Shareholder'
    _order = 'return_id, share desc, id'
    _check_company_auto = True

    return_id = fields.Many2one('om.l10n.sa.zakat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    name = fields.Char(string='Shareholder', required=True)
    kind = fields.Selection([('saudi_gcc', 'Saudi or GCC (zakat)'), ('foreign', 'Foreign (income tax)')],
                            string='Group', required=True, default='saudi_gcc')
    share = fields.Float(string='Share (%)', digits=(16, 2), required=True)

    @api.constrains('share')
    def _check_share(self):
        for record in self:
            if record.share < 0 or record.share > 100:
                raise ValidationError(_("A share is a percentage between 0 and 100."))
            if sum(record.return_id.shareholder_ids.mapped('share')) > 100.0001:
                raise ValidationError(_("The shares add up to more than 100 %."))

    def write(self, vals):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(_("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

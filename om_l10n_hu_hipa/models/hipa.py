"""The yearly working paper of the Hungarian local business tax (helyi iparuzesi ado)."""
import io
from datetime import date

import xlsxwriter

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_l10n_hu_vat.models.hu_calendar import next_working_day

from . import hipa_rules
from .hipa_rules import whole

CONTEXT_KEY = 'om_hu_hipa_compute'
# the items of the tax base, in their order: income in credit, the others in debit
ITEMS = ('sales', 'sales_less', 'goods', 'services', 'subcontractors', 'materials', 'research')


class OmL10nHuHipa(models.Model):
    """The local business tax of a company for a calendar year: the net sales less the deductible items give the tax
    base, shared between the municipalities of the seat and of the sites by the shares the user enters, taxed at the
    rate of each municipality. A working paper: nothing is sent and no entry is posted."""
    _name = 'om.l10n.hu.hipa'
    _description = 'Hungarian Local Business Tax'
    _inherit = ['mail.thread']
    _order = 'year desc, id desc'

    _year_uniq = models.Constraint(
        'UNIQUE(company_id, year)', "There is already a local business tax paper of this company for this year.")

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(string='Tax Year', required=True, tracking=True,
                          default=lambda self: fields.Date.context_today(self).year - 1)
    date_due = fields.Date(string='Due Date', compute='_compute_name', store=True,
                           help="31 May of the next year, moved to the next working day.")
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], string='Status', default='draft', required=True,
                             tracking=True)
    method = fields.Selection(
        [('normal', 'Net sales less deductible items'), ('simplified', 'Simplified basis of small businesses')],
        default='normal', required=True, tracking=True,
        help="The simplified basis (section 39/A) is a fixed base in every municipality by the net sales: 2.5 million "
             "HUF "
             "up to 12 million, 6 million up to 18 million, 8.5 million up to 25 million.")
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    item_ids = fields.One2many('om.l10n.hu.hipa.item', 'hipa_id', string='Items of the Tax Base')
    net_sales = fields.Monetary(readonly=True)
    cost_of_sales = fields.Monetary(
        string='Deductible Cost of Goods and Services Sold', readonly=True,
        help="The cost of goods sold and of intermediated services, limited by the bands of the net sales above 500 "
             "million HUF (section 39 (4) and (5)).")
    tax_base = fields.Monetary(readonly=True)
    toll = fields.Monetary(string='Road Tolls of the Year',
                           help="Tolls booked as an expense of the year: 7.5% is deducted from the tax, shared as the "
                                "tax "
                                "base (section 40/A).")
    line_ids = fields.One2many('om.l10n.hu.hipa.line', 'hipa_id', string='Municipalities')
    share_total = fields.Float(string='Total of the Shares (%)', compute='_compute_share_total', digits=(16, 4))
    tax_total = fields.Monetary(string='Tax', readonly=True)
    advance_total = fields.Monetary(string='Advances Paid', readonly=True)
    balance_total = fields.Monetary(string='Balance to Pay', readonly=True, help="Negative: to reclaim.")
    note_text = fields.Text(string='Checks', compute='_compute_note_text')
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    @api.depends('year')
    def _compute_name(self):
        for record in self:
            record.name = self.env._("Local Business Tax %(year)s", year=record.year or '')
            record.date_due = next_working_day(date(record.year + 1, 5, 31)) if 1900 < record.year < 9998 else False

    @api.depends('line_ids.share')
    def _compute_share_total(self):
        for record in self:
            record.share_total = sum(record.line_ids.mapped('share'))

    @api.constrains('year')
    def _check_year(self):
        for record in self:
            if not 2000 <= record.year <= 2100:
                raise ValidationError(self.env._("Enter the tax year with four digits."))

    @api.onchange('company_id', 'year')
    def _onchange_previous(self):
        """The municipalities, shares and rates of the year before."""
        previous = self.search([('company_id', '=', self.company_id.id), ('year', '=', self.year - 1)], limit=1)
        if previous and not self.line_ids:
            self.method = previous.method
            self.line_ids = [fields.Command.create({
                'name': line.name, 'is_seat': line.is_seat, 'share': line.share, 'rate': line.rate,
            }) for line in previous.line_ids]

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _hu_domain(self, accounts):
        self.ensure_one()
        return [('company_id', 'child_of', self.company_id.id), ('parent_state', '=', 'posted'),
                ('date', '>=', date(self.year, 1, 1)), ('date', '<=', date(self.year, 12, 31)),
                ('account_id', 'in', accounts.ids)]

    def _hu_books(self):
        """{item: amount} of the books of the year."""
        self.ensure_one()
        accounts = self.env['account.account']._om_hu_hipa_accounts(self.company_id)
        books = dict.fromkeys(ITEMS, 0.0)
        for item, item_accounts in accounts.items():
            groups = self.env['account.move.line']._read_group(
                self._hu_domain(item_accounts), [], ['balance:sum'])
            balance = groups[0][0] or 0.0
            books[item] = whole(-balance if item == 'sales' else balance)
        return books

    def action_compute(self):
        """Read the items from the books; the amounts changed by hand stay."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the paper to draft to compute it again."))
            existing = {line.item: line for line in record.item_ids}
            context = {CONTEXT_KEY: True}
            for sequence, (item, amount) in enumerate(record._hu_books().items(), start=1):
                line = existing.get(item)
                if not line:
                    self.env['om.l10n.hu.hipa.item'].with_context(**context).create({
                        'hipa_id': record.id, 'sequence': sequence, 'item': item, 'computed_amount': amount,
                        'amount': amount})
                elif line.is_manual:
                    line.with_context(**context).computed_amount = amount
                else:
                    line.with_context(**context).write({'computed_amount': amount, 'amount': amount})
            record.with_context(**context).compute_date = fields.Datetime.now()
            record._hu_refresh()
        return True

    def _hu_refresh(self):
        """The tax base, the part of each municipality and the tax, from the amounts of the items."""
        for record in self:
            if not record.compute_date:
                continue
            amounts = {line.item: line.amount for line in record.item_ids}
            net_sales = amounts.get('sales', 0.0) - amounts.get('sales_less', 0.0)
            cost = whole(hipa_rules.deductible_cost_of_sales(
                net_sales, amounts.get('goods', 0.0) + amounts.get('services', 0.0)))
            base = max(0.0, net_sales - cost - sum(
                amounts.get(item, 0.0) for item in ('subcontractors', 'materials', 'research')))
            simplified = record.method == 'simplified'
            fixed = hipa_rules.simplified_base(net_sales) if simplified else None
            toll = 0.0 if simplified else record.toll * hipa_rules.TOLL_SHARE
            totals = {'tax': 0.0, 'advance_paid': 0.0, 'balance': 0.0}
            for line in record.line_ids:
                # the ratio of a municipality has six decimals (annex 3, point 5)
                ratio = round(line.share / 100.0, 6)
                line_base = (fixed or 0.0) if simplified else whole(base * ratio)
                gross = line_base * line.rate / 100.0
                toll_part = min(whole(toll * ratio), gross)
                reduction = 0.0 if simplified else line.reduction
                tax = whole(max(gross - toll_part - reduction, 0.0))
                vals = {'base': line_base, 'toll_deduction': toll_part, 'tax': tax,
                        'balance': tax - line.advance_paid}
                line.with_context(**{CONTEXT_KEY: True}).write(vals)
                totals['tax'] += tax
                totals['advance_paid'] += line.advance_paid
                totals['balance'] += vals['balance']
            record.with_context(**{CONTEXT_KEY: True}).write({
                'net_sales': net_sales, 'cost_of_sales': cost, 'tax_base': base, 'tax_total': totals['tax'],
                'advance_total': totals['advance_paid'], 'balance_total': totals['balance'],
                'xlsx_file': False, 'xlsx_filename': False})

    def write(self, vals):
        if self.env.context.get(CONTEXT_KEY):
            return super().write(vals)
        if set(vals) - {'state', 'message_main_attachment_id'} and any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed paper cannot be changed: reset it to draft first."))
        result = super().write(vals)
        if {'method', 'toll', 'line_ids', 'item_ids'} & set(vals):
            self._hu_refresh()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_except_filed(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed paper cannot be deleted: reset it to draft first."))

    # ------------------------------------------------------------------
    # Checks and filing
    # ------------------------------------------------------------------

    def _hu_notes(self):
        """[(blocking, message)]"""
        self.ensure_one()
        notes = []
        if not self.compute_date:
            return [(True, self.env._("Compute the paper first."))]
        if self.currency_id.name != 'HUF':
            notes.append((True, self.env._("The books are not in HUF: the figures cannot be used as they are.")))
        if not self.line_ids:
            notes.append((True, self.env._("Add the municipality of the seat and those of the sites.")))
        elif self.method == 'normal' and abs(self.share_total - 100.0) > 0.0001:
            notes.append((True, self.env._("The shares of the municipalities add up to %(total)s%%, not to 100%%.",
                                  total=round(self.share_total, 4))))
        if self.method == 'simplified' and hipa_rules.simplified_base(self.net_sales) is None:
            notes.append((True, self.env._("The net sales are above 25,000,000 HUF: the simplified basis of section "
                                           "39/A does not "
                                  "apply (the limit of 120,000,000 HUF of retailers taxed at a flat rate is not "
                                  "covered).")))
        if self.method == 'normal' and self.net_sales > hipa_rules.BANDS[0][0]:
            notes.append((False, self.env._("The net sales are above 500,000,000 HUF: the cost of goods and "
                                            "intermediated services is "
                                   "limited by bands. The costs of export sales and the other sales of section 39 (7) "
                                   "are "
                                   "deducted in full, and the rules of section 39 (6) apply to some related companies: "
                                   "adjust the items by hand when they concern the company.")))
        if self.method == 'normal' and len(self.line_ids) > 1:
            notes.append((False, self.env._("Keep in writing how the shares were worked out (annex 3 of the Act on "
                                            "Local Taxes): "
                                   "personnel expenses, value of the assets, or both above a base of 100,000,000 HUF "
                                   "in "
                                   "the previous year.")))
        for line in self.item_ids.filtered(lambda line: line.amount < 0):
            notes.append((False, self.env._("%(item)s is negative: check the accounts.", item=line.display_name)))
        return notes

    @api.depends('compute_date', 'line_ids.share', 'method', 'net_sales', 'item_ids.amount')
    def _compute_note_text(self):
        for record in self:
            record.note_text = '\n'.join(message for _blocking, message in record._hu_notes())

    def action_file(self):
        for record in self:
            if record.state != 'draft':
                continue
            blocking = [message for blocks, message in record._hu_notes() if blocks]
            if blocking:
                raise UserError('\n'.join(blocking))
            books = record._hu_books()
            if any(line.computed_amount != books.get(line.item) for line in record.item_ids):
                raise UserError(self.env._("The books changed since the paper was computed: compute it again."))
            record.state = 'filed'
        return True

    def action_draft(self):
        self.filtered(lambda record: record.state == 'filed').state = 'draft'
        return True

    def _hu_advance_dates(self):
        """(15 September of the year of the return, 15 March of the year after)."""
        self.ensure_one()
        return next_working_day(date(self.year + 1, 9, 15)), next_working_day(date(self.year + 2, 3, 15))

    # ------------------------------------------------------------------
    # PDF and Excel
    # ------------------------------------------------------------------

    def _hu_amount(self, amount):
        return f'{amount:,.0f}'.replace(',', ' ')

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_hu_hipa.action_report_hipa').report_action(self)

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the paper first."))
        filename = 'HU_HIPA_%s_%s.xlsx' % (
            ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or self.company_id.id, self.year)
        self.with_context(**{CONTEXT_KEY: True}).write({
            'xlsx_file': BinaryBytes(self._hu_build_xlsx(), filename), 'xlsx_filename': filename})
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, filename)}

    def _hu_build_xlsx(self):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        bold = workbook.add_format({'bold': True, 'font_size': 13})
        header = workbook.add_format({'bold': True, 'bg_color': '#EDE7F1', 'border': 1, 'text_wrap': True})
        number = workbook.add_format({'num_format': '#,##0'})
        total = workbook.add_format({'num_format': '#,##0', 'bold': True})
        sheet = workbook.add_worksheet(self.env._("Tax Base")[:31])
        sheet.set_column(0, 0, 60)
        sheet.set_column(1, 3, 20)
        sheet.write(0, 0, '%s - %s' % (self.name, self.company_id.name), bold)
        sheet.write_row(2, 0, [self.env._("Item"), self.env._("Amount (HUF)"), self.env._("From the Books (HUF)"),
                               self.env._("Note")], header)
        row = 2
        for row, line in enumerate(self.item_ids, start=3):
            sheet.write_string(row, 0, line.display_name)
            sheet.write_number(row, 1, line.amount, number)
            sheet.write_number(row, 2, line.computed_amount, number)
            sheet.write_string(row, 3, line.note or '')
        for offset, (label, amount) in enumerate((
                (self.env._("Net Sales"), self.net_sales),
                (self.env._("Deductible Cost of Goods and Services Sold"), self.cost_of_sales),
                (self.env._("Tax Base"), self.tax_base)), start=row + 2):
            sheet.write(offset, 0, label, header)
            sheet.write_number(offset, 1, amount, total)
        sheet = workbook.add_worksheet(self.env._("Municipalities")[:31])
        sheet.set_column(0, 0, 30)
        sheet.set_column(1, 8, 18)
        sheet.write_row(0, 0, [
            self.env._("Municipality"), self.env._("Share (%)"), self.env._("Base (HUF)"), self.env._("Rate (%)"),
            self.env._("Road Tolls (HUF)"),
            self.env._("Other Reductions (HUF)"), self.env._("Tax (HUF)"), self.env._("Advances Paid (HUF)"),
            self.env._("Balance (HUF)")], header)
        for row, line in enumerate(self.line_ids, start=1):
            sheet.write_string(row, 0, line.name)
            sheet.write_number(row, 1, line.share)
            sheet.write_number(row, 2, line.base, number)
            sheet.write_number(row, 3, line.rate)
            for column, field in enumerate(('toll_deduction', 'reduction', 'tax', 'advance_paid', 'balance'), start=4):
                sheet.write_number(row, column, line[field], number)
        workbook.close()
        return output.getvalue()


class OmL10nHuHipaItem(models.Model):
    _name = 'om.l10n.hu.hipa.item'
    _description = 'Item of the Hungarian Local Business Tax Base'
    _order = 'hipa_id, sequence, id'
    _rec_name = 'item'

    hipa_id = fields.Many2one('om.l10n.hu.hipa', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='hipa_id.company_id', store=True)
    currency_id = fields.Many2one(related='hipa_id.currency_id')
    sequence = fields.Integer()
    item = fields.Selection(
        [('sales', 'Net sales'), ('sales_less', 'Reductions of the net sales (royalties, excise duty...)'),
         ('goods', 'Cost of goods sold'), ('services', 'Intermediated services'),
         ('subcontractors', 'Performance of subcontractors'), ('materials', 'Cost of materials'),
         ('research', 'Direct cost of research and development')], required=True, readonly=True)
    computed_amount = fields.Monetary(string='From the Books', readonly=True)
    amount = fields.Monetary()
    is_manual = fields.Boolean(string='Edited', readonly=True)
    note = fields.Char()

    def write(self, vals):
        if not self.env.context.get(CONTEXT_KEY):
            if any(line.hipa_id.state == 'filed' for line in self):
                raise UserError(self.env._("A filed paper cannot be changed: reset it to draft first."))
            if 'amount' in vals:
                vals = {**vals, 'is_manual': True}
        result = super().write(vals)
        if not self.env.context.get(CONTEXT_KEY) and 'amount' in vals:
            self.hipa_id._hu_refresh()
        return result

    def action_reset(self):
        for line in self:
            line.with_context(**{CONTEXT_KEY: True}).write({'amount': line.computed_amount, 'is_manual': False})
        self.hipa_id._hu_refresh()
        return True

    def action_open_items(self):
        self.ensure_one()
        accounts = self.env['account.account']._om_hu_hipa_accounts(self.company_id).get(
            self.item, self.env['account.account'])
        return {
            'type': 'ir.actions.act_window', 'name': self.display_name, 'res_model': 'account.move.line',
            'view_mode': 'list,form', 'domain': self.hipa_id._hu_domain(accounts), 'context': {'create': False},
        }


class OmL10nHuHipaLine(models.Model):
    _name = 'om.l10n.hu.hipa.line'
    _description = 'Municipality of the Hungarian Local Business Tax'
    _order = 'hipa_id, is_seat desc, name, id'

    hipa_id = fields.Many2one('om.l10n.hu.hipa', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='hipa_id.company_id', store=True)
    currency_id = fields.Many2one(related='hipa_id.currency_id')
    name = fields.Char(string='Municipality', required=True)
    is_seat = fields.Boolean(string='Seat')
    share = fields.Float(string='Share (%)', digits=(16, 4), default=100.0,
                         help="The part of the tax base of the municipality, worked out by annex 3 of the Act on Local "
                              "Taxes (personnel expenses, value of the assets or both).")
    rate = fields.Float(string='Rate (%)', digits=(16, 4), default=hipa_rules.MAX_RATE,
                        help="The rate of the municipality for the year, 2% at most.")
    base = fields.Monetary(readonly=True)
    toll_deduction = fields.Monetary(string='Road Tolls', readonly=True)
    reduction = fields.Monetary(string='Other Reductions', help="Reductions granted by the municipality.")
    tax = fields.Monetary(readonly=True)
    advance_paid = fields.Monetary(string='Advances Paid', help="Advances of 15 March and 15 September of the year.")
    balance = fields.Monetary(readonly=True, help="To pay; negative: to reclaim.")
    advance_march = fields.Monetary(
        string='Advance Already Declared', help="The advance declared for 15 March of the year of the return.")
    advance_september = fields.Monetary(
        string='Next Advance, September', compute='_compute_next_advances',
        help="Section 41 (5): the tax of the year less the advance already declared for 15 March of the year of the "
             "return.")
    advance_next_march = fields.Monetary(string='Next Advance, March', compute='_compute_next_advances',
                                         help="Half of the tax of the year.")

    @api.depends('tax', 'advance_march')
    def _compute_next_advances(self):
        for line in self:
            line.advance_september = max(line.tax - line.advance_march, 0.0)
            line.advance_next_march = whole(line.tax / 2.0)

    @api.constrains('rate', 'share')
    def _check_rates(self):
        for line in self:
            if not 0.0 <= line.rate <= hipa_rules.MAX_RATE:
                raise ValidationError(self.env._("The rate of a municipality is between 0 and %(rate)s%%.",
                                                 rate=hipa_rules.MAX_RATE))
            if not 0.0 <= line.share <= 100.0:
                raise ValidationError(self.env._("The share of a municipality is between 0 and 100%%."))

    def _hu_check_draft(self):
        if not self.env.context.get(CONTEXT_KEY) and any(line.hipa_id.state == 'filed' for line in self):
            raise UserError(self.env._("A filed paper cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._hu_check_draft()
        lines.hipa_id._hu_refresh()
        return lines

    def write(self, vals):
        self._hu_check_draft()
        result = super().write(vals)
        if not self.env.context.get(CONTEXT_KEY):
            self.hipa_id._hu_refresh()
        return result

    def unlink(self):
        self._hu_check_draft()
        papers = self.hipa_id
        result = super().unlink()
        papers.exists()._hu_refresh()
        return result

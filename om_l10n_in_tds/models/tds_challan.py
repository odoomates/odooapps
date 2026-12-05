from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

ALLOCATION_TOLERANCE = 1.0  # challan amounts are whole rupees, deductions carry paise


class OmL10nInTdsChallan(models.Model):
    _name = 'om.l10n.in.tds.challan'
    _description = 'TDS / TCS Challan (ITNS 281)'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    kind = fields.Selection([('tds', 'TDS'), ('tcs', 'TCS')], required=True, default='tds', tracking=True)
    bsr_code = fields.Char(string='BSR Code', size=7, required=True, tracking=True,
                           help="Seven digit BSR code of the bank branch.")
    date = fields.Date(string='Date of Deposit', required=True, tracking=True)
    serial = fields.Char(string='Challan Serial No.', size=5, required=True, tracking=True,
                         help="Five digit challan serial number given by the bank.")
    major_head = fields.Selection([
        ('0020', '0020 - Company deductees'),
        ('0021', '0021 - Non-company deductees'),
    ], string='Major Head', default='0020')
    minor_head = fields.Selection([
        ('200', '200 - TDS/TCS payable by taxpayer'),
        ('400', '400 - TDS/TCS regular assessment'),
        ('100', '100 - Advance tax'),
    ], string='Minor Head', required=True, default='200', tracking=True)
    section_id = fields.Many2one(
        'om.l10n.in.tds.section', string='Nature of Payment',
        help="Section given on the challan; when set, only deductions of this section are allocated.")
    tax_amount = fields.Monetary(string='Tax', required=True, tracking=True)
    surcharge_amount = fields.Monetary(string='Surcharge')
    cess_amount = fields.Monetary(string='Cess')
    interest_amount = fields.Monetary(string='Interest')
    fee_amount = fields.Monetary(string='Fee (234E)')
    other_amount = fields.Monetary(string='Penalty / Others')
    total_amount = fields.Monetary(string='Total Deposited', compute='_compute_total_amount', store=True)
    line_ids = fields.One2many(
        'account.move.line', 'om_tds_challan_id', string='Deductions',
        help="Journal items of the tax deducted or collected that this challan paid.")
    allocated_amount = fields.Monetary(string='Allocated', compute='_compute_allocation', store=True)
    unallocated_amount = fields.Monetary(string='Unallocated', compute='_compute_allocation', store=True)
    deduction_count = fields.Integer(compute='_compute_allocation', store=True)
    move_id = fields.Many2one(
        'account.move', string='Payment Entry', copy=False, check_company=True, index='btree_not_null',
        help="Journal entry of the payment to the government (debit of the TDS/TCS payable accounts).")
    paid_in_books = fields.Monetary(compute='_compute_paid_in_books', string='Paid in the Books')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft', tracking=True)

    _serial_uniq = models.Constraint(
        'unique (company_id, bsr_code, date, serial)',
        'A challan with this BSR code, date and serial number already exists.',
    )

    @api.depends('bsr_code', 'date', 'serial')
    def _compute_name(self):
        for challan in self:
            challan.name = '%s / %s / %s' % (challan.bsr_code or '', challan.date and challan.date.strftime('%d-%m-%Y')
                                             or '', challan.serial or '')

    @api.depends('tax_amount', 'surcharge_amount', 'cess_amount', 'interest_amount', 'fee_amount', 'other_amount')
    def _compute_total_amount(self):
        for challan in self:
            challan.total_amount = sum((challan.tax_amount, challan.surcharge_amount, challan.cess_amount,
                                        challan.interest_amount, challan.fee_amount, challan.other_amount))

    @api.depends('line_ids.balance', 'tax_amount', 'surcharge_amount', 'cess_amount', 'kind')
    def _compute_allocation(self):
        for challan in self:
            challan.allocated_amount = sum(challan._om_line_tax(line) for line in challan.line_ids)
            challan.unallocated_amount = challan.tax_amount + challan.surcharge_amount + challan.cess_amount \
                - challan.allocated_amount
            challan.deduction_count = len(challan.line_ids)

    @api.depends('move_id.line_ids.debit')
    def _compute_paid_in_books(self):
        for challan in self:
            accounts = challan._om_payable_accounts()
            challan.paid_in_books = sum(challan.move_id.line_ids.filtered(
                lambda line: line.account_id in accounts).mapped('debit'))

    @api.constrains('bsr_code', 'serial')
    def _check_numbers(self):
        for challan in self:
            if not (challan.bsr_code or '').isdigit() or len(challan.bsr_code) != 7:
                raise ValidationError(self.env._("The BSR code has seven digits."))
            if not (challan.serial or '').isdigit() or len(challan.serial) > 5:
                raise ValidationError(self.env._("The challan serial number has up to five digits."))

    @api.constrains('line_ids')
    def _check_lines(self):
        for challan in self:
            wrong = challan.line_ids.filtered(lambda line: line.tax_line_id.om_tds_section_id.kind != challan.kind)
            if wrong:
                raise ValidationError(self.env._("Only journal items of the %s taxes can be allocated to this "
                                                 "challan.", challan.kind.upper()))

    def _om_line_tax(self, line):
        """ Tax of a deduction (purchase TDS is a credit) or a collection (sale TCS is a credit too). """
        return -line.balance

    def _om_payable_accounts(self):
        self.ensure_one()
        taxes = self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', 'child_of', self.company_id.root_id.id),
            ('om_tds_section_id.kind', '=', self.kind),
            ('type_tax_use', '=', 'purchase' if self.kind == 'tds' else 'sale'),
        ])
        return (taxes.invoice_repartition_line_ids | taxes.refund_repartition_line_ids).account_id

    def _om_unallocated_domain(self):
        self.ensure_one()
        domain = self.env['account.move.line']._om_tds_deduction_domain(self.company_id, self.kind) + [
            ('om_tds_challan_id', '=', False),
            ('date', '<=', self.date),
        ]
        if self.section_id:
            domain.append(('tax_line_id.om_tds_section_id', 'in', self.section_id._family().ids))
        return domain

    def action_allocate(self):
        """ Allocate the oldest deductions not yet deposited, up to the tax of the challan. """
        for challan in self:
            room = challan.unallocated_amount
            lines = self.env['account.move.line'].search(challan._om_unallocated_domain(), order='date, id')
            chosen = self.env['account.move.line']
            for line in lines:
                tax = challan._om_line_tax(line)
                if tax <= 0.0:
                    continue
                if tax <= room + ALLOCATION_TOLERANCE:
                    chosen |= line
                    room -= tax
                if room <= ALLOCATION_TOLERANCE:
                    break
            if chosen:
                challan.line_ids = [Command.link(line.id) for line in chosen]
        return True

    def action_unallocate(self):
        self.line_ids = [Command.clear()]
        return True

    def action_done(self):
        for challan in self:
            if challan.currency_id.compare_amounts(abs(challan.unallocated_amount), ALLOCATION_TOLERANCE) > 0:
                raise UserError(self.env._("Allocate the deductions of the challan first: %s is not allocated.",
                                           challan.unallocated_amount))
        self.state = 'done'

    def action_draft(self):
        self.state = 'draft'

    def action_create_payment_entry(self):
        """ Journal entry of the deposit: debit of the TDS/TCS payable accounts of the allocated deductions (and
        the interest/fee account), credit of the bank account. """
        self.ensure_one()
        if self.move_id:
            raise UserError(self.env._("This challan already has a payment entry."))
        if not self.line_ids:
            raise UserError(self.env._("Allocate the deductions of the challan first."))
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id), ('type', '=', 'bank')], limit=1)
        if not journal.default_account_id:
            raise UserError(self.env._("A bank journal with an account is needed."))
        lines = []
        for account, items in self.line_ids.grouped('account_id').items():
            lines.append(Command.create({
                'name': self.env._("TDS/TCS deposit %s", self.name), 'account_id': account.id,
                'balance': sum(self._om_line_tax(line) for line in items),
            }))
        extra = self.interest_amount + self.fee_amount + self.other_amount
        rounding = self.tax_amount + self.surcharge_amount + self.cess_amount - self.allocated_amount
        if extra or rounding:
            account = self.company_id.om_tds_interest_account_id
            if not account:
                raise UserError(self.env._("Set the TDS interest and fee account in the settings."))
            lines.append(Command.create({
                'name': self.env._("Interest, fee and others %s", self.name), 'account_id': account.id,
                'balance': extra + rounding,
            }))
        lines.append(Command.create({
            'name': self.env._("TDS/TCS deposit %s", self.name), 'account_id': journal.default_account_id.id,
            'balance': -self.total_amount,
        }))
        self.move_id = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': self.date, 'company_id': self.company_id.id,
            'ref': self.env._("Challan %s", self.name), 'line_ids': lines,
        })
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.move_id.id,
            'view_mode': 'form',
        }

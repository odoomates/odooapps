from odoo import _, api, fields, models
from odoo.tools import format_date

from . import msme_rules


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_msme_type = fields.Selection(
        [('micro', 'Micro'), ('small', 'Small'), ('medium', 'Medium')], string="MSME Type",
        compute='_compute_om_msme', store=True)
    om_msme_applicable = fields.Boolean(
        string="MSME Bill", compute='_compute_om_msme', store=True,
        help="Vendor bill of a supplier registered as an MSME, accepted on or after the date its registration is "
             "valid from.")
    om_msme_covered = fields.Boolean(
        string="MSMED Act Applies", compute='_compute_om_msme', store=True,
        help="Bill of a micro or small enterprise that is not a trader: the payment limit of section 15, the "
             "interest of section 16, section 43B(h) and MSME Form 1 apply.")
    om_msme_acceptance_date = fields.Date(
        string="MSME Acceptance Date", copy=False,
        help="Day the goods or services were accepted (or deemed accepted on delivery). The payment limit counts "
             "from this day; leave empty to use the bill date.")
    om_msme_start_date = fields.Date(
        string="MSME Limit From", compute='_compute_om_msme_due_date', store=True)
    om_msme_agreed_days = fields.Integer(
        string="MSME Agreed Days", compute='_compute_om_msme_agreed_days', store=True, readonly=False,
        help="Payment days agreed in writing (at most 45); 0 without agreement: due 15 days after acceptance.")
    om_msme_due_date = fields.Date(
        string="MSME Due Date", compute='_compute_om_msme_due_date', store=True,
        help="Last day of payment under section 15 of the MSMED Act.")
    om_msme_paid_date = fields.Date(string="MSME Paid On", compute='_compute_om_msme_paid', store=True)
    om_msme_payment_status = fields.Selection(
        [('open', 'Open'), ('paid_on_time', 'Paid Within Limit'), ('paid_late', 'Paid Late')],
        string="MSME Payment", compute='_compute_om_msme_paid', store=True)
    om_msme_days_overdue = fields.Integer(string="MSME Days Overdue", compute='_compute_om_msme_alert')
    om_msme_days_left = fields.Integer(string="MSME Days Left", compute='_compute_om_msme_alert')
    om_msme_alert = fields.Selection(
        [('near', 'Due Soon'), ('overdue', 'Overdue'), ('terms', 'Terms Beyond Limit')],
        string="MSME Alert", compute='_compute_om_msme_alert')
    om_msme_delay_reason = fields.Char(
        string="MSME Delay Reason", copy=False, help="Reason of the delay, reported in MSME Form 1.")

    @api.depends('move_type', 'country_code', 'invoice_date', 'date', 'om_msme_acceptance_date',
                 'commercial_partner_id.l10n_in_pan_entity_id.msme_type',
                 'commercial_partner_id.l10n_in_pan_entity_id.om_msme_activity',
                 'commercial_partner_id.l10n_in_pan_entity_id.om_msme_valid_from')
    def _compute_om_msme(self):
        for move in self:
            vendor = move.commercial_partner_id
            entity = vendor.l10n_in_pan_entity_id
            start = move.om_msme_acceptance_date or move.invoice_date or move.date
            applicable = bool(
                move.move_type == 'in_invoice' and move.country_code == 'IN' and entity.msme_type
                and (not entity.om_msme_valid_from or (start and start >= entity.om_msme_valid_from)))
            move.om_msme_applicable = applicable
            move.om_msme_type = entity.msme_type if applicable else False
            move.om_msme_covered = applicable and vendor.om_msme_covered

    @api.depends('partner_id', 'move_type')
    def _compute_om_msme_agreed_days(self):
        for move in self:
            if move.move_type == 'in_invoice':
                move.om_msme_agreed_days = move.partner_id.commercial_partner_id.om_msme_agreed_days
            else:
                move.om_msme_agreed_days = 0

    @api.depends('om_msme_applicable', 'om_msme_acceptance_date', 'invoice_date', 'date', 'om_msme_agreed_days')
    def _compute_om_msme_due_date(self):
        for move in self:
            if move.om_msme_applicable:
                start = move.om_msme_acceptance_date or move.invoice_date or move.date
                move.om_msme_start_date = start
                move.om_msme_due_date = msme_rules.due_date(start, move.om_msme_agreed_days)
            else:
                move.om_msme_start_date = False
                move.om_msme_due_date = False

    @api.depends('om_msme_applicable', 'om_msme_due_date', 'state', 'payment_state', 'amount_residual')
    def _compute_om_msme_paid(self):
        for move in self:
            if not move.om_msme_applicable or move.state != 'posted':
                move.om_msme_paid_date = False
                move.om_msme_payment_status = False
                continue
            amount, settlements = move._om_msme_settlements()
            paid = msme_rules.paid_date(amount, settlements, move.company_currency_id.rounding / 2) \
                if amount and move.currency_id.is_zero(move.amount_residual) else False
            if not paid and amount and move.currency_id.is_zero(move.amount_residual) and settlements:
                paid = settlements[-1][0]
            move.om_msme_paid_date = paid
            if not paid:
                move.om_msme_payment_status = 'open'
            elif paid <= move.om_msme_due_date:
                move.om_msme_payment_status = 'paid_on_time'
            else:
                move.om_msme_payment_status = 'paid_late'

    @api.depends('om_msme_covered', 'om_msme_due_date', 'om_msme_paid_date', 'om_msme_payment_status',
                 'invoice_date_due', 'state')
    def _compute_om_msme_alert(self):
        today = fields.Date.context_today(self)
        for move in self:
            move.om_msme_days_overdue = 0
            move.om_msme_days_left = 0
            move.om_msme_alert = False
            due = move.om_msme_due_date
            if not move.om_msme_covered or not due or move.state == 'cancel':
                continue
            end = move.om_msme_paid_date or today
            move.om_msme_days_overdue = max((end - due).days, 0)
            if move.om_msme_payment_status in ('paid_on_time', 'paid_late'):
                continue
            move.om_msme_days_left = max((due - today).days, 0)
            if today > due:
                move.om_msme_alert = 'overdue'
            elif (due - today).days <= move.company_id.om_msme_warning_days:
                move.om_msme_alert = 'near'
            elif move.invoice_date_due and move.invoice_date_due > due:
                move.om_msme_alert = 'terms'

    def _om_msme_settlements(self):
        """(amount of the bill, [(date, amount settled)]) in the company currency, from the payable lines and
        their reconciliations (payments, credit notes, other entries). A payment made before the bill counts on
        the later date of the two."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: line.account_type == 'liability_payable')
        amount = -sum(lines.mapped('balance'))
        settlements = []
        for line in lines:
            for partial in line.matched_debit_ids:
                settlements.append((partial.max_date, partial.amount))
            for partial in line.matched_credit_ids:
                settlements.append((partial.max_date, -partial.amount))
        return amount, sorted(settlements)

    def _om_msme_interest(self, as_of, rate_at=None):
        """Interest of section 16 due on this bill at ``as_of``, in the company currency."""
        self.ensure_one()
        if not self.om_msme_covered or not self.om_msme_due_date or self.state != 'posted':
            return 0.0
        if rate_at is None:
            rate_at = self.env['om.l10n.in.msme.bank.rate']._om_rate_function()
        amount, settlements = self._om_msme_settlements()
        return self.company_currency_id.round(
            msme_rules.interest(amount, settlements, self.om_msme_due_date, as_of, rate_at))

    def _om_msme_warning_text(self, pay_date=None):
        """Short warning for an MSME bill near or past its payment limit, or paid on ``pay_date`` after it."""
        self.ensure_one()
        due = self.om_msme_due_date
        if not self.om_msme_covered or not due:
            return ''
        if pay_date:
            if pay_date <= due:
                return ''
            return _("%(bill)s: paid %(days)s days after the MSME limit of %(due)s. Interest under section 16 of "
                     "the MSMED Act is due, and an amount outstanding at a 31 March is deductible only in the year "
                     "it is paid (section 43B(h)).",
                     bill=self.name, days=(pay_date - due).days, due=format_date(self.env, due))
        today = fields.Date.context_today(self)
        if today > due:
            return _("%(bill)s: MSME limit of %(due)s passed %(days)s days ago.",
                     bill=self.name, due=format_date(self.env, due), days=(today - due).days)
        if (due - today).days <= self.company_id.om_msme_warning_days:
            return _("%(bill)s: MSME limit on %(due)s.", bill=self.name, due=format_date(self.env, due))
        return ''


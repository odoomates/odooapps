from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import msme_rules


class OmL10nInMsmeInterest(models.Model):
    _name = 'om.l10n.in.msme.interest'
    _inherit = ['om.l10n.in.msme.report', 'mail.thread']
    _description = 'MSME Interest on Late Payment'
    _order = 'date_to desc, id desc'

    year = fields.Integer(compute='_compute_year', store=True, required=False, default=None)
    date_to = fields.Date(string="Interest Up To", required=True, default=fields.Date.context_today)
    date_from = fields.Date(
        string="Bills From", help="Only the bills accepted on or after this date. Leave empty for all.")
    line_ids = fields.One2many('om.l10n.in.msme.interest.line', 'interest_id', string="Lines")
    amount_interest = fields.Monetary(string="Interest", compute='_compute_totals')
    amount_booked = fields.Monetary(string="Already Booked", compute='_compute_totals')
    amount_to_book = fields.Monetary(string="To Book", compute='_compute_totals')
    move_ids = fields.Many2many('account.move', string="Journal Entries", copy=False, readonly=True)

    @api.depends('date_to')
    def _compute_name(self):
        for report in self:
            report.name = _("MSME Interest %s", report.date_to) if report.date_to else False

    @api.depends('line_ids.interest', 'line_ids.booked')
    def _compute_totals(self):
        for report in self:
            report.amount_interest = sum(report.line_ids.mapped('interest'))
            report.amount_booked = sum(report.line_ids.mapped('booked'))
            report.amount_to_book = sum(report.line_ids.mapped('to_book'))

    @api.depends('date_to')
    def _compute_year(self):
        for report in self:
            report.year = msme_rules.financial_year(report.date_to)[1].year if report.date_to else 0

    def action_compute(self):
        self._om_check_draft()
        rate_at = self.env['om.l10n.in.msme.bank.rate']._om_rate_function()
        for report in self:
            domain = [('om_msme_covered', '=', True), ('om_msme_start_date', '<=', report.date_to),
                      ('om_msme_due_date', '<', report.date_to)]
            if report.date_from:
                domain.append(('om_msme_start_date', '>=', report.date_from))
            vals_list = []
            for bill in report._om_bills(domain):
                interest = bill._om_msme_interest(report.date_to, rate_at)
                if bill.company_currency_id.is_zero(interest):
                    continue
                amount, settlements = bill._om_msme_settlements()
                end = min(bill.om_msme_paid_date or report.date_to, report.date_to)
                vals_list.append({
                    'interest_id': report.id,
                    'move_id': bill.id,
                    'partner_id': bill.commercial_partner_id.id,
                    'due_date': bill.om_msme_due_date,
                    'payment_date': bill.om_msme_paid_date,
                    'days_late': (end - bill.om_msme_due_date).days,
                    'amount': amount,
                    'interest': interest,
                })
            report.line_ids.unlink()
            self.env['om.l10n.in.msme.interest.line'].create(vals_list)
            report.compute_date = fields.Datetime.now()
        return True

    def action_create_entry(self):
        """One journal entry (draft) for the interest not booked yet: expense against the payable of each
        supplier, each payable line linked to its bill."""
        self.ensure_one()
        company = self.company_id
        lines = self.line_ids.filtered(lambda line: not self.currency_id.is_zero(line.to_book))
        if not lines:
            raise UserError(_("All the interest of this report is already booked."))
        if not company.om_msme_interest_account_id:
            raise UserError(_("Set the MSME interest account in the Accounting settings first."))
        journal = company.om_msme_interest_journal_id or self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(company), ('type', '=', 'general')], limit=1)
        if not journal:
            raise UserError(_("Set the MSME interest journal in the Accounting settings first."))
        move_lines = []
        for line in lines:
            label = _("MSME interest (section 16) on %(bill)s", bill=line.move_id.name)
            payable = line.move_id.line_ids.filtered(lambda l: l.account_type == 'liability_payable')[:1].account_id \
                or line.partner_id.with_company(company).property_account_payable_id
            move_lines += [
                fields.Command.create({
                    'name': label, 'account_id': company.om_msme_interest_account_id.id,
                    'partner_id': line.partner_id.id, 'debit': line.to_book if line.to_book > 0 else 0.0,
                    'credit': -line.to_book if line.to_book < 0 else 0.0,
                }),
                fields.Command.create({
                    'name': label, 'account_id': payable.id, 'partner_id': line.partner_id.id,
                    'om_msme_interest_bill_id': line.move_id.id,
                    'credit': line.to_book if line.to_book > 0 else 0.0,
                    'debit': -line.to_book if line.to_book < 0 else 0.0,
                }),
            ]
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'company_id': company.id,
            'date': self.date_to,
            'ref': self.name,
            'line_ids': move_lines,
        })
        self.move_ids = [fields.Command.link(move.id)]
        self.line_ids.invalidate_recordset(['booked', 'to_book'])
        self.invalidate_recordset(['amount_booked', 'amount_to_book'])
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': move.id,
            'view_mode': 'form',
        }

    def action_view_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Journal Entries"),
            'res_model': 'account.move',
            'domain': [('id', 'in', self.move_ids.ids)],
            'view_mode': 'list,form',
        }

    def _om_xlsx_filename(self):
        return 'MSME_Interest_%s_%s.xlsx' % (self.company_id.name.replace(' ', '_'), self.date_to)

    def _om_xlsx_rows(self):
        headers = [_("Vendor"), _("Bill"), _("Bill Reference"), _("MSME Due Date"), _("Payment Date"),
                   _("Days Late"), _("Bill Amount"), _("Interest"), _("Already Booked"), _("To Book")]
        kinds = ['text'] * 3 + ['date', 'date', 'int'] + ['amount'] * 4
        rows = [[
            line.partner_id.name, line.move_id.name, line.move_id.ref or '', line.due_date, line.payment_date,
            line.days_late, line.amount, line.interest, line.booked, line.to_book,
        ] for line in self.line_ids]
        return _("MSME Interest"), headers, rows, kinds


class OmL10nInMsmeInterestLine(models.Model):
    _name = 'om.l10n.in.msme.interest.line'
    _description = 'MSME Interest Line'
    _order = 'due_date, id'

    interest_id = fields.Many2one('om.l10n.in.msme.interest', string="Interest Report", required=True,
                                  ondelete='cascade', index=True)
    company_id = fields.Many2one(related='interest_id.company_id', store=True)
    currency_id = fields.Many2one(related='interest_id.currency_id')
    move_id = fields.Many2one('account.move', string="Bill", required=True, ondelete='cascade')
    partner_id = fields.Many2one('res.partner', string="Vendor", required=True)
    due_date = fields.Date(string="MSME Due Date")
    payment_date = fields.Date(string="Payment Date")
    days_late = fields.Integer(string="Days Late")
    amount = fields.Monetary(string="Bill Amount")
    interest = fields.Monetary(string="Interest")
    booked = fields.Monetary(string="Already Booked", compute='_compute_booked')
    to_book = fields.Monetary(string="To Book", compute='_compute_booked')

    def _compute_booked(self):
        Line = self.env['account.move.line'].sudo()
        for line in self:
            booked = Line.search([
                ('om_msme_interest_bill_id', '=', line.move_id.id),
                ('parent_state', '!=', 'cancel'),
            ])
            line.booked = -sum(booked.mapped('balance'))
            line.to_book = line.interest - line.booked

from datetime import date, timedelta

from odoo import _, api, fields, models

from . import msme_rules


class OmL10nInMsmeDisallowance(models.Model):
    _name = 'om.l10n.in.msme.disallowance'
    _inherit = ['om.l10n.in.msme.report', 'mail.thread']
    _description = 'Section 43B(h) Disallowance'
    _order = 'year desc, id desc'

    show_excluded = fields.Boolean(
        string="List Excluded Suppliers",
        help="Also list the dues to medium enterprises and to traders, which section 43B(h) does not cover.")
    line_ids = fields.One2many('om.l10n.in.msme.disallowance.line', 'disallowance_id', string="Lines")
    amount_outstanding = fields.Monetary(string="Outstanding at Year End", compute='_compute_totals')
    amount_paid_in_time = fields.Monetary(string="Paid Within Limit", compute='_compute_totals')
    amount_pending = fields.Monetary(string="Not Due Yet", compute='_compute_totals')
    amount_disallowed = fields.Monetary(string="Disallowed", compute='_compute_totals')
    amount_allowed_now = fields.Monetary(string="Allowed This Year (Earlier Disallowance)",
                                         compute='_compute_totals')

    _company_year_uniq = models.Constraint('unique (company_id, year)',
                                           'A 43B(h) report already exists for this company and year.')

    @api.depends('year')
    def _compute_name(self):
        for report in self:
            report.name = _("43B(h) %s", self._fy_label(report.year)) if report.year else False

    @api.depends('line_ids.outstanding', 'line_ids.paid_in_time', 'line_ids.pending', 'line_ids.disallowed',
                 'line_ids.allowed_now', 'line_ids.status')
    def _compute_totals(self):
        for report in self:
            lines = report.line_ids.filtered(lambda line: line.status != 'excluded')
            report.amount_outstanding = sum(lines.mapped('outstanding'))
            report.amount_paid_in_time = sum(lines.mapped('paid_in_time'))
            report.amount_pending = sum(lines.mapped('pending'))
            report.amount_disallowed = sum(lines.mapped('disallowed'))
            report.amount_allowed_now = sum(lines.mapped('allowed_now'))

    def _om_period(self):
        self.ensure_one()
        return date(self.year - 1, 4, 1), date(self.year, 3, 31)

    def action_compute(self):
        self._om_check_draft()
        today = fields.Date.context_today(self)
        for report in self:
            start, end = report._om_period()
            vals_list = []
            # Bills of the year still owed at 31 March.
            for bill in report._om_bills([('date', '>=', start), ('date', '<=', end)]):
                amount, settlements = bill._om_msme_settlements()
                if msme_rules.outstanding_at(amount, settlements, end) <= 0.005:
                    continue
                if not bill.om_msme_covered:
                    if report.show_excluded:
                        vals = report._om_line_vals(bill, amount)
                        vals.update(status='excluded', outstanding=msme_rules.outstanding_at(amount, settlements, end),
                                    payment_date=bill.om_msme_paid_date)
                        vals_list.append(vals)
                    continue
                if end < msme_rules.SECTION_43BH_START:
                    continue
                split = msme_rules.section_43bh(amount, settlements, bill.om_msme_due_date, end, today)
                vals = report._om_line_vals(bill, amount)
                vals.update(split, payment_date=bill.om_msme_paid_date, status=report._om_status(split))
                vals_list.append(vals)
            # Bills of earlier years disallowed then and paid this year: deductible in this year.
            for bill in report._om_bills([('date', '<', start), ('date', '>=', msme_rules.SECTION_43BH_START),
                                          ('om_msme_covered', '=', True)]):
                amount, settlements = bill._om_msme_settlements()
                due = bill.om_msme_due_date
                paid = sum(value for when, value in settlements if start <= when <= end and when > due)
                if paid <= 0.005:
                    continue
                vals = report._om_line_vals(bill, amount)
                vals.update(allowed_now=paid, payment_date=bill.om_msme_paid_date, status='allowed_now',
                            outstanding=msme_rules.outstanding_at(amount, settlements, start - timedelta(days=1)))
                vals_list.append(vals)
            report.line_ids.unlink()
            self.env['om.l10n.in.msme.disallowance.line'].create(
                [dict(vals, disallowance_id=report.id) for vals in vals_list])
            report.compute_date = fields.Datetime.now()
        return True

    @api.model
    def _om_status(self, split):
        if split['pending'] > 0.005:
            return 'pending'
        if split['disallowed'] <= 0.005:
            return 'allowed'
        if split['paid_in_time'] > 0.005:
            return 'partly'
        return 'disallowed'

    def _om_line_vals(self, bill, amount):
        vendor = bill.commercial_partner_id
        return {
            'move_id': bill.id,
            'partner_id': bill.commercial_partner_id.id,
            'udyam_number': vendor.l10n_in_pan_entity_id.msme_number,
            'msme_type': vendor.l10n_in_pan_entity_id.msme_type,
            'msme_activity': vendor.l10n_in_pan_entity_id.om_msme_activity,
            'bill_date': bill.invoice_date,
            'acceptance_date': bill.om_msme_start_date,
            'due_date': bill.om_msme_due_date,
            'amount': amount,
            'amount_untaxed': -bill.amount_untaxed_signed,
        }

    def action_view_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_in_msme.action_msme_disallowance_line')
        action['domain'] = [('disallowance_id', '=', self.id)]
        action['context'] = {'search_default_group_status': 1}
        return action

    def _om_xlsx_filename(self):
        return '43Bh_%s_%s.xlsx' % (self.company_id.name.replace(' ', '_'), self._fy_label(self.year)[3:])

    def _om_xlsx_rows(self):
        status = dict(self.env['om.l10n.in.msme.disallowance.line']._fields['status']._description_selection(
            self.env))
        msme_type = dict(self.env['om.l10n.in.msme.disallowance.line']._fields['msme_type']._description_selection(
            self.env))
        headers = [_("Vendor"), _("PAN"), _("Udyam Number"), _("MSME Type"), _("Bill"), _("Bill Reference"),
                   _("Bill Date"), _("Acceptance Date"), _("MSME Due Date"), _("Payment Date"), _("Bill Amount"),
                   _("Untaxed Amount"), _("Outstanding at 31 March"), _("Paid Within Limit"), _("Not Due Yet"),
                   _("Disallowed"), _("Allowed This Year"), _("Status")]
        kinds = ['text'] * 6 + ['date'] * 4 + ['money'] * 3 + ['amount'] * 4 + ['text']
        rows = [[
            line.partner_id.name, line.partner_id._om_msme_pan(), line.udyam_number or '',
            msme_type.get(line.msme_type, ''), line.move_id.name, line.move_id.ref or '', line.bill_date,
            line.acceptance_date, line.due_date, line.payment_date, line.amount, line.amount_untaxed,
            line.outstanding, line.paid_in_time, line.pending, line.disallowed, line.allowed_now,
            status.get(line.status, ''),
        ] for line in self.line_ids]
        return _("Section 43B(h) %s", self._fy_label(self.year)), headers, rows, kinds


class OmL10nInMsmeDisallowanceLine(models.Model):
    _name = 'om.l10n.in.msme.disallowance.line'
    _description = 'Section 43B(h) Disallowance Line'
    _order = 'status, due_date, id'

    disallowance_id = fields.Many2one('om.l10n.in.msme.disallowance', string="43B(h) Report", required=True,
                                      ondelete='cascade', index=True)
    company_id = fields.Many2one(related='disallowance_id.company_id', store=True)
    currency_id = fields.Many2one(related='disallowance_id.currency_id')
    move_id = fields.Many2one('account.move', string="Bill", required=True, ondelete='cascade')
    partner_id = fields.Many2one('res.partner', string="Vendor", required=True)
    udyam_number = fields.Char(string="Udyam Number")
    msme_type = fields.Selection([('micro', 'Micro'), ('small', 'Small'), ('medium', 'Medium')], string="MSME Type")
    msme_activity = fields.Selection(
        [('manufacturing', 'Manufacturing'), ('services', 'Services'), ('trading', 'Trading')], string="Activity")
    bill_date = fields.Date(string="Bill Date")
    acceptance_date = fields.Date(string="Acceptance Date")
    due_date = fields.Date(string="MSME Due Date")
    payment_date = fields.Date(string="Payment Date")
    amount = fields.Monetary(string="Bill Amount")
    amount_untaxed = fields.Monetary(string="Untaxed Amount")
    outstanding = fields.Monetary(string="Outstanding at 31 March")
    paid_in_time = fields.Monetary(string="Paid Within Limit")
    pending = fields.Monetary(string="Not Due Yet")
    disallowed = fields.Monetary(string="Disallowed")
    allowed_now = fields.Monetary(string="Allowed This Year")
    status = fields.Selection([
        ('disallowed', 'Disallowed'),
        ('partly', 'Partly Disallowed'),
        ('pending', 'Not Due Yet'),
        ('allowed', 'Allowed'),
        ('allowed_now', 'Allowed This Year (Paid Late)'),
        ('excluded', 'Not Covered (Medium or Trader)'),
    ], string="Status", required=True)

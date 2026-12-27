from odoo import _, api, fields, models

from . import msme_rules


class OmL10nInMsmeForm1(models.Model):
    _name = 'om.l10n.in.msme.form1'
    _inherit = ['om.l10n.in.msme.report', 'mail.thread']
    _description = 'MSME Form 1'
    _order = 'year desc, half desc, id desc'

    half = fields.Selection([('h1', 'April - September'), ('h2', 'October - March')], string="Half Year",
                            required=True, default='h1')
    date_start = fields.Date(string="From", compute='_compute_dates')
    date_end = fields.Date(string="To", compute='_compute_dates')
    line_ids = fields.One2many('om.l10n.in.msme.form1.line', 'form1_id', string="Lines")
    amount_due = fields.Monetary(string="Amount Due", compute='_compute_amount_due')

    _company_period_uniq = models.Constraint('unique (company_id, year, half)',
                                             'MSME Form 1 already exists for this company and half year.')

    @api.depends('year', 'half')
    def _compute_name(self):
        for report in self:
            label = dict(self._fields['half']._description_selection(self.env)).get(report.half, '')
            report.name = _("MSME Form 1 %(year)s %(half)s", year=self._fy_label(report.year), half=label) \
                if report.year else False

    @api.depends('year', 'half')
    def _compute_dates(self):
        for report in self:
            if report.year and report.half:
                report.date_start, report.date_end = msme_rules.half_year(report.year, report.half)
            else:
                report.date_start = report.date_end = False

    @api.depends('line_ids.amount_due')
    def _compute_amount_due(self):
        for report in self:
            report.amount_due = sum(report.line_ids.mapped('amount_due'))

    def action_compute(self):
        """Dues to micro and small enterprises outstanding at the end of the half year more than 45 days after
        acceptance. Reasons typed on earlier lines are kept."""
        self._om_check_draft()
        for report in self:
            end = report.date_end
            reasons = {line.move_id.id: line.reason for line in report.line_ids if line.reason}
            vals_list = []
            for bill in report._om_bills([('om_msme_covered', '=', True), ('date', '<=', end)]):
                if (end - bill.om_msme_start_date).days <= msme_rules.FORM1_DAYS:
                    continue
                amount, settlements = bill._om_msme_settlements()
                due = msme_rules.outstanding_at(amount, settlements, end)
                if due <= 0.005:
                    continue
                vendor = bill.commercial_partner_id
                vals_list.append({
                    'form1_id': report.id,
                    'move_id': bill.id,
                    'partner_id': bill.commercial_partner_id.id,
                    'pan': vendor._om_msme_pan(),
                    'udyam_number': vendor.l10n_in_pan_entity_id.msme_number,
                    'msme_type': vendor.l10n_in_pan_entity_id.msme_type,
                    'acceptance_date': bill.om_msme_start_date,
                    'due_date': bill.om_msme_due_date,
                    'amount_due': due,
                    'days_outstanding': (end - bill.om_msme_start_date).days,
                    'reason': reasons.get(bill.id) or bill.om_msme_delay_reason or False,
                })
            report.line_ids.unlink()
            self.env['om.l10n.in.msme.form1.line'].create(vals_list)
            report.compute_date = fields.Datetime.now()
        return True

    def action_view_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_in_msme.action_msme_form1_line')
        action['domain'] = [('form1_id', '=', self.id)]
        return action

    def _om_xlsx_filename(self):
        return 'MSME_Form1_%s_%s_%s.xlsx' % (
            self.company_id.name.replace(' ', '_'), self._fy_label(self.year)[3:], self.half.upper())

    def _om_xlsx_rows(self):
        headers = [_("Name of the Supplier"), _("PAN of the Supplier"), _("Udyam Registration Number"),
                   _("Bill"), _("Bill Reference"), _("Date of Acceptance"), _("Date From Which Amount Is Due"),
                   _("Amount Due"), _("Days Outstanding"), _("Reason for the Delay")]
        kinds = ['text'] * 5 + ['date', 'date', 'amount', 'int', 'text']
        rows = [[
            line.partner_id.name, line.pan or '', line.udyam_number or '', line.move_id.name, line.move_id.ref or '',
            line.acceptance_date, line.due_date, line.amount_due, line.days_outstanding, line.reason or '',
        ] for line in self.line_ids]
        return _("MSME Form 1"), headers, rows, kinds


class OmL10nInMsmeForm1Line(models.Model):
    _name = 'om.l10n.in.msme.form1.line'
    _description = 'MSME Form 1 Line'
    _order = 'partner_id, due_date, id'

    form1_id = fields.Many2one('om.l10n.in.msme.form1', string="MSME Form 1", required=True, ondelete='cascade',
                               index=True)
    company_id = fields.Many2one(related='form1_id.company_id', store=True)
    currency_id = fields.Many2one(related='form1_id.currency_id')
    state = fields.Selection(related='form1_id.state')
    move_id = fields.Many2one('account.move', string="Bill", required=True, ondelete='cascade')
    partner_id = fields.Many2one('res.partner', string="Supplier", required=True)
    pan = fields.Char(string="PAN")
    udyam_number = fields.Char(string="Udyam Number")
    msme_type = fields.Selection([('micro', 'Micro'), ('small', 'Small'), ('medium', 'Medium')], string="MSME Type")
    acceptance_date = fields.Date(string="Acceptance Date")
    due_date = fields.Date(string="Due Since")
    amount_due = fields.Monetary(string="Amount Due")
    days_outstanding = fields.Integer(string="Days Outstanding")
    reason = fields.Char(string="Reason for the Delay")

    def write(self, vals):
        res = super().write(vals)
        if 'reason' in vals:
            # Keep the reason on the bill too, for the next half year.
            self.move_id.check_access('read')
            for line in self:
                line.move_id.sudo().om_msme_delay_reason = line.reason
        return res

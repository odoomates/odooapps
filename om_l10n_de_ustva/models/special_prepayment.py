from odoo import api, fields, models
from odoo.exceptions import UserError


class OmL10nDeUstvaSvz(models.Model):
    """The special advance payment of a year (Sondervorauszahlung, form USt 1 H) a monthly filer with the
    permanent extension registers and pays by 10 February: one eleventh of the advance payments of the previous
    year (§ 47 UStDV), deducted again in the December return (Kz 39)."""
    _name = 'om.l10n.de.ustva.svz'
    _description = 'German Special Advance Payment (Sondervorauszahlung)'
    _inherit = ['mail.thread']
    _order = 'year desc, id desc'
    _check_company_auto = True

    _year_uniq = models.Constraint(
        'UNIQUE(company_id, year)',
        "There is already a special advance payment of this company for this year.",
    )

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    tax_number = fields.Char(string='Tax Number (Steuernummer)', related='company_id.l10n_de_stnr')
    year = fields.Integer(string='Year', required=True,
                          default=lambda self: fields.Date.context_today(self).year)
    previous_total = fields.Monetary(
        string='Advance Payments of the Previous Year (Row 8)', tracking=True,
        help="The remaining advance payments of the previous year (Kz 83 of its returns) plus the special advance "
             "payment deducted in its December return. For a business started during the previous year, the "
             "total converted into a full year; started this year, the expected advance payments.")
    amount = fields.Monetary(
        string='Special Advance Payment (Kz 38)', compute='_compute_amount', store=True, readonly=False,
        tracking=True, help="One eleventh of row 8, in whole euros; zero when row 8 is a surplus.")
    state = fields.Selection([('draft', 'Draft'), ('sent', 'Sent')], string='Status', default='draft',
                             required=True, tracking=True)
    send_date = fields.Date(string='Sent On', copy=False, tracking=True)
    offset_requested = fields.Boolean(string='Offset Requested / Refund Assigned (Kz 29)')
    no_direct_debit = fields.Boolean(string='No SEPA Direct Debit This Time (Kz 26)')

    @api.depends('year')
    def _compute_name(self):
        for record in self:
            record.name = self.env._("Special Advance Payment %(year)s", year=record.year)

    @api.depends('previous_total')
    def _compute_amount(self):
        for record in self:
            record.amount = float(int(max(record.previous_total, 0.0) / 11.0))

    def _om_previous_returns(self):
        """The returns of the previous year, the last one of each period (a corrected return replaces the
        first)."""
        self.ensure_one()
        returns = self.env['om.l10n.de.ustva'].search([
            ('company_id', '=', self.company_id.id),
            ('date_from', '>=', '%s-01-01' % (self.year - 1)), ('date_to', '<=', '%s-12-31' % (self.year - 1)),
        ], order='date_from, is_correction, id')
        last = {}
        for record in returns:
            last[record.date_from] = record
        return self.env['om.l10n.de.ustva'].union(last.values())

    def action_compute(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("A special advance payment sent cannot be computed again."))
            returns = record._om_previous_returns()
            if not returns:
                raise UserError(self.env._(
                    "No VAT advance return of %(year)s: enter the advance payments of the previous year by hand.",
                    year=record.year - 1))
            # row 48 of each return: Kz 83 with the special advance payment deducted in December added back
            record.previous_total = sum(returns.mapped('advance'))
        return True

    def action_send(self):
        self.filtered(lambda record: record.state == 'draft').write(
            {'state': 'sent', 'send_date': fields.Date.context_today(self)})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def action_print(self):
        return self.env.ref('om_l10n_de_ustva.action_report_svz').report_action(self)

    def write(self, vals):
        locked = set(vals) - {'state', 'send_date', 'message_main_attachment_id'}
        if locked and any(record.state == 'sent' for record in self) and vals.get('state') != 'draft':
            raise UserError(self.env._("A special advance payment sent is locked: reset it to draft to change it."))
        return super().write(vals)

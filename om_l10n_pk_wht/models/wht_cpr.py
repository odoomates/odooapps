from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class OmL10nPkWhtCpr(models.Model):
    """A payment of income tax withheld to the government: the payment slip ID (PSID) made in IRIS and the computer
    payment receipt (CPR) of the bank, for one month and one payment code."""
    _name = 'om.l10n.pk.wht.cpr'
    _description = 'Pakistan Withholding Tax Payment (CPR)'
    _order = 'month desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='CPR No.', required=True, copy=False)
    psid = fields.Char(string='PSID', copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Date(string='Paid On', required=True, default=fields.Date.context_today)
    month = fields.Date(required=True, help="Any day of the month the tax was withheld in.",
                        default=lambda self: fields.Date.context_today(self) + relativedelta(months=-1, day=1))
    section_id = fields.Many2one('om.l10n.pk.wht.section', string='Section')
    payment_code = fields.Char(compute='_compute_payment_code', store=True, readonly=False, required=True,
                               precompute=True)
    amount = fields.Monetary(required=True)
    withheld = fields.Monetary(string='Withheld in the Month', compute='_compute_withheld',
                               help="The income tax withheld in the month under the payment code, from the books.")
    difference = fields.Monetary(compute='_compute_withheld')
    payment_move_id = fields.Many2one('account.move', string='Payment Entry', check_company=True,
                                      domain="[('state', '=', 'posted')]")
    note = fields.Text()

    @api.depends('section_id')
    def _compute_payment_code(self):
        for record in self:
            record.payment_code = record.section_id.payment_code or record.payment_code

    @api.depends('month', 'payment_code', 'amount', 'company_id')
    def _compute_withheld(self):
        MoveLine = self.env['account.move.line']
        for record in self:
            withheld = 0.0
            if record.month and record.payment_code:
                start = record.month + relativedelta(day=1)
                withheld = -sum(MoveLine.search([
                    ('company_id', '=', record.company_id.id), ('parent_state', '=', 'posted'),
                    ('date', '>=', start), ('date', '<', start + relativedelta(months=1)),
                    ('tax_line_id.om_pk_wht_section_id.payment_code', '=', record.payment_code),
                ]).mapped('balance'))
            record.withheld = withheld
            record.difference = record.amount - withheld

    def _compute_display_name(self):
        for record in self:
            record.display_name = '%s (%s)' % (record.name, record.payment_code or '') if record.payment_code \
                else record.name

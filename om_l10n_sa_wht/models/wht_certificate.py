from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .wht_common import CATEGORIES


class SaWhtCertificate(models.Model):
    _name = 'om.l10n.sa.wht.certificate'
    _description = 'Saudi WHT Certificate'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Number', required=True, copy=False, readonly=True, default='/')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Payee', required=True)
    return_id = fields.Many2one('om.l10n.sa.wht.return', string='Monthly Return', ondelete='set null',
                                check_company=True, index='btree_not_null')
    payment_move_id = fields.Many2one('account.move', string='Payment', check_company=True,
                                      help="Payment the certificate is issued for; empty for a whole month.")
    date = fields.Date(string='Issue Date', required=True, default=fields.Date.context_today)
    date_from = fields.Date(string='Period From', required=True)
    date_to = fields.Date(string='Period To', required=True)
    line_ids = fields.One2many('om.l10n.sa.wht.certificate.line', 'certificate_id', string='Payments')
    base_total = fields.Monetary(string='Amount Paid', compute='_compute_totals', store=True)
    tax_total = fields.Monetary(string='Tax Withheld', compute='_compute_totals', store=True)

    @api.depends('line_ids.base_amount', 'line_ids.tax_amount')
    def _compute_totals(self):
        for record in self:
            record.base_total = sum(record.line_ids.mapped('base_amount'))
            record.tax_total = sum(record.line_ids.mapped('tax_amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code(
                    'om.l10n.sa.wht.certificate') or '/'
        return super().create(vals_list)

    def unlink(self):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(_("The certificates of a filed return are kept."))
        return super().unlink()

    def action_print(self):
        return self.env.ref('om_l10n_sa_wht.action_report_wht_certificate').report_action(self)


class SaWhtCertificateLine(models.Model):
    _name = 'om.l10n.sa.wht.certificate.line'
    _description = 'Saudi WHT Certificate Line'
    _order = 'certificate_id, category, id'

    certificate_id = fields.Many2one('om.l10n.sa.wht.certificate', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='certificate_id.currency_id')
    category = fields.Selection(CATEGORIES, required=True)
    payment_date = fields.Date()
    base_amount = fields.Monetary(string='Amount Paid')
    tax_amount = fields.Monetary(string='Tax Withheld')
    rate = fields.Float(string='Rate (%)', compute='_compute_rate', digits=(16, 2))

    @api.depends('base_amount', 'tax_amount')
    def _compute_rate(self):
        for line in self:
            line.rate = 100.0 * line.tax_amount / line.base_amount if line.base_amount else 0.0

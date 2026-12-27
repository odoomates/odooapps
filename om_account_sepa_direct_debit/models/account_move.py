from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_sdd_mandate_id = fields.Many2one(
        'om.sdd.mandate', string='Direct Debit Mandate', compute='_compute_om_sdd_mandate_id',
        help="The active SEPA direct debit mandate of the customer: the invoice can be collected under it.")

    @api.depends('move_type', 'commercial_partner_id', 'company_id', 'currency_id')
    def _compute_om_sdd_mandate_id(self):
        invoices = self.filtered(lambda move: move.move_type == 'out_invoice' and move.commercial_partner_id
                                 and move.currency_id.name == 'EUR')
        # read as superuser: the invoice may be printed by users who do not manage the mandates
        mandates = self.env['om.sdd.mandate'].sudo().search([
            ('partner_id', 'in', invoices.commercial_partner_id.ids),
            ('company_id', 'in', invoices.company_id.ids),
            ('state', '=', 'active'),
        ], order='signature_date desc, id desc') if invoices else self.env['om.sdd.mandate']
        for move in self:
            move.om_sdd_mandate_id = move in invoices and mandates.filtered(
                lambda mandate: mandate.partner_id == move.commercial_partner_id
                and mandate.company_id == move.company_id)[:1]

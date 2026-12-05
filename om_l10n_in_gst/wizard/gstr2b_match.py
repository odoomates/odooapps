from odoo import api, fields, models


class Gstr2bMatch(models.TransientModel):
    _name = 'om.l10n.in.gstr2b.match'
    _description = 'Match a GSTR-2B Document with a Bill'

    line_id = fields.Many2one('om.l10n.in.gstr2b.line', string='Document', required=True)
    company_id = fields.Many2one(related='line_id.company_id')
    currency_id = fields.Many2one(related='line_id.currency_id')
    supplier_gstin = fields.Char(related='line_id.supplier_gstin')
    supplier_name = fields.Char(related='line_id.supplier_name')
    document_number = fields.Char(related='line_id.document_number')
    document_date = fields.Date(related='line_id.document_date')
    taxable_value = fields.Monetary(related='line_id.taxable_value')
    tax_total = fields.Monetary(related='line_id.tax_total')
    suggested_move_ids = fields.Many2many(related='line_id.suggested_move_ids')
    partner_id = fields.Many2one(related='line_id.partner_id')
    move_type = fields.Char(compute='_compute_move_type')
    move_id = fields.Many2one(
        'account.move', string='Bill', required=True,
        compute='_compute_move_id', store=True, readonly=False, precompute=True,
        domain="[('company_id', 'child_of', company_id), ('state', '=', 'posted'), ('move_type', '=', move_type)]")

    @api.depends('line_id')
    def _compute_move_type(self):
        for wizard in self:
            wizard.move_type = 'in_refund' if wizard.line_id.doc_type == 'credit' else 'in_invoice'

    @api.depends('line_id')
    def _compute_move_id(self):
        for wizard in self:
            wizard.move_id = wizard.line_id.move_id or wizard.line_id.suggested_move_ids[:1]

    def action_match(self):
        self.ensure_one()
        self.line_id._om_match_move(self.move_id)
        return {'type': 'ir.actions.act_window_close'}

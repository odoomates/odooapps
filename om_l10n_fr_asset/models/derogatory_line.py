from odoo import api, fields, models


class AccountAssetDerogatoryLine(models.Model):
    _name = 'account.asset.derogatory.line'
    _description = 'Derogatory Depreciation Line'
    _order = 'date, id'
    _check_company_auto = True

    asset_id = fields.Many2one('account.asset.asset', string='Asset', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='asset_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Currency')
    category_id = fields.Many2one(related='asset_id.category_id', store=True, string='Category')
    line_type = fields.Selection(
        [('year', 'Fiscal Year'), ('disposal', 'Disposal')], string='Type', required=True, default='year')
    date_from = fields.Date(string='From', required=True)
    date = fields.Date(string='To', required=True, help="Last day of the fiscal year, or the disposal date.")
    fiscal_amount = fields.Monetary(string='Fiscal Depreciation', help="Fiscal depreciation of the fiscal year.")
    fiscal_cumulative = fields.Monetary(string='Cumulative Fiscal')
    accounting_amount = fields.Monetary(string='Accounting Depreciation',
                                        help="Accounting depreciation of the fiscal year.")
    accounting_cumulative = fields.Monetary(string='Cumulative Accounting')
    amount = fields.Monetary(string='Change', help="Allowance (positive) or reversal (negative) of the year.")
    allowance = fields.Monetary(string='Allowance', compute='_compute_allowance', store=True,
                                help="Booked on the allowance account (6872).")
    reversal = fields.Monetary(string='Reversal', compute='_compute_allowance', store=True,
                               help="Booked on the reversal account (7872).")
    derogatory_balance = fields.Monetary(string='Derogatory Balance',
                                         help="Derogatory depreciation in the books at the end of the period (145).")
    move_id = fields.Many2one('account.move', string='Journal Entry', ondelete='set null', readonly=True,
                              index='btree_not_null')
    move_state = fields.Selection(related='move_id.state', string='Status')

    @api.depends('amount')
    def _compute_allowance(self):
        for line in self:
            line.allowance = max(line.amount, 0.0)
            line.reversal = max(-line.amount, 0.0)

    def action_open_move(self):
        self.ensure_one()
        return {
            'res_model': 'account.move',
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': self.move_id.id,
        }

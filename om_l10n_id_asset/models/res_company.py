from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_id_deferred_tax_rate = fields.Float(
        string='Deferred Tax Rate (%) (Indonesia)', digits=(16, 3), default=22.0,
        help="Corporate income tax rate used for the deferred tax on the difference between the book value and "
             "the fiscal value of the assets (22% general rate of art. 17 UU PPh).")
    om_id_deferred_tax_journal_id = fields.Many2one(
        'account.journal', string='Deferred Tax Journal (Indonesia)', check_company=True,
        domain="[('type', '=', 'general')]")
    om_id_deferred_tax_asset_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Asset Account (Indonesia)', check_company=True)
    om_id_deferred_tax_liability_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Liability Account (Indonesia)', check_company=True)
    om_id_deferred_tax_expense_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Expense Account (Indonesia)', check_company=True,
        help="Profit and loss account of the deferred tax charge or credit of the year.")

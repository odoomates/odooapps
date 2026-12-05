from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_in_additional_depreciation = fields.Boolean(
        string='Additional Depreciation',
        help="Claim the additional depreciation of section 32(1)(iia) on new plant and machinery of a manufacturing "
             "business. Not available to companies taxed under section 115BAA or 115BAB.")
    om_in_additional_rate = fields.Float(
        string='Additional Depreciation Rate (%)', digits=(16, 2), default=20.0,
        help="20% in general; 35% for some backward areas (proviso to section 32(1)(iia)).")
    om_in_deferred_tax_rate = fields.Float(
        string='Deferred Tax Rate (%)', digits=(16, 3), default=25.168,
        help="Tax rate used to compute the deferred tax on the difference between the book value and the "
             "written down value for tax, including surcharge and cess.")
    om_in_deferred_tax_journal_id = fields.Many2one(
        'account.journal', string='Deferred Tax Journal', check_company=True, domain="[('type', '=', 'general')]")
    om_in_deferred_tax_asset_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Asset Account', check_company=True)
    om_in_deferred_tax_liability_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Liability Account', check_company=True)
    om_in_deferred_tax_expense_account_id = fields.Many2one(
        'account.account', string='Deferred Tax Expense Account', check_company=True,
        help="Profit and loss account of the deferred tax charge or credit of the year.")

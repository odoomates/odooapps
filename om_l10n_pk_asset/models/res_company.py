from odoo import fields, models

MONTHS = [
    ('1', 'January'), ('2', 'February'), ('3', 'March'), ('4', 'April'), ('5', 'May'), ('6', 'June'),
    ('7', 'July'), ('8', 'August'), ('9', 'September'), ('10', 'October'), ('11', 'November'), ('12', 'December'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_pk_initial_allowance_rate = fields.Float(
        string='Initial Allowance Rate (%)', digits=(16, 2), default=25.0,
        help="Part II of the Third Schedule, section 23: 25% of the cost of eligible plant and machinery.")
    om_pk_first_year_allowance_rate = fields.Float(
        string='First Year Allowance Rate (%)', digits=(16, 2), default=90.0,
        help="Part II of the Third Schedule, section 23B: 90% of the cost of plant, machinery and equipment for the "
             "generation of alternate energy of an industrial undertaking owned and managed by a company.")
    om_pk_deferred_tax_rate = fields.Float(
        string='Pakistan Deferred Tax Rate (%)', digits=(16, 3), default=29.0,
        help="Tax rate used to compute the deferred tax on the difference between the book value and the tax "
             "written down value (29% is the rate of companies other than banking companies; add any other tax "
             "your auditor includes).")
    om_pk_deferred_tax_journal_id = fields.Many2one(
        'account.journal', string='Pakistan Deferred Tax Journal', check_company=True,
        domain="[('type', '=', 'general')]")
    om_pk_deferred_tax_liability_account_id = fields.Many2one(
        'account.account', string='Pakistan Deferred Tax Liability Account', check_company=True)
    om_pk_deferred_tax_asset_account_id = fields.Many2one(
        'account.account', string='Pakistan Deferred Tax Asset Account', check_company=True,
        help="Leave empty to book a deferred tax asset on the liability account (net presentation).")
    om_pk_deferred_tax_expense_account_id = fields.Many2one(
        'account.account', string='Pakistan Deferred Tax Expense Account', check_company=True,
        help="Profit and loss account of the deferred tax charge or credit of the year.")

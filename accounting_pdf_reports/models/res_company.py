from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # the last choices of the tax closing wizard, proposed again on the next closing
    om_tax_closing_journal_id = fields.Many2one(
        'account.journal', string='Tax Closing Journal', check_company=True, domain=[('type', '=', 'general')])
    om_tax_payable_account_id = fields.Many2one(
        'account.account', string='Tax Payable Account', check_company=True,
        help="Receives the tax owed for a closed period.")
    om_tax_receivable_account_id = fields.Many2one(
        'account.account', string='Tax Receivable Account', check_company=True,
        help="Receives the tax to be refunded for a closed period.")
    om_tax_carry_credit = fields.Boolean(
        string='Carry Forward the Tax Credit',
        help="A tax closing brings in the credit left on the Tax Receivable Account by the previous closings.")
    om_tax_closing_rounding = fields.Float(
        string='Round the Tax Due To', digits=(16, 4),
        help="The tax owed or to be refunded is rounded to this unit (1.0 for whole units), the difference going "
             "to the rounding accounts. 0 for no rounding.")
    om_tax_rounding_gain_account_id = fields.Many2one(
        'account.account', string='Tax Rounding Gain Account', check_company=True)
    om_tax_rounding_loss_account_id = fields.Many2one(
        'account.account', string='Tax Rounding Loss Account', check_company=True)

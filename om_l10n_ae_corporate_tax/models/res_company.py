from odoo import fields, models

# values marked here as not confirmed come from secondary sources (consultants' guides) and are settings so that
# they can be corrected without a new version of the module
UNCONFIRMED = " Not confirmed from an official source: check it with your tax adviser."


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_ae_ct_rate = fields.Float(string="Corporate Tax Rate (%)", default=9.0, digits=(16, 2))
    om_ae_ct_band = fields.Monetary(
        string="0 % Band", default=375000.0, currency_field='currency_id',
        help="Taxable income taxed at 0 % before the rate applies.")
    om_ae_ct_sbr_threshold = fields.Monetary(
        string="Small Business Relief: Revenue Limit", default=3000000.0, currency_field='currency_id',
        help="Revenue of the tax period (and of every earlier one) at or below which the Small Business Relief "
             "can be elected.")
    om_ae_ct_sbr_last_date = fields.Date(
        string="Small Business Relief: Last Period End", default='2026-12-31',
        help="The relief applies to tax periods ending on or before this date; empty for no end date."
             + UNCONFIRMED)
    om_ae_ct_loss_cap = fields.Float(
        string="Tax Losses: Share of Income (%)", default=75.0, digits=(16, 2),
        help="Tax losses brought forward are set off up to this share of the taxable income of the period."
             + UNCONFIRMED)
    om_ae_ct_interest_threshold = fields.Monetary(
        string="Interest Limitation: Safe Harbour", default=12000000.0, currency_field='currency_id',
        help="Net interest expenditure up to this amount is always deductible." + UNCONFIRMED)
    om_ae_ct_interest_percent = fields.Float(
        string="Interest Limitation: Share of Tax EBITDA (%)", default=30.0, digits=(16, 2),
        help="Net interest expenditure above the safe harbour is deductible up to this share of the tax EBITDA.")
    om_ae_ct_qfzp_percent = fields.Float(
        string="Free Zone De Minimis: Share of Revenue (%)", default=5.0, digits=(16, 2),
        help="A Qualifying Free Zone Person keeps the 0 % rate while its non-qualifying revenue stays at or below "
             "the lesser of this share of its revenue and the cap.")
    om_ae_ct_qfzp_cap = fields.Monetary(
        string="Free Zone De Minimis: Cap", default=5000000.0, currency_field='currency_id')
    om_ae_ct_tp_total = fields.Monetary(
        string="Related Parties: Total Threshold", default=40000000.0, currency_field='currency_id',
        help="Transactions with related parties and connected persons above which the disclosure form is "
             "filed." + UNCONFIRMED)
    om_ae_ct_tp_category = fields.Monetary(
        string="Related Parties: Category Threshold", default=4000000.0, currency_field='currency_id',
        help="Transactions of one category (income or expenses) with related parties above which they are "
             "disclosed." + UNCONFIRMED)
    om_ae_ct_tp_connected = fields.Monetary(
        string="Connected Persons: Threshold", default=500000.0, currency_field='currency_id',
        help="Payments to one connected person above which they are disclosed." + UNCONFIRMED)
    om_ae_ct_master_file_revenue = fields.Monetary(
        string="Master and Local File: Revenue", default=200000000.0, currency_field='currency_id',
        help="Revenue of the tax period from which a master file and a local file are kept." + UNCONFIRMED)
    om_ae_ct_expense_account_id = fields.Many2one(
        'account.account', string="Corporate Tax Expense Account", check_company=True,
        domain="[('account_type', 'in', ('expense', 'expense_other'))]",
        help="Debited by the corporate tax provision entry (440900 Income Tax in the UAE chart).")
    om_ae_ct_payable_account_id = fields.Many2one(
        'account.account', string="Corporate Tax Payable Account", check_company=True,
        domain="[('account_type', 'in', ('liability_current', 'liability_payable'))]",
        help="Credited by the corporate tax provision entry.")
    om_ae_ct_journal_id = fields.Many2one(
        'account.journal', string="Corporate Tax Journal", check_company=True, domain="[('type', '=', 'general')]",
        help="Journal of the corporate tax provision entry (the first miscellaneous journal when empty).")

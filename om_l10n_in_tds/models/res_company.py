from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_tds_rules_mode = fields.Selection([
        ('warn', 'Show a check on the bill'),
        ('auto', 'Apply when the bill is confirmed'),
    ], string='TDS Rules', default='warn', required=True,
        help="Thresholds, lower deduction certificates and the higher rate without PAN: shown as a check on draft "
             "bills (applied with a button), or applied automatically when a bill is posted.")
    om_tds_previous_turnover = fields.Monetary(
        string='Turnover of the Previous Year', currency_field='currency_id',
        help="Sections with a turnover condition (purchase of goods) apply only above their turnover limit.")
    om_tds_deductor_type = fields.Selection([
        ('A', 'Central Government'), ('S', 'State Government'), ('D', 'Statutory body (Central Govt.)'),
        ('E', 'Statutory body (State Govt.)'), ('G', 'Autonomous body (Central Govt.)'),
        ('H', 'Autonomous body (State Govt.)'), ('L', 'Local Authority (Central Govt.)'),
        ('N', 'Local Authority (State Govt.)'), ('K', 'Company'), ('M', 'Branch / Division of Company'),
        ('P', 'Association of Person (AOP)'), ('T', 'Association of Person (Trust)'),
        ('J', 'Artificial Juridical Person'), ('B', 'Body of Individuals'), ('Q', 'Individual/HUF'), ('F', 'Firm'),
    ], string='Deductor Type', default='K')
    om_tds_responsible_id = fields.Many2one(
        'res.partner', string='Person Responsible for TDS',
        help="Name, address, e-mail, mobile and PAN of the person responsible for deduction, for the statements.")
    om_tds_responsible_designation = fields.Char(string='Designation of the Person Responsible')
    om_tds_interest_account_id = fields.Many2one(
        'account.account', string='TDS Interest and Fee Account', check_company=True,
        help="Expense account for the interest, fee and other amounts paid with a challan.")

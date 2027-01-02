from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_cost_sheet_min_margin = fields.Float(
        string="Minimum Margin of Cost Sheets",
        help="A cost sheet with a lower margin (in % of the price) needs the approval of an administrator. "
             "0 asks only for the sheets sold at a loss.")
    om_cost_sheet_approver_id = fields.Many2one(
        'res.users', string="Approver of Cost Sheets", domain="[('share', '=', False)]",
        help="Gets an activity for each cost sheet to approve.")

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_cost_sheet_min_margin = fields.Float(related='company_id.om_cost_sheet_min_margin', readonly=False)
    om_cost_sheet_approver_id = fields.Many2one(related='company_id.om_cost_sheet_approver_id', readonly=False)

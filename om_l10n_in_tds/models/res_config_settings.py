from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_tds_rules_mode = fields.Selection(related='company_id.om_tds_rules_mode', readonly=False)
    om_tds_previous_turnover = fields.Monetary(related='company_id.om_tds_previous_turnover', readonly=False)
    om_tds_deductor_type = fields.Selection(related='company_id.om_tds_deductor_type', readonly=False)
    om_tds_responsible_id = fields.Many2one(related='company_id.om_tds_responsible_id', readonly=False)
    om_tds_responsible_designation = fields.Char(
        related='company_id.om_tds_responsible_designation', readonly=False)
    om_tds_interest_account_id = fields.Many2one(related='company_id.om_tds_interest_account_id', readonly=False)

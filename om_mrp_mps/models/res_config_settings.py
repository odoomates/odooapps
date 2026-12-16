from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_mps_period = fields.Selection(related='company_id.om_mps_period', readonly=False)
    om_mps_period_count = fields.Integer(related='company_id.om_mps_period_count', readonly=False)

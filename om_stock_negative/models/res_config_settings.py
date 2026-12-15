from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_negative_policy = fields.Selection(related='company_id.om_negative_policy', readonly=False, required=True)

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_cl_ppm_rate = fields.Float(related='company_id.om_cl_ppm_rate', readonly=False)

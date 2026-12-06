from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_de_zm_period = fields.Selection(related='company_id.om_de_zm_period', readonly=False)

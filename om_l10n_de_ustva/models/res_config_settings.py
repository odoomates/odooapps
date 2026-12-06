from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_de_ustva_extension = fields.Boolean(related='company_id.om_de_ustva_extension', readonly=False)

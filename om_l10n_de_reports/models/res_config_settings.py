from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_de_company_size = fields.Selection(related='company_id.om_de_company_size', readonly=False)
    om_de_pl_method = fields.Selection(related='company_id.om_de_pl_method', readonly=False)

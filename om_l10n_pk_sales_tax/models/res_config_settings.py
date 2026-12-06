from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_pk_strn = fields.Char(related='company_id.om_pk_strn', readonly=False)

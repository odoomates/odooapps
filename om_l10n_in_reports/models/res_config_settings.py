from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_in_division = fields.Selection(related='company_id.om_in_division', readonly=False)
    om_in_amount_unit = fields.Selection(related='company_id.om_in_amount_unit', readonly=False)

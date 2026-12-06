from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_tax_return_period = fields.Selection(related='company_id.om_tax_return_period', readonly=False)
    om_tax_return_first_month = fields.Selection(related='company_id.om_tax_return_first_month', readonly=False)

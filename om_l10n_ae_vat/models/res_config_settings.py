from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ae_vat_period = fields.Selection(related='company_id.om_ae_vat_period', readonly=False)
    om_ae_vat_first_month = fields.Selection(related='company_id.om_ae_vat_first_month', readonly=False)

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_uk_vat_flat_rate = fields.Boolean(related='company_id.om_uk_vat_flat_rate', readonly=False)
    om_uk_vat_flat_rate_percent = fields.Float(related='company_id.om_uk_vat_flat_rate_percent', readonly=False)

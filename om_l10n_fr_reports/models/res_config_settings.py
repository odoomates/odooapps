from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    fr_fiscal_closing_enabled = fields.Boolean(
        related='company_id.fr_fiscal_closing_enabled',
        readonly=False,
    )

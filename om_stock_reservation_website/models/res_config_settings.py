from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    website_om_reservation_hide_kept = fields.Boolean(
        related='website_id.om_reservation_hide_kept', readonly=False)

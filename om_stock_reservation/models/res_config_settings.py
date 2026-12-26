from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_reservation_hold_days = fields.Integer(related='company_id.om_reservation_hold_days', readonly=False)
    om_reservation_hold_days_max = fields.Integer(related='company_id.om_reservation_hold_days_max', readonly=False)
    om_reservation_hold_policy = fields.Selection(
        related='company_id.om_reservation_hold_policy', readonly=False, required=True)

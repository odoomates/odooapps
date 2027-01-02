from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_reservation_hold_days = fields.Integer(
        'Days to Hold Stock', default=3, required=True,
        help="Proposed end of a new hold, in days from now.")
    om_reservation_hold_days_max = fields.Integer(
        'Longest Hold', default=30, required=True,
        help="In days from now. Zero for no limit. Who may move reservations has no limit.")
    om_reservation_hold_policy = fields.Selection([
        ('warn', 'Warn'),
        ('block', 'Block'),
    ], 'Transfers That Take Held Stock', default='warn', required=True,
        help="When a transfer is validated with quantities entered by hand that are held for somebody else.\n"
             "Warn: the user sees who they are held for and can continue.\n"
             "Block: only a user who may move reservations can continue.")

    _om_reservation_hold_days_positive = models.Constraint(
        'CHECK(om_reservation_hold_days > 0 AND om_reservation_hold_days_max >= 0)',
        "The number of days of a hold must be positive.")

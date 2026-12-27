from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_appointment_max_per_hour = fields.Integer(
        string="Bookings per Hour from One Address",
        config_parameter='om_appointment.max_per_hour',
        default=30,
        help="Online bookings accepted in one hour from the same network address. 0: no limit.",
    )
    om_appointment_max_per_email = fields.Integer(
        string="Coming Bookings per Email",
        config_parameter='om_appointment.max_per_email',
        default=5,
        help="Online bookings still to come that one email address can have. 0: no limit.",
    )

from datetime import timedelta

from odoo import api, fields, models

KEEP_HOURS = 24


class OmAppointmentHit(models.Model):
    """Bookings sent from each address, kept for a day to stop floods."""

    _name = 'om.appointment.hit'
    _description = "Appointment Booking Sent"

    ip = fields.Char(required=True, index=True)

    @api.model
    def _is_flooding(self, ip):
        limit = int(self.env['ir.config_parameter'].sudo().get_param('om_appointment.max_per_hour', 30))
        if not limit or not ip:
            return False
        return (
            self.sudo().search_count(
                [
                    ('ip', '=', ip),
                    ('create_date', '>', fields.Datetime.now() - timedelta(hours=1)),
                ],
                limit=limit,
            )
            >= limit
        )

    @api.autovacuum
    def _gc_hits(self):
        self.sudo().search([('create_date', '<', fields.Datetime.now() - timedelta(hours=KEEP_HOURS))]).unlink()

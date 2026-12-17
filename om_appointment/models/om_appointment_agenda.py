from odoo import api, fields, models
from odoo.tools import SQL


class OmAppointmentAgenda(models.Model):
    """One row per person or resource that can be booked.

    Every booking updates the row of the person or resource it takes. Two visitors booking at the
    same moment therefore update the same row: the database lets one through and refuses the other
    with a serialization error, the server runs the second request again, and this time it sees
    the first booking."""

    _name = 'om.appointment.agenda'
    _description = "Appointment Agenda"
    _log_access = False

    user_id = fields.Many2one('res.users', ondelete='cascade', readonly=True)
    resource_id = fields.Many2one('om.appointment.resource', ondelete='cascade', readonly=True)
    revision = fields.Integer(readonly=True)

    _user_unique = models.UniqueIndex('(user_id) WHERE user_id IS NOT NULL')
    _resource_unique = models.UniqueIndex('(resource_id) WHERE resource_id IS NOT NULL')

    @api.model
    def _take(self, users, resources):
        """Take the agendas of these people and resources until the end of the transaction."""
        # always in the same order, so that two transactions never wait for each other
        for fname, records in (('user_id', users), ('resource_id', resources)):
            column = SQL.identifier(fname)
            for record_id in sorted(records.ids):
                self.env.cr.execute(
                    SQL(
                        "INSERT INTO om_appointment_agenda (%(column)s, revision) VALUES (%(id)s, 1) "
                        "ON CONFLICT (%(column)s) WHERE %(column)s IS NOT NULL "
                        "DO UPDATE SET revision = om_appointment_agenda.revision %% 1000000 + 1",
                        column=column,
                        id=record_id,
                    ),
                    log_exceptions=False,
                )

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    om_appointment_booking_count = fields.Integer(
        compute='_compute_om_appointment_booking_count', groups='om_appointment.group_appointment_user'
    )

    def _compute_om_appointment_booking_count(self):
        counts = dict(
            self.env['om.appointment.booking']._read_group(
                [
                    ('user_id', 'in', self.user_id.ids),
                    ('state', 'in', ('request', 'confirmed')),
                    ('stop', '>', fields.Datetime.now()),
                ],
                ['user_id'],
                ['__count'],
            )
        )
        for employee in self:
            employee.om_appointment_booking_count = counts.get(employee.user_id, 0)

    def action_view_om_appointment_bookings(self):
        self.ensure_one()
        return {
            **self.env['ir.actions.act_window']._for_xml_id('om_appointment.action_om_appointment_booking'),
            'domain': [('user_id', '=', self.user_id.id)],
            'context': {'search_default_upcoming': 1, 'default_user_id': self.user_id.id},
        }

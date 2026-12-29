from odoo import fields, http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal


class OmAppointmentPortal(CustomerPortal):
    def _get_om_appointment_domain(self):
        return [('partner_id', '=', request.env.user.partner_id.id)]

    def _prepare_portal_counter_values(self, counter):
        if counter == 'om_appointment_count':
            return (
                'om.appointment.booking',
                [
                    *self._get_om_appointment_domain(),
                    ('state', 'in', ('request', 'confirmed')),
                    ('stop', '>=', fields.Datetime.now()),
                ],
                'sudo',
            )
        return super()._prepare_portal_counter_values(counter)

    @http.route('/my/appointments', type='http', auth='user', website=True, methods=['GET'])
    def portal_my_appointments(self, **params):
        Booking = request.env['om.appointment.booking'].sudo()
        now = fields.Datetime.now()
        coming = Booking.search(
            [*self._get_om_appointment_domain(), ('stop', '>=', now), ('state', '!=', 'cancelled')], order='start'
        )
        past = Booking.search(
            [*self._get_om_appointment_domain(), '|', ('stop', '<', now), ('state', '=', 'cancelled')], limit=50
        )
        return request.render(
            'om_appointment.portal_my_appointments',
            {
                **self._prepare_portal_layout_values(),
                'page_name': 'om_appointments',
                'coming': coming,
                'past': past,
            },
        )

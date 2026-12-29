from odoo import http
from odoo.fields import Domain
from odoo.http import request

from odoo.addons.om_appointment.controllers.main import OmAppointment


class OmAppointmentWebsite(OmAppointment):
    def sitemap_types(env, rule, qs):
        AppointmentType = env['om.appointment.type'].sudo()
        for appointment_type in AppointmentType.search(
            AppointmentType._get_public_domain() & Domain('is_listed', '=', True),
            order='id',
        ):
            loc = f'/appointment/{appointment_type.slug}'
            if not qs or qs.lower() in loc:
                yield {'loc': loc}

    @http.route(sitemap=sitemap_types)
    def appointment_page(self, slug, **params):
        return super().appointment_page(slug, **params)

    def _page_response(self, booking, values):
        if not booking:
            values['main_object'] = values['appointment_type']
        return super()._page_response(booking, values)

    @http.route('/appointment/snippet/cards', type='http', auth='public', website=True, sitemap=False, methods=['GET'])
    def appointment_cards(self, type_id='', **params):
        """The cards of the building block: all the appointments listed, or one."""
        AppointmentType = request.env['om.appointment.type'].sudo()
        domain = (
            Domain('id', '=', int(type_id))
            if type_id.isdecimal() and len(type_id) < 10
            else Domain('is_listed', '=', True)
        )
        types = AppointmentType.search(AppointmentType._get_public_domain() & domain)
        if not types:
            return request.make_response('')
        return request.render('om_appointment.type_cards', {'types': types, 'embed': False})

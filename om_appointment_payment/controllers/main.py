from werkzeug.exceptions import Forbidden, NotFound

from odoo import fields, http
from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.om_appointment.controllers.main import OmAppointment
from odoo.addons.payment.controllers.portal import PaymentPortal


class OmAppointmentPay(OmAppointment):
    def _after_booking_url(self, booking, embed):
        if booking.state == 'payment' and not embed:
            return f'{self._get_booking_url(booking)}/pay'
        # inside another website, the page of the bank opens from a button, in its own tab
        return super()._after_booking_url(booking, embed)

    def _render_booking(self, booking, embed, message=None, is_new=False):
        if booking.state == 'payment' and not booking._is_on_hold():
            booking._release_hold()
        return super()._render_booking(booking, embed, message=message, is_new=is_new)


class OmAppointmentPaymentPortal(PaymentPortal):
    def _get_appointment_booking(self, token):
        booking = OmAppointment()._get_booking(token)
        if not booking:
            raise NotFound
        return booking

    def _is_own_booking(self, booking):
        """Whether the visitor is signed in as the customer. Anybody can type the email of a customer:
        the saved cards are only for the customer."""
        user = request.env.user
        return not user._is_public() and user.partner_id.id == booking.partner_id.id

    def _prepare_booking_form_values(self, booking):
        """The providers, payment methods and saved cards that can pay this booking."""
        report = {}
        partner_id, currency_id = booking.partner_id.id, booking.currency_id.id
        providers_sudo = (
            request.env['payment.provider']
            .sudo()
            ._get_compatible_providers(
                booking.company_id.id, partner_id, booking.amount, currency_id=currency_id, report=report
            )
        )
        return {
            'providers_sudo': providers_sudo,
            'payment_methods_sudo': request.env['payment.method']
            .sudo()
            ._get_compatible_payment_methods(providers_sudo.ids, partner_id, currency_id=currency_id, report=report),
            'tokens_sudo': request.env['payment.token'].sudo()._get_available_tokens(providers_sudo.ids, partner_id),
            'show_tokenize_input_mapping': self._compute_show_tokenize_input_mapping(providers_sudo),
            'availability_report': report,
        }

    @http.route(
        '/appointment/booking/<string:token>/pay',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['GET'],
    )
    def appointment_pay(self, token, **params):
        booking = self._get_appointment_booking(token)
        booking_url = f'/appointment/booking/{token}'
        if not booking._is_on_hold():
            return request.redirect(booking_url)
        own = self._is_own_booking(booking)
        values = self._prepare_booking_form_values(booking)
        if not own:
            values['tokens_sudo'] = request.env['payment.token'].sudo()
            values['show_tokenize_input_mapping'] = dict.fromkeys(values['show_tokenize_input_mapping'], False)
        response = request.render(
            'om_appointment_payment.page_pay',
            {
                **values,
                'booking': booking,
                'appointment_type': booking.type_id,
                'when': booking._appointment_when(),
                'booking_url': booking_url,
                'minutes_left': max(int((booking.hold_until - fields.Datetime.now()).total_seconds() // 60), 1),
                'res_company': booking.company_id,
                'reference_prefix': f'APPT{booking.id}',
                'amount': booking.amount,
                'currency': booking.currency_id,
                'partner_id': booking.partner_id.id,
                'transaction_route': f'{booking_url}/transaction',
                'landing_route': booking_url,
                'access_token': token,
            },
        )
        response.headers.extend(OmAppointment()._get_private_headers())
        return response

    @http.route('/appointment/booking/<string:token>/transaction', type='jsonrpc', auth='public', sitemap=False)
    def appointment_transaction(self, token, access_token=None, **kwargs):
        """Only what the customer chose comes from the browser: the amount is the one of the booking."""
        booking = self._get_appointment_booking(token)
        if not booking._is_on_hold():
            raise ValidationError(request.env._("The time is no longer held. Please book again."))
        self._validate_transaction_kwargs(kwargs)
        if not self._is_own_booking(booking):
            if kwargs.get('flow') == 'token':
                raise Forbidden
            kwargs['tokenization_requested'] = False
        kwargs.update(
            amount=booking.amount,
            currency_id=booking.currency_id.id,
            partner_id=booking.partner_id.id,
            landing_route=f'/appointment/booking/{token}',
            is_validation=False,
        )
        booking._payment_started()
        tx_sudo = self._create_transaction(
            reference_prefix=f'APPT{booking.id}',
            custom_create_values={'om_appointment_booking_id': booking.id},
            **kwargs,
        )
        return tx_sudo._get_processing_values()

    # the token of the booking is the secret that a CSRF token would be
    @http.route(
        '/appointment/booking/<string:token>/release',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['POST'],
        csrf=False,
    )
    def appointment_release(self, token, **post):
        """The customer wants another time: free this one now."""
        booking = self._get_appointment_booking(token)
        booking._release_hold()
        embed = '?embed=1' if post.get('embed') else ''
        return request.redirect(f'/appointment/{booking.type_id.slug}{embed}', code=303)

import re
from calendar import Calendar
from collections import Counter
from datetime import date, datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta
from werkzeug.urls import url_encode

from odoo import SUPERUSER_ID, fields, http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request
from odoo.tools import consteq, email_normalize, format_date, format_time
from odoo.tools.misc import get_lang, hash_sign, verify_hash_signed

from ..models.om_appointment_type import SlotTaken
from ..tools import localize

SLOT_FORMAT = '%Y-%m-%dT%H:%M'
FORM_HOURS = 4
PHONE = re.compile(r'^[\d\s()+./-]{5,30}$')
LINK = re.compile(r'://|www\.', re.IGNORECASE)
# the choices of the visitor that stay in the links of the page
PAGE_PARAMS = ('who', 'seats', 'tz', 'month', 'day', 'embed')


class OmAppointment(http.Controller):
    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    @http.route('/appointment', type='http', auth='public', website=True, sitemap=True, methods=['GET'])
    def appointment_list(self, **params):
        types = (
            request.env['om.appointment.type']
            .sudo()
            .search(request.env['om.appointment.type']._get_public_domain() & fields.Domain('is_listed', '=', True))
        )
        return request.render(
            'om_appointment.page_list',
            {
                'types': types,
                'embed': bool(params.get('embed')),
            },
        )

    @http.route('/appointment/<string:slug>', type='http', auth='public', website=True, sitemap=False, methods=['GET'])
    def appointment_page(self, slug, **params):
        appointment_type = self._get_type(slug)
        if not appointment_type:
            raise request.not_found()
        return self._render_page(appointment_type, params)

    # A page embedded in another website has no session, so there is nothing for a CSRF token to
    # protect. The session of a signed-in visitor is protected in `_get_visitor_error`.
    @http.route(
        '/appointment/<string:slug>/book',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['POST'],
        csrf=False,
    )
    def appointment_book(self, slug, **post):
        appointment_type = self._get_type(slug)
        if not appointment_type:
            raise request.not_found()
        values, answers, errors = self._read_form(appointment_type, post)
        params = {key: post[key] for key in PAGE_PARAMS if post.get(key)}
        if errors:
            return self._render_page(appointment_type, {**params, 'slot': post.get('slot')}, errors=errors, post=post)
        start = self._parse_slot(post.get('slot'))
        bookable = self._get_chosen(appointment_type, post.get('who'))
        try:
            if not start or bookable is False:
                raise SlotTaken(request.env._("This time cannot be booked. Please choose another one."))
            booking = self._get_bookings(appointment_type)._book_online(
                appointment_type,
                start,
                values,
                bookable=bookable,
                seats=self._parse_seats(appointment_type, post),
                answers=answers,
                partner=self._get_visitor_partner(values),
            )
        except UserError as error:
            return self._render_page(appointment_type, params, message=str(error))
        if not request.env.user._is_internal():
            request.env['om.appointment.hit'].sudo().create({'ip': request.httprequest.remote_addr})
        return request.redirect(self._after_booking_url(booking, bool(post.get('embed'))), code=303)

    @http.route(
        '/appointment/<string:slug>/avatar/<int:record_id>', type='http', auth='public', sitemap=False, methods=['GET']
    )
    def appointment_avatar(self, slug, record_id, **params):
        """The picture of somebody who can be booked, and of nobody else."""
        appointment_type = self._get_type(slug)
        record = appointment_type and appointment_type._get_bookable().filtered(lambda record: record.id == record_id)
        if not record:
            raise request.not_found()
        fname = 'avatar_128' if record._name == 'res.users' else 'image_256'
        return (
            request.env['ir.binary']
            ._get_image_stream_from(record, fname, width=128, height=128)
            .get_response(max_age=24 * 3600)
        )

    # ------------------------------------------------------------------
    # The customer's own booking, opened with its token
    # ------------------------------------------------------------------

    @http.route(
        '/appointment/booking/<string:token>', type='http', auth='public', website=True, sitemap=False, methods=['GET']
    )
    def booking_page(self, token, **params):
        booking = self._get_booking(token)
        if not booking:
            raise request.not_found()
        return self._render_booking(booking, bool(params.get('embed')), is_new=bool(params.get('new')))

    @http.route(
        '/appointment/booking/<string:token>/move',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['GET'],
    )
    def booking_move_page(self, token, **params):
        booking = self._get_booking(token)
        if not booking:
            raise request.not_found()
        if not booking._can_customer_change('move'):
            return self._render_booking(booking, bool(params.get('embed')))
        return self._render_page(booking.type_id, params, booking=booking)

    # the token of the booking is the secret that a CSRF token would be
    @http.route(
        '/appointment/booking/<string:token>/move/confirm',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['POST'],
        csrf=False,
    )
    def booking_move(self, token, **post):
        booking = self._get_booking(token)
        if not booking:
            raise request.not_found()
        Hit = request.env['om.appointment.hit'].sudo()
        params = {key: post[key] for key in PAGE_PARAMS if post.get(key)}
        if Hit._is_flooding(request.httprequest.remote_addr):
            return self._render_page(booking.type_id, params, booking=booking, message=self._flood_message())
        start = self._parse_slot(post.get('slot'))
        try:
            if not start:
                raise SlotTaken(request.env._("This time cannot be booked. Please choose another one."))
            booking._move_online(start)
        except SlotTaken as error:
            return self._render_page(booking.type_id, params, booking=booking, message=str(error))
        except UserError as error:
            return self._render_booking(booking, bool(post.get('embed')), message=str(error))
        Hit.create({'ip': request.httprequest.remote_addr})
        return request.redirect(self._get_booking_url(booking, bool(post.get('embed')), new=1), code=303)

    @http.route(
        '/appointment/booking/<string:token>/cancel',
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        methods=['POST'],
        csrf=False,
    )
    def booking_cancel(self, token, **post):
        booking = self._get_booking(token)
        if not booking:
            raise request.not_found()
        try:
            booking._cancel_online(post.get('reason'))
        except UserError as error:
            return self._render_booking(booking, bool(post.get('embed')), message=str(error))
        return request.redirect(self._get_booking_url(booking, bool(post.get('embed'))), code=303)

    @http.route('/appointment/booking/<string:token>/ics', type='http', auth='public', sitemap=False, methods=['GET'])
    def booking_ics(self, token, **params):
        booking = self._get_booking(token)
        content = booking and booking.state == 'confirmed' and booking._get_ics()
        if not content:
            raise request.not_found()
        return request.make_response(
            content,
            [
                ('Content-Type', 'text/calendar; charset=utf-8'),
                ('Content-Disposition', content_disposition('appointment.ics')),
                *self._get_private_headers(),
            ],
        )

    # ------------------------------------------------------------------
    # Reading what the visitor sent
    # ------------------------------------------------------------------

    def _get_type(self, slug):
        AppointmentType = request.env['om.appointment.type'].sudo()
        return AppointmentType.search(fields.Domain('slug', '=', slug) & AppointmentType._get_public_domain(), limit=1)

    def _get_bookings(self, appointment_type):
        # the system books, whoever the visitor is: nothing is written in the name of the public user
        return request.env['om.appointment.booking'].with_user(SUPERUSER_ID).with_company(appointment_type.company_id)

    def _get_booking(self, token):
        if not token or len(token) < 24:
            return None
        booking = request.env['om.appointment.booking'].sudo().search([('access_token', '=', token)], limit=1)
        if not booking or not consteq(booking.access_token, token):
            return None
        return self._get_bookings(booking.type_id).browse(booking.id)

    def _parse_slot(self, value):
        try:
            return datetime.strptime(value or '', SLOT_FORMAT)
        except ValueError:
            return None

    def _parse_day(self, value):
        try:
            return date.fromisoformat(value or '')
        except ValueError:
            return None

    def _parse_seats(self, appointment_type, params):
        choices = appointment_type._get_seats_choices()
        seats = params.get('seats') or ''
        return int(seats) if seats.isdecimal() and len(seats) < 5 and int(seats) in choices else 1

    def _get_chosen(self, appointment_type, who):
        """The person or resource in the address of the page.

        :return: ``None`` for anyone, ``False`` when it is not one that can be chosen
        """
        bookable = appointment_type._get_bookable()
        if appointment_type.assign_method != 'choose' or len(bookable) == 1 or who == 'any':
            return None
        chosen = bookable.filtered(lambda record: str(record.id) == who)
        return chosen or False

    def _read_form(self, appointment_type, post):
        """``(values, answers, errors)`` of the form; the errors by field name."""
        env = request.env
        values = {
            'contact_name': ' '.join((post.get('contact_name') or '').split())[:100],
            'email': (post.get('email') or '').strip()[:200],
            'phone': (post.get('phone') or '').strip(),
            'tz': appointment_type._get_page_tz(post.get('tz')),
            'lang': env.lang,
        }
        errors = {}
        # the name goes in the email to the customer: it cannot carry the link of somebody else
        if not values['contact_name'] or LINK.search(values['contact_name']):
            errors['contact_name'] = env._("Your name is needed.")
        if not email_normalize(values['email']):
            errors['email'] = env._("A valid email is needed for the confirmation.")
        if appointment_type.phone_required and not values['phone']:
            errors['phone'] = env._("A phone number is needed.")
        elif values['phone'] and not PHONE.match(values['phone']):
            errors['phone'] = env._("This phone number is not valid.")
        answers = []
        for question in appointment_type.question_ids:
            answer, error = question._read_answer(request.httprequest.form.getlist(f'question_{question.id}'))
            answers.append((question, answer))
            if error:
                errors[f'question_{question.id}'] = error
        if not errors:
            error = self._get_visitor_error(appointment_type, values, post)
            if error:
                errors['form'] = error
        return values, answers, errors

    def _get_visitor_error(self, appointment_type, values, post):
        """What stops robots and floods."""
        env = request.env
        expired = env._("The page was open for too long. Please confirm again.")
        # a field people do not see
        if post.get('company_website') or not self._check_form_token(appointment_type, post.get('form_token')):
            return expired
        if not env.user._is_public() and not request.validate_csrf(post.get('csrf_token')):
            return expired
        if env.user._is_internal():
            return False
        if env['om.appointment.hit']._is_flooding(request.httprequest.remote_addr):
            return self._flood_message()
        # once: a request run again after a conflict with another booking has the same captcha
        if not getattr(request, 'om_appointment_captcha', False):
            try:
                env['ir.http']._verify_request_recaptcha_token('om_appointment')
            except UserError as error:
                return str(error)
            request.om_appointment_captcha = True
        if env['om.appointment.booking']._has_too_many(values['email']):
            return env._("You already have several appointments to come. Move or cancel one of them, or contact us.")
        return False

    def _flood_message(self):
        return request.env._("Too many bookings were sent from your network. Please try again later, or contact us.")

    def _get_form_token(self, appointment_type):
        return hash_sign(request.env(su=True), 'om_appointment_form', appointment_type.id, expiration_hours=FORM_HOURS)

    def _check_form_token(self, appointment_type, token):
        try:
            return verify_hash_signed(request.env(su=True), 'om_appointment_form', token or '') == appointment_type.id
        except ValueError:
            return False

    def _get_visitor_partner(self, values):
        """The contact of a signed-in customer. A colleague who books for a customer is not the customer."""
        user = request.env.user
        if user._is_public():
            return None
        if user._is_internal() and email_normalize(values['email']) != user.email_normalized:
            return None
        return user.partner_id.with_user(SUPERUSER_ID)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _get_private_headers(self):
        # the address of these pages is a secret
        return [('Cache-Control', 'no-store'), ('Referrer-Policy', 'same-origin'), ('X-Robots-Tag', 'noindex')]

    def _get_booking_url(self, booking, embed=False, **params):
        params = {**params, **({'embed': 1} if embed else {})}
        return f'/appointment/booking/{booking.sudo().access_token}{"?" if params else ""}{url_encode(params)}'

    def _after_booking_url(self, booking, embed):
        return self._get_booking_url(booking, embed, new=1)

    def _render_booking(self, booking, embed, message=None, is_new=False):
        response = request.render(
            'om_appointment.page_booking',
            {
                'booking': booking,
                'appointment_type': booking.type_id,
                'when': booking._appointment_when(),
                'can_move': booking._can_customer_change('move'),
                'can_cancel': booking._can_customer_change('cancel'),
                'can_book_again': bool(self._get_type(booking.type_id.slug)),
                'is_past': booking.stop < fields.Datetime.now(),
                'google_url': self._get_google_url(booking),
                'booking_url': self._get_booking_url(booking).split('?')[0],
                'message': message,
                'is_new': is_new,
                'embed': embed,
            },
        )
        response.headers.extend(self._get_private_headers())
        return response

    def _get_google_url(self, booking):
        dates = '/'.join(value.strftime('%Y%m%dT%H%M%SZ') for value in (booking.start, booking.stop))
        return 'https://calendar.google.com/calendar/render?' + url_encode(
            {
                'action': 'TEMPLATE',
                'text': booking._get_customer_title(),
                'dates': dates,
                'location': booking.video_url or booking.type_id._get_place(),
            }
        )

    def _render_page(self, appointment_type, params, booking=None, errors=None, post=None, message=None):
        """The booking page: who, then the day and time, then the form."""
        bookable = appointment_type._get_bookable()
        tz = appointment_type._get_page_tz(booking.tz if booking and not params.get('tz') else params.get('tz'))
        if booking:
            base_url = f'{self._get_booking_url(booking).split("?")[0]}/move'
            chosen, who, seats = booking._get_move_bookable(), 'any', booking.seats
        else:
            base_url = f'/appointment/{appointment_type.slug}'
            who = params.get('who')
            chosen, seats = self._get_chosen(appointment_type, who), self._parse_seats(appointment_type, params)
        current = {key: params[key] for key in PAGE_PARAMS if params.get(key)}

        def page_url(**changes):
            values = {key: value for key, value in {**current, **changes}.items() if value}
            return f'{base_url}{"?" if values else ""}{url_encode(values)}'

        values = {
            'appointment_type': appointment_type,
            'booking': booking,
            'bookable': bookable,
            'can_choose': not booking and appointment_type.assign_method == 'choose' and len(bookable) > 1,
            'chosen': chosen or bookable.browse(),
            'who': who,
            'seats': seats,
            'seats_choices': [] if booking else appointment_type._get_seats_choices(),
            'tz': tz,
            'timezones': sorted(appointment_type._known_timezones())
            if appointment_type.location_type != 'address'
            else [],
            'tz_is_guess': appointment_type.location_type != 'address' and not params.get('tz') and not booking,
            'page_url': page_url,
            'embed': bool(params.get('embed')),
            'errors': errors or {},
            'post': post or {},
            'message': message,
            'user': request.env.user,
        }
        if chosen is False:
            return self._page_response(booking, {**values, 'step': 'who'})
        slot = self._parse_slot(params.get('slot'))
        if slot:
            free = appointment_type._get_slots(slot, slot + timedelta(microseconds=1), chosen, seats, booking)
            if slot in free:
                return self._page_response(
                    booking,
                    {
                        **values,
                        'step': 'confirm' if booking else 'form',
                        'slot': slot.strftime(SLOT_FORMAT),
                        'slot_label': self._format_slot(slot, appointment_type._get_duration(), tz),
                        'back_url': page_url(),
                        'form_token': self._get_form_token(appointment_type),
                    },
                )
            values['message'] = message or request.env._("This time is no longer free. Please choose another one.")
        return self._page_response(
            booking,
            {**values, 'step': 'time', **self._get_month_values(appointment_type, params, chosen, seats, tz, booking)},
        )

    def _page_response(self, booking, values):
        response = request.render('om_appointment.page_type', values)
        if booking:
            response.headers.extend(self._get_private_headers())
        return response

    def _format_slot(self, slot, duration, tz):
        env, tzinfo = request.env, pytz.timezone(tz)
        start, stop = (value.replace(tzinfo=pytz.utc).astimezone(tzinfo) for value in (slot, slot + duration))
        return {
            'day': format_date(env, start.date(), date_format='full'),
            'hours': ' - '.join(format_time(env, value.time(), time_format='short') for value in (start, stop)),
        }

    def _get_month_values(self, appointment_type, params, chosen, seats, tz, booking):
        """The free days of a month, and the free times of one of them, as the visitor reads them."""
        env, tzinfo = request.env, pytz.timezone(tz)
        horizon = appointment_type._get_horizon()
        first, last = (value.replace(tzinfo=pytz.utc).astimezone(tzinfo).date() for value in horizon)
        first_month, last_month = first.replace(day=1), last.replace(day=1)
        asked_day = self._parse_day(params.get('day'))
        asked = self._parse_day(f"{params.get('month')}-01") or (asked_day and asked_day.replace(day=1))
        month = min(max(asked or first_month, first_month), last_month)
        days = self._get_free_days(appointment_type, month, chosen, seats, tzinfo, booking)
        while not asked and not days and month < last_month:
            # open on the first month with a free time
            month += relativedelta(months=1)
            days = self._get_free_days(appointment_type, month, chosen, seats, tzinfo, booking)
        day = asked_day if asked_day in days else min(days, default=None)
        lang = get_lang(env)
        weeks = Calendar(int(lang.week_start) - 1).monthdatescalendar(month.year, month.month)
        return {
            'month': month,
            'month_label': format_date(env, month, date_format='LLLL y'),
            'weekdays': [format_date(env, weekday, date_format='ccc') for weekday in weeks[0]],
            'weeks': weeks,
            'free_days': days,
            'day': day,
            'day_label': day and format_date(env, day, date_format='full'),
            'times': self._format_times(days.get(day, []), tzinfo),
            'previous_month': month > first_month and (month - relativedelta(months=1)).strftime('%Y-%m'),
            'next_month': month < last_month and (month + relativedelta(months=1)).strftime('%Y-%m'),
            'format_day': lambda value: format_date(env, value, date_format='full'),
        }

    def _get_free_days(self, appointment_type, month, chosen, seats, tzinfo, booking):
        """``{day: [naive UTC start]}`` of a month, the days being those of the visitor."""
        start, stop = (
            localize(day, time.min, tzinfo).astimezone(pytz.utc).replace(tzinfo=None)
            for day in (month, month + relativedelta(months=1))
        )
        days = {}
        for slot in appointment_type._get_slots(start, stop, chosen, seats, booking):
            days.setdefault(slot.replace(tzinfo=pytz.utc).astimezone(tzinfo).date(), []).append(slot)
        return days

    def _format_times(self, slots, tzinfo):
        local = [slot.replace(tzinfo=pytz.utc).astimezone(tzinfo) for slot in slots]
        labels = [format_time(request.env, value.time(), time_format='short') for value in local]
        twice = Counter(labels)
        return [
            {
                'slot': slot.strftime(SLOT_FORMAT),
                # the hour that comes twice when the clocks go back
                'label': f'{label} ({value.strftime("%Z")})' if twice[label] > 1 else label,
            }
            for slot, value, label in zip(slots, local, labels, strict=True)
        ]

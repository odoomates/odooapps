from datetime import datetime

from freezegun import freeze_time
from lxml import html

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from .common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentPage(AppointmentCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self.url = f'/appointment/{self.type.slug}'
        self.question = self.env['om.appointment.question'].create(
            {
                'type_id': self.type.id,
                'name': "Subject",
                'question_type': 'select',
                'choices': "One\nTwo",
                'required': True,
            }
        )

    def _open(self, url, **params):
        response = self.url_open(url, params=params)
        return response, html.fromstring(response.text)

    def _post(self, slot='2026-03-03T08:00', free='2026-03-03T10:00', **values):
        """Open the form of a time, and send it with other values."""
        _response, page = self._open(self.url, slot=free, tz='Europe/Brussels')
        data = dict(page.xpath("//form[hasclass('o_om_appointment_form')]")[0].form_values())
        data.update(
            {
                'contact_name': "Carl",
                'email': 'carl@example.com',
                f'question_{self.question.id}': 'Two',
                'slot': slot,
                **values,
            }
        )
        return self.url_open(f'{self.url}/book', data=data)

    def _bookings(self):
        return self.env['om.appointment.booking'].search([('type_id', '=', self.type.id)])

    def _times(self, page):
        return [link.text_content().strip() for link in page.xpath("//a[hasclass('o_om_appointment_slot')]")]

    def test_book_move_cancel(self):
        response = self._post()
        booking = self._bookings()
        self.assertEqual(booking.state, 'confirmed')
        self.assertEqual(booking.answer_ids.value, 'Two')
        self.assertIn(booking.access_token, response.url)
        self.assertEqual(response.headers['Referrer-Policy'], 'same-origin')
        self.assertIn('no-store', response.headers['Cache-Control'])
        token_url = f'/appointment/booking/{booking.access_token}'
        self.assertIn(b'VCALENDAR', self.url_open(f'{token_url}/ics').content)
        self.assertEqual(
            self._times(self._open(f'{token_url}/move', day='2026-03-03')[1]), ['09:00 AM', '10:00 AM', '11:00 AM']
        )
        self.url_open(f'{token_url}/move/confirm', data={'slot': '2026-03-03T09:00'})
        self.assertEqual(booking.start, datetime(2026, 3, 3, 9))
        self.url_open(f'{token_url}/move/confirm', data={'slot': '2026-03-03T09:20'})
        self.assertEqual(booking.start, datetime(2026, 3, 3, 9), "not a time that is offered")
        self.assertEqual(self.url_open(f'{token_url}/cancel').status_code, 405, "opening a link never cancels")
        self.url_open(f'{token_url}/cancel', data={'reason': "Ill"})
        self.assertEqual(booking.state, 'cancelled')
        self.assertEqual(self.url_open(f'{token_url}/ics').status_code, 404)

    def test_time_zone_of_the_visitor(self):
        # 8:00, 9:00 and 10:00 in UTC
        _response, page = self._open(self.url, tz='America/New_York', day='2026-03-03')
        self.assertEqual(self._times(page), ['03:00 AM', '04:00 AM', '05:00 AM'])
        _response, page = self._open(self.url, tz='Asia/Tokyo', day='2026-03-03')
        self.assertEqual(self._times(page), ['05:00 PM', '06:00 PM', '07:00 PM'])
        # the evening before
        _response, page = self._open(self.url, tz='Pacific/Honolulu', day='2026-03-02')
        self.assertEqual(self._times(page), ['12:00 AM', '10:00 PM', '11:00 PM'])
        _response, page = self._open(self.url, tz='Nowhere/Land', day='2026-03-03')
        self.assertEqual(page.xpath("//*[hasclass('o_om_appointment')]")[0].get('data-tz'), 'Europe/Brussels')
        self.type.write({'location_type': 'address', 'location_id': self.company.partner_id.id})
        _response, page = self._open(self.url, tz='Asia/Tokyo', day='2026-03-03')
        self.assertEqual(
            page.xpath("//*[hasclass('o_om_appointment')]")[0].get('data-tz'),
            'Europe/Brussels',
            "at an address, the time of the place",
        )

    def test_hour_that_comes_twice(self):
        with freeze_time('2026-10-20 08:00:00'):
            self.type.write(
                {
                    'duration': 0.5,
                    'slot_step': 60,
                    'hour_ids': [Command.clear(), Command.create({'weekday': '6', 'hour_from': 1, 'hour_to': 4})],
                }
            )
            _response, page = self._open(self.url, tz='Europe/Brussels', day='2026-10-25')
            times = self._times(page)
        self.assertEqual([time[:8] for time in times], ['01:00 AM', '02:00 AM', '02:00 AM', '03:00 AM'])
        self.assertEqual(
            [len(time) > 8 for time in times], [False, True, True, False], "with the name of the time zone"
        )

    def test_refused_by_the_server(self):
        for values in (
            {'slot': '2026-03-03T08:10'},
            {'slot': '2026-02-24T08:00'},
            {'slot': '2026-03-07T08:00'},
            {'slot': 'x'},
            {'slot': '9999-12-31T23:59'},
            {'slot': ''},
            {'email': 'no'},
            {'contact_name': ''},
            {'contact_name': 'See http://spam.example.com'},
            {'phone': '<script>'},
            {f'question_{self.question.id}': 'Three'},
            {f'question_{self.question.id}': ''},
            {'form_token': ''},
            {'form_token': 'abcd'},
            {'company_website': 'spam'},
        ):
            response = self._post(**values)
            self.assertEqual(response.status_code, 200, values)
            self.assertFalse(self._bookings(), values)
        other = self.type.copy({'is_published': True})
        token = (
            html.fromstring(self.url_open(f'/appointment/{other.slug}', params={'slot': '2026-03-03T08:00'}).text)
            .xpath("//input[@name='form_token']")[0]
            .value
        )
        self._post(form_token=token)
        self.assertFalse(self._bookings(), "the token of another page")
        self._post()
        self.assertEqual(len(self._bookings()), 1)

    def test_strange_addresses(self):
        for params in (
            {'month': '9999-12'},
            {'month': '0001-01'},
            {'month': 'x'},
            {'day': '2026-02-31'},
            {'slot': '0001-01-01T00:00'},
            {'who': '-1'},
            {'seats': '99999999999'},
            {'tz': '../../etc/passwd'},
            {'seats': '²'},
        ):
            self.assertEqual(self.url_open(self.url, params=params).status_code, 200, params)

    def test_closed_page(self):
        self.type.is_published = False
        for path in (
            self.url,
            f'{self.url}/avatar/{self.anna.id}',
            '/appointment/booking/' + 'x' * 32,
            '/appointment/booking/x',
        ):
            self.assertEqual(self.url_open(path).status_code, 404, path)
        self.assertEqual(self.url_open(f'{self.url}/book', data={'slot': '2026-03-03T08:00'}).status_code, 404)

    def test_list(self):
        self.assertIn(self.url, self.url_open('/appointment').text)
        self.type.is_listed = False
        self.assertNotIn(self.url, self.url_open('/appointment').text)
        self.assertEqual(self.url_open(self.url).status_code, 200)

    def test_nothing_leaks(self):
        self.env['calendar.event'].create(
            {
                'name': "Secret Meeting",
                'start': '2026-03-03 08:00:00',
                'stop': '2026-03-03 09:00:00',
                'user_id': self.anna.id,
                'partner_ids': [Command.set(self.anna.partner_id.ids)],
            }
        )
        self.env['res.partner'].create(
            {'name': "Known Customer", 'email': 'carl@example.com', 'phone': '+32 111 22 33'}
        )
        self._book('2026-03-04 08:00:00', email='other@example.com')
        text = self.url_open(self.url, params={'day': '2026-03-03'}).text + self._post(slot='2026-03-03T09:00').text
        for secret in ("Secret", "Known Customer", '111 22 33', 'other@example.com', self.anna.email, self.ben.name):
            self.assertNotIn(secret, text)
        # only the pictures of those who can be booked
        self.assertEqual(self.url_open(f'{self.url}/avatar/{self.anna.id}').status_code, 200)
        self.assertEqual(self.url_open(f'{self.url}/avatar/{self.ben.id}').status_code, 404)

    def test_flood(self):
        self.env['om.appointment.hit'].search([]).unlink()
        params = self.env['ir.config_parameter']
        params.set_param('om_appointment.max_per_email', 1)
        self._post()
        self._post(slot='2026-03-03T09:00')
        self.assertEqual(len(self._bookings()), 1, "this email has enough")
        params.set_param('om_appointment.max_per_hour', 2)
        self._post(slot='2026-03-03T09:00', email='two@example.com')
        self._post(slot='2026-03-03T10:00', email='three@example.com')
        self.assertEqual(len(self._bookings()), 2, "this network has enough")
        self.env.cr.execute("UPDATE om_appointment_hit SET create_date = '2026-03-02 05:00:00'")
        self._post(slot='2026-03-03T10:00', email='three@example.com')
        self.assertEqual(len(self._bookings()), 3)

    def test_signed_in_customer(self):
        portal = self._create_new_portal_user()
        self.authenticate(portal.login, portal.login)
        self._post(csrf_token='wrong')
        self.assertFalse(self._bookings(), "another website cannot use the session")
        self._post()
        self.assertEqual(self._bookings().partner_id, portal.partner_id)
        self.assertIn(self._bookings().access_token, self.url_open('/my/appointments').text)

    def _create_new_portal_user(self):
        return self.env['res.users'].create(
            {
                'name': "Paula Portal",
                'login': 'appt_portal',
                'password': 'appt_portal',
                'email': 'paula@example.com',
                'group_ids': [Command.set(self.env.ref('base.group_portal').ids)],
            }
        )

    def test_colleague_books_for_a_customer(self):
        self.authenticate('appt_ben', 'appt_ben')
        self._post()
        self.assertEqual(self._bookings().partner_id.email, 'carl@example.com')

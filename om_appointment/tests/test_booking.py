from datetime import datetime

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.mail.tests.common import MailCase
from odoo.addons.om_appointment.models.om_appointment_type import SlotTaken

from .common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentBooking(AppointmentCommon, MailCase):
    def _subjects(self):
        return sorted((mail.email_to, mail.subject) for mail in self._new_mails)

    def test_meeting_and_emails(self):
        with self.mock_mail_gateway():
            booking = self._book('2026-03-03 08:00:00')
        event = booking.event_id
        self.assertEqual((event.start, event.stop), (datetime(2026, 3, 3, 8), datetime(2026, 3, 3, 9)))
        self.assertEqual(event.user_id, self.anna)
        self.assertEqual(event.partner_ids, self.anna.partner_id | booking.partner_id)
        self.assertEqual(set(event.attendee_ids.mapped('state')), {'accepted'})
        self.assertIn('/calendar/join_videocall/', event.videocall_location)
        self.assertEqual(event.alarm_ids, self.env.ref('om_appointment.alarm_email_1_day'))
        self.assertEqual(
            self._subjects(),
            [
                ('"Anna" <anna@staff.example.com>', 'New appointment: Carl Customer'),
                ('"Carl Customer" <customer@example.com>', 'Confirmed: Test Consultation - Anna'),
            ],
            "one email for each, and none of the invitations of the calendar",
        )
        self.assertEqual(booking.action_open_event()['res_id'], event.id)
        self.assertEqual(event.action_open_om_appointment()['res_id'], booking.id)
        customer_mail = self._new_mails.filtered(lambda mail: 'Carl' in mail.email_to)
        self.assertIn(booking.access_token, customer_mail.body_html)
        self.assertIn(b'BEGIN:VCALENDAR', customer_mail.attachment_ids.raw.content)

    def test_online_request(self):
        self.type.needs_approval = True
        with self.mock_mail_gateway():
            booking = self._book('2026-03-03 08:00:00')
        self.assertEqual(booking.state, 'request')
        self.assertFalse(booking.event_id)
        self.assertEqual(self._slots('2026-03-03'), ['09:00', '10:00'], "the time is held")
        self.assertEqual(
            [mail.subject for mail in self._new_mails.sorted('email_to')],
            ['Appointment to confirm: Carl Customer', 'Request received: Test Consultation - Anna'],
        )
        with self.mock_mail_gateway():
            booking.with_user(self.anna).action_confirm()
        self.assertEqual(booking.event_id.user_id, self.anna)
        self.assertEqual(self._new_mails.mapped('subject'), ['Confirmed: Test Consultation - Anna'])

    def test_refused_request(self):
        self.type.needs_approval = True
        booking = self._book('2026-03-03 08:00:00')
        with self.mock_mail_gateway():
            booking.with_user(self.anna).action_cancel()
        self.assertIn('cannot confirm', self._new_mails.body_html)
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])

    def test_customer_moves_and_cancels(self):
        booking = self._book('2026-03-03 08:00:00')
        uid = [line for line in booking._get_ics().splitlines() if line.startswith(b'UID')]
        with self.mock_mail_gateway():
            booking._move_online(datetime(2026, 3, 3, 9))
        self.assertEqual(booking.event_id.start, datetime(2026, 3, 3, 9))
        self.assertEqual(booking.event_id.stop, datetime(2026, 3, 3, 10))
        self.assertEqual(
            [mail.subject for mail in self._new_mails.sorted('email_to')],
            ['Appointment moved: Carl Customer', 'New time: Test Consultation - Anna'],
        )
        self.assertEqual([line for line in booking._get_ics().splitlines() if line.startswith(b'UID')], uid)
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '10:00'])
        self._book('2026-03-03 10:00:00', email='other@example.com')
        with self.assertRaises(SlotTaken):
            booking._move_online(datetime(2026, 3, 3, 10))
        with self.mock_mail_gateway():
            booking._cancel_online("Ill")
        self.assertEqual((booking.state, booking.cancelled_by, booking.cancel_reason), ('cancelled', 'customer', 'Ill'))
        self.assertFalse(booking.event_id.active)
        self.assertEqual(
            [mail.subject for mail in self._new_mails.sorted('email_to')],
            ['Appointment cancelled: Carl Customer', 'Cancelled: Test Consultation - Anna'],
        )
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00'])

    def test_limit_for_the_customer(self):
        self.type.change_limit = 24
        booking = self._book('2026-03-03 08:00:00')
        with freeze_time('2026-03-02 08:30:00'):
            with self.assertRaises(UserError):
                booking._cancel_online()
            with self.assertRaises(UserError):
                booking._move_online(datetime(2026, 3, 4, 8))
        self.type.allow_cancel = False
        with self.assertRaises(UserError):
            booking._cancel_online()
        booking._move_online(datetime(2026, 3, 4, 8))

    def test_team_moves_the_meeting(self):
        booking = self._book('2026-03-03 08:00:00')
        with self.mock_mail_gateway():
            booking.event_id.with_user(self.anna).write({'start': '2026-03-05 13:00:00', 'stop': '2026-03-05 13:30:00'})
        self.assertEqual((booking.start, booking.stop), (datetime(2026, 3, 5, 13), datetime(2026, 3, 5, 13, 30)))
        self.assertEqual(
            self._new_mails.mapped('subject'), ['New time: Test Consultation - Anna'], "one email, from the booking"
        )
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])

    def test_team_gives_the_meeting_away(self):
        booking = self._book('2026-03-03 08:00:00')
        booking.event_id.with_user(self.anna).write(
            {
                'user_id': self.ben.id,
                'partner_ids': [Command.unlink(self.anna.partner_id.id), Command.link(self.ben.partner_id.id)],
            }
        )
        self.assertEqual(booking.user_id, self.ben)
        booking.user_id = self.anna
        self.assertEqual(booking.event_id.user_id, self.anna)
        self.assertEqual(booking.event_id.partner_ids, self.anna.partner_id | booking.partner_id)

    def test_team_removes_the_meeting(self):
        archived, deleted = self._book('2026-03-03 08:00:00'), self._book('2026-03-03 09:00:00')
        with self.mock_mail_gateway():
            archived.event_id.with_user(self.anna).active = False
            deleted.event_id.with_user(self.anna).unlink()
        self.assertEqual((archived | deleted).mapped('state'), ['cancelled'] * 2)
        self.assertEqual((archived | deleted).mapped('cancelled_by'), ['team'] * 2)
        self.assertEqual(self._new_mails.mapped('subject'), ['Cancelled: Test Consultation - Anna'] * 2)
        self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'])

    def test_email_of_the_calendar_is_enough(self):
        booking = self._book('2026-03-03 08:00:00')
        wizard = (
            self.env['calendar.event.archive.or.unlink.wizard']
            .with_user(self.anna)
            .create({'calendar_event_id': booking.event_id.id})
        )
        with self.mock_mail_gateway():
            wizard.action_send_mail_and_archive()
        self.assertEqual(booking.state, 'cancelled')
        self.assertNotIn('Cancelled: Test Consultation - Anna', self._new_mails.mapped('subject'))

    def test_old_meeting_removed(self):
        booking = self._book('2026-03-03 08:00:00')
        with freeze_time('2026-04-01 08:00:00'):
            booking.action_done()
            booking.event_id.unlink()
        self.assertEqual(booking.state, 'done')

    def test_meeting_becomes_a_series(self):
        booking = self._book('2026-03-03 08:00:00')
        event = booking.event_id.with_user(self.anna)
        event.write({'recurrency': True, 'rrule_type_ui': 'weekly', 'tue': True, 'end_type': 'count', 'count': 3})
        event.write({'recurrence_update': 'all_events', 'location': "Here"})
        self.assertEqual(booking.state, 'confirmed')
        self.assertTrue(booking.event_id.active)
        self.assertEqual(booking.event_id.start, datetime(2026, 3, 3, 8))

    def test_series_is_moved_then_removed(self):
        booking = self._book('2026-03-03 08:00:00')
        event = booking.event_id.with_user(self.anna)
        event.write({'recurrency': True, 'rrule_type_ui': 'weekly', 'tue': True, 'end_type': 'count', 'count': 3})
        booking.event_id.with_user(self.anna).write(
            {'recurrence_update': 'all_events', 'start': '2026-03-03 12:00:00', 'stop': '2026-03-03 13:00:00'}
        )
        self.assertEqual((booking.state, booking.start), ('confirmed', datetime(2026, 3, 3, 12)))
        self.assertEqual(booking.event_id.start, booking.start)
        other = booking.event_id.recurrence_id.calendar_event_ids.filtered('active') - booking.event_id
        self.assertTrue(other)
        other[0].with_user(self.anna).active = False
        self.assertEqual(booking.state, 'confirmed', "another meeting of the series")
        booking.event_id.with_user(self.anna).write({'active': False, 'recurrence_update': 'self_only'})
        self.assertEqual(booking.state, 'cancelled')

    def test_restore(self):
        booking = self._book('2026-03-03 08:00:00')
        booking.action_cancel()
        booking.state = 'confirmed'
        self.assertTrue(booking.event_id.active)
        booking.action_cancel()
        self._book('2026-03-03 08:00:00', email='other@example.com')
        with self.assertRaises(UserError):
            booking.state = 'confirmed'

    def test_reminder(self):
        booking = self._book('2026-03-03 08:00:00')
        alarm = self.env.ref('om_appointment.alarm_email_1_day')
        with self.mock_mail_gateway():
            booking.event_id.attendee_ids._notify_attendees(alarm.mail_template_id, notify_author=True)
        self.assertEqual(self._new_mails.recipient_ids, booking.partner_id, "it holds the customer's link")
        self.assertIn(booking.access_token, self._new_mails.body_html)

    def test_customer_declines_the_invitation(self):
        booking = self._book('2026-03-03 08:00:00')
        booking.event_id.attendee_ids.filtered(lambda attendee: attendee.partner_id == booking.partner_id).do_decline()
        self.assertEqual(booking.state, 'confirmed')
        self.assertIn('answered no', booking.message_ids[0].body)

    def test_contact_is_never_a_colleague(self):
        booking = self._book('2026-03-03 08:00:00', email='BEN@staff.example.com')
        self.assertNotEqual(booking.partner_id, self.ben.partner_id)
        self.assertEqual(
            self._book('2026-03-03 09:00:00', email='ben@staff.example.com').partner_id, booking.partner_id
        )

    def test_contact_is_left_as_it_is(self):
        partner = self.env['res.partner'].create({'name': "Known", 'email': 'customer@example.com'})
        booking = self._book('2026-03-03 08:00:00')
        self.assertEqual(booking.partner_id, partner)
        self.assertEqual((partner.name, partner.phone, booking.contact_name), ("Known", False, "Carl Customer"))

    def test_room_meeting(self):
        appointment_type = self._room_type(location_type='address', location_id=self.company.partner_id.id)
        with self.mock_mail_gateway():
            booking = self._book('2026-03-03 08:00:00', appointment_type)
        self.assertEqual(booking.resource_id, self.room)
        self.assertEqual(booking.event_id.partner_ids, booking.partner_id)
        self.assertFalse(booking.event_id.videocall_location)
        self.assertIn('"Ben" <ben@staff.example.com>', self._new_mails.mapped('email_to'), "the responsible")

    def test_team_books_over(self):
        self._book('2026-03-03 08:00:00')
        booking = (
            self.env['om.appointment.booking']
            .with_user(self.anna)
            .create(
                {
                    'type_id': self.type.id,
                    'user_id': self.anna.id,
                    'start': '2026-03-03 08:30:00',
                    'partner_id': self.env['res.partner'].create({'name': "By Phone", 'email': 'phone@example.com'}).id,
                }
            )
        )
        self.assertTrue(booking.is_conflict, "a warning, not a refusal")
        self.assertEqual(booking.duration, 1)
        self.assertTrue(booking.event_id)

    def test_agenda_is_taken(self):
        agenda = self.env['om.appointment.agenda'].search([('user_id', '=', self.anna.id)])
        self._book('2026-03-03 08:00:00')
        first = agenda.search([('user_id', '=', self.anna.id)])
        self.env.invalidate_all()
        revision = first.revision
        self._book('2026-03-03 09:00:00')
        first.invalidate_recordset()
        self.assertGreater(first.revision, revision)

    def test_rights(self):
        mine, other = self._book('2026-03-03 08:00:00'), self.env['om.appointment.booking']
        self.type.user_ids = [Command.set(self.ben.ids)]
        other = self._book('2026-03-03 08:00:00', email='other@example.com')
        bookings = self.env['om.appointment.booking'].with_user(self.anna)
        self.assertEqual(bookings.search([('type_id', '=', self.type.id)]), mine)
        with self.assertRaises(AccessError):
            other.with_user(self.anna).read(['email'])
        with self.assertRaises(AccessError):
            self.type.with_user(self.anna).write({'name': "No"})
        public = self.env.ref('base.public_user')
        for model in (
            'om.appointment.type',
            'om.appointment.booking',
            'om.appointment.answer',
            'om.appointment.resource',
        ):
            with self.assertRaises(AccessError, msg=model):
                self.env[model].with_user(public).search([])

    def test_type_checks(self):
        with self.assertRaises(ValidationError):
            self.type.user_ids = False
        with self.assertRaises(ValidationError):
            self.type.slug = 'booking'
        with self.assertRaises(ValidationError):
            self.type.video_url = 'javascript:alert(1)'
        copy = self.type.copy()
        self.assertEqual(copy.name, f'{self.type.name} (copy)')
        self.assertTrue(copy.slug)
        self.assertNotEqual(copy.slug, self.type.slug)
        self._book('2026-03-03 08:00:00')
        with self.assertRaises(UserError):
            self.type.unlink()

    def test_meeting_is_set_by_the_booking(self):
        mine = self._book('2026-03-03 08:00:00').with_user(self.anna)
        Booking = mine.browse()
        meeting = (
            self.env['calendar.event']
            .with_user(self.ben)
            .create(
                {
                    'name': "Other Meeting",
                    'start': '2026-03-04 08:00:00',
                    'stop': '2026-03-04 09:00:00',
                    'videocall_location': 'https://video.example.com/other',
                }
            )
        )
        values = {
            'type_id': self.type.id,
            'user_id': self.anna.id,
            'partner_id': mine.partner_id.id,
            'start': '2026-03-03 10:00:00',
        }
        with self.assertRaises(AccessError):
            mine.write({'event_id': meeting.id})
        with self.assertRaises(AccessError):
            Booking.create({**values, 'event_id': meeting.id})
        self.assertFalse(Booking.new({**values, 'event_id': meeting.id}).video_url)
        booking = Booking.with_context(default_event_id=meeting.id).create(values)
        self.assertTrue(booking.sudo().event_id)
        self.assertNotEqual(booking.sudo().event_id, meeting)
        self.assertEqual(booking.sudo().event_id.user_id, self.anna)

    def test_answer_stays_with_visible_bookings(self):
        mine = self._book('2026-03-03 08:00:00')
        self.type.user_ids += self.ben
        other = self._book('2026-03-03 09:00:00', bookable=self.ben)
        self.assertEqual(other.user_id, self.ben)
        answer = self.env['om.appointment.answer'].with_user(self.anna).create({'booking_id': mine.id, 'name': "Q"})
        with self.assertRaises(AccessError):
            answer.write({'booking_id': other.id})
        answer.write({'value': "Changed"})
        self.assertEqual(answer.booking_id, mine)

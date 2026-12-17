from datetime import datetime

from freezegun import freeze_time

from odoo import fields
from odoo.fields import Command
from odoo.tests import JsonRpcException, tagged
from odoo.tools import mute_logger

from odoo.addons.mail.tests.common import MailCase
from odoo.addons.om_appointment.models.om_appointment_type import SlotTaken
from odoo.addons.om_appointment.tests.common import NOW, AppointmentCommon
from odoo.addons.payment.tests.http_common import PaymentHttpCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentPayment(AppointmentCommon, PaymentHttpCommon, MailCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.type.write({'price': 50, 'payment_minutes': 20})
        cls.enable_post_process_patcher = False

    def _pay(self, booking, state='done'):
        tx = (
            self.env['payment.transaction']
            .sudo()
            .with_context(payment_safe_write=True)
            .create(
                {
                    'payment_method_id': self.payment_method_id,
                    'provider_id': self.provider.id,
                    'amount': booking.amount,
                    'currency_id': booking.currency_id.id,
                    'partner_id': booking.partner_id.id,
                    'operation': 'online_redirect',
                    'reference': f'{booking.id}-{fields.Datetime.now()}-{len(booking.sudo().payment_transaction_ids)}',
                    'om_appointment_booking_id': booking.id,
                }
            )
        )
        tx.state = state
        self.env['om.appointment.booking'].browse(booking.id).sudo()._follow_payment(tx)
        return tx

    def test_paid_in_time(self):
        with self.mock_mail_gateway():
            booking = self._book('2026-03-03 08:00:00')
        self.assertEqual((booking.state, booking.amount), ('payment', 50))
        self.assertFalse(booking.event_id)
        self.assertFalse(self._new_mails, "nothing is confirmed yet")
        self.assertEqual(self._slots('2026-03-03'), ['09:00', '10:00'])
        with self.mock_mail_gateway():
            self._pay(booking)
        self.assertEqual((booking.state, booking.payment_state), ('confirmed', 'paid'))
        self.assertTrue(booking.event_id)
        self.assertEqual(
            sorted(self._new_mails.mapped('subject')),
            ['Confirmed: Test Consultation - Anna', 'New appointment: Carl Customer'],
        )

    def test_not_paid(self):
        booking = self._book('2026-03-03 08:00:00')
        with freeze_time('2026-03-02 07:21:00'), self.mock_mail_gateway():
            self.assertEqual(self._slots('2026-03-03'), ['08:00', '09:00', '10:00'], "free again before the cron runs")
            other = self._book('2026-03-03 08:00:00', email='other@example.com')
            self.env['om.appointment.booking']._cron_cancel_unpaid()
        self.assertEqual((booking.state, booking.cancelled_by, other.state), ('cancelled', 'late', 'payment'))
        self.assertFalse(self._new_mails)

    def test_paid_late(self):
        """The time is still free: it is theirs. Somebody else has it: the team pays back."""
        first, second = self._book('2026-03-03 08:00:00'), self._book('2026-03-03 09:00:00')
        with freeze_time('2026-03-02 07:21:00'):
            self.env['om.appointment.booking']._cron_cancel_unpaid()
            self._book('2026-03-03 09:00:00', email='other@example.com')
            self._pay(first)
            self._pay(second)
        self.assertEqual(first.state, 'confirmed')
        self.assertEqual((second.state, second.payment_state), ('cancelled', 'paid'))
        self.assertIn("too late", second.activity_ids.note)

    def test_started_payment_holds_longer_once(self):
        booking = self._book('2026-03-03 08:00:00')
        # the creation date is the one of the database transaction
        self.env.cr.execute("UPDATE om_appointment_booking SET create_date = %s WHERE id = %s", (NOW, booking.id))
        booking.invalidate_recordset()
        booking._payment_started()
        self.assertEqual(booking.hold_until, datetime(2026, 3, 2, 7, 35))
        with freeze_time('2026-03-02 07:30:00'):
            booking._payment_started()
        self.assertEqual(booking.hold_until, datetime(2026, 3, 2, 7, 35))

    def test_bank_transfer(self):
        booking = self._book('2026-03-03 08:00:00')
        tx = self._pay(booking, 'pending')
        self.assertEqual((booking.state, booking.payment_state), ('request', 'pending'))
        with freeze_time('2026-03-02 12:00:00'):
            self.assertEqual(self._slots('2026-03-03'), ['09:00', '10:00'])
            tx.with_context(payment_safe_write=True).state = 'done'
            booking.sudo()._follow_payment(tx)
        self.assertEqual(booking.state, 'confirmed')

    def test_payment_and_confirm_by_hand(self):
        self.type.needs_approval = True
        booking = self._book('2026-03-03 08:00:00')
        self._pay(booking)
        self.assertEqual(booking.state, 'request')
        booking.action_cancel()
        self.assertIn("50", booking.activity_ids.note)

    def test_cancelled_after_payment(self):
        booking = self._book('2026-03-03 08:00:00')
        self._pay(booking)
        booking._move_online(datetime(2026, 3, 3, 9))
        self.assertEqual(booking.payment_state, 'paid')
        self.assertFalse(booking.activity_ids)
        booking._cancel_online()
        self.assertEqual(booking.activity_ids.user_id, self.anna)

    def test_paid_twice(self):
        booking = self._book('2026-03-03 08:00:00')
        self._pay(booking)
        self._pay(booking)
        self.assertIn("twice", booking.activity_ids.note)

    def test_price_of_seats(self):
        appointment_type = self._room_type(ask_seats=True, price=10, price_per_person=True)
        self.assertEqual(self._book('2026-03-03 08:00:00', appointment_type, seats=3).amount, 30)

    def test_held_time_is_taken(self):
        self._book('2026-03-03 08:00:00')
        with self.assertRaises(SlotTaken):
            self._book('2026-03-03 08:00:00', email='other@example.com')

    def _transaction(self, booking, **values):
        return self.make_jsonrpc_request(
            f'/appointment/booking/{booking.access_token}/transaction',
            {
                'provider_id': self.provider.id,
                'payment_method_id': self.payment_method_id,
                'token_id': None,
                'flow': 'redirect',
                'tokenization_requested': False,
                'landing_route': '/',
                'access_token': 'x',
                **values,
            },
        )

    def test_amount_is_the_one_of_the_booking(self):
        booking = self._book('2026-03-03 08:00:00')
        self.assertIn(b'o_payment_form', self.url_open(f'/appointment/booking/{booking.access_token}/pay').content)
        self._transaction(booking, amount=1, landing_route='https://evil.example.com', tokenization_requested=True)
        tx = booking.sudo().payment_transaction_ids
        self.assertEqual((tx.amount, tx.currency_id, tx.partner_id), (50, booking.currency_id, booking.partner_id))
        self.assertFalse(tx.tokenize)
        self.assertNotIn('evil', tx.landing_route)

    def test_saved_cards_are_private(self):
        """A stranger who types the email of a customer does not see nor use the cards of the customer."""
        partner = self.env['res.partner'].create({'name': "Known", 'email': 'customer@example.com'})
        token = self._create_token(partner_id=partner.id, payment_details='4242')
        booking = self._book('2026-03-03 08:00:00')
        self.assertEqual(booking.partner_id, partner)
        self.assertNotIn('4242', self.url_open(f'/appointment/booking/{booking.access_token}/pay').text)
        with self.assertRaises(JsonRpcException):
            self._transaction(booking, flow='token', token_id=token.id)
        self.assertFalse(booking.sudo().payment_transaction_ids)
        user = self.env['res.users'].create(
            {
                'name': "Known",
                'login': 'appt_known',
                'password': 'appt_known',
                'partner_id': partner.id,
                'group_ids': [Command.set(self.env.ref('base.group_portal').ids)],
            }
        )
        self.authenticate(user.login, user.login)
        self.assertIn('4242', self.url_open(f'/appointment/booking/{booking.access_token}/pay').text)

    def test_page_after_the_delay(self):
        booking = self._book('2026-03-03 08:00:00')
        booking.hold_until = '2026-03-02 06:00:00'
        url = f'/appointment/booking/{booking.access_token}'
        self.assertIn("no longer held", self.url_open(f'{url}/pay').text)
        self.assertEqual(booking.state, 'cancelled')
        with mute_logger('odoo.http'), self.assertRaises(JsonRpcException):
            self._transaction(booking)

    def test_how_to_pay_a_transfer(self):
        self.provider.pending_msg = '<p>Please use our account NL00 TEST</p>'
        booking = self._book('2026-03-03 08:00:00')
        url = f'/appointment/booking/{booking.access_token}'
        self.assertNotIn('NL00 TEST', self.url_open(url).text)
        tx = self._pay(booking, 'pending')
        self.assertIn('NL00 TEST', self.url_open(url).text)
        tx.with_context(payment_safe_write=True).state = 'done'
        booking.sudo()._follow_payment(tx)
        self.assertNotIn('NL00 TEST', self.url_open(url).text)

    def test_choose_another_time(self):
        booking = self._book('2026-03-03 08:00:00')
        self.url_open(f'/appointment/booking/{booking.access_token}/release', data={'x': 1})
        self.assertEqual(booking.state, 'cancelled')
        self._pay(confirmed := self._book('2026-03-03 08:00:00'))
        self.url_open(f'/appointment/booking/{confirmed.access_token}/release', data={'x': 1})
        self.assertEqual(confirmed.state, 'confirmed', "only a booking that waits for the payment")

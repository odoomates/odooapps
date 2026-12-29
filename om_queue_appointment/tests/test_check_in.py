from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.om_appointment.tests.common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
class TestCheckIn(AppointmentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.queue = cls.env['om.queue'].create({'name': "Clinic", 'tz': 'Europe/Brussels'})
        cls.service = cls.env['om.queue.service'].create(
            {'name': "Consultation", 'prefix': "C", 'queue_id': cls.queue.id})
        cls.counter = cls.env['om.queue.counter'].create({'name': "Room 1", 'queue_id': cls.queue.id})
        cls.partner = cls.env['res.partner'].create({'name': "Carl Customer"})

    def _booking(self):
        return self.env['om.appointment.booking'].create({
            'type_id': self.type.id, 'user_id': self.anna.id, 'partner_id': self.partner.id,
            'start': '2026-03-02 09:00:00', 'state': 'confirmed',
        })

    @freeze_time(NOW)
    def test_check_in_issues_token(self):
        self.type.queue_service_id = self.service
        booking = self._booking()
        # an appointment user without any queue rights checks the customer in
        self.env.flush_all()
        self.env.invalidate_all()
        booking.with_user(self.anna).action_queue_check_in()
        token = self.env['om.queue.token'].search([('booking_id', '=', booking.id)])
        self.assertEqual(token.name, 'C-001')
        self.assertEqual(token.partner_id, self.partner)
        self.assertEqual(token.origin, booking.name)
        self.assertEqual(booking.with_user(self.anna).queue_token_name, 'C-001')
        with self.assertRaises(UserError, msg="checked in once only"):
            booking.action_queue_check_in()
        self.counter.call_next()
        self.assertEqual(booking.state, 'confirmed')
        self.counter.token_action(token.id, 'done')
        self.assertEqual(booking.state, 'done', "Served at the counter: the appointment took place.")

    @freeze_time(NOW)
    def test_no_check_in_without_service(self):
        booking = self._booking()
        with self.assertRaises(UserError):
            booking.action_queue_check_in()
        self.assertFalse(self.env['om.queue.token'].search([('booking_id', '=', booking.id)]))
        booking.action_done()
        self.assertEqual(booking.state, 'done', "The appointment flow is unchanged without a queue service.")

from datetime import datetime

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.om_appointment.tests.common import NOW, AppointmentCommon


@tagged('post_install', '-at_install')
@freeze_time(NOW)
class TestAppointmentCrm(AppointmentCommon):
    def test_opportunity(self):
        question = self.env['om.appointment.question'].create({'type_id': self.type.id, 'name': "Budget?"})
        booking = self._book('2026-03-03 08:00:00', answers=[(question, "A lot")])
        lead = booking.lead_id
        self.assertEqual((lead.type, lead.user_id, lead.partner_id), ('opportunity', self.anna, booking.partner_id))
        self.assertEqual((lead.contact_name, lead.email_from), ("Carl Customer", 'customer@example.com'))
        self.assertIn("A lot", lead.description)
        self.assertEqual(lead.calendar_event_ids, booking.event_id)

    def test_known_contact(self):
        partner = self.env['res.partner'].create({'name': "Known", 'email': 'customer@example.com', 'phone': '+32 111'})
        lead = self._book('2026-03-03 08:00:00').lead_id
        self.assertEqual((partner.name, partner.phone), ("Known", '+32 111'), "a visitor does not change a contact")
        self.assertIn('+32 470 00 00 00', lead.description)

    def test_request_then_confirmed(self):
        self.type.needs_approval = True
        booking = self._book('2026-03-03 08:00:00')
        lead = booking.lead_id
        self.assertTrue(lead)
        booking.with_user(self.anna).action_confirm()
        self.assertEqual(booking.lead_id, lead)
        self.assertEqual(booking.event_id.opportunity_id, lead)

    def test_opportunity_follows(self):
        self.type.user_ids = [Command.link(self.ben.id)]
        booking = self._book('2026-03-03 08:00:00', bookable=self.anna)
        lead = booking.lead_id
        booking._move_online(datetime(2026, 3, 3, 9))
        self.assertIn("moved to", lead.message_ids[0].body)
        booking.with_user(self.anna).user_id = self.ben
        self.assertEqual(lead.user_id, self.ben)
        lead.user_id = self.env.ref('base.user_admin')
        booking.user_id = self.anna
        self.assertEqual(lead.user_id, self.env.ref('base.user_admin'), "the sales team gave it to somebody else")
        booking._cancel_online("Too expensive")
        self.assertIn("Too expensive", lead.message_ids[0].body)
        self.assertTrue(lead.active)

    def test_no_opportunity(self):
        self.type.create_lead = False
        self.assertFalse(self._book('2026-03-03 08:00:00').lead_id)
        self.type.create_lead = True
        booking = (
            self.env['om.appointment.booking']
            .with_user(self.anna)
            .create(
                {
                    'type_id': self.type.id,
                    'user_id': self.anna.id,
                    'start': '2026-03-03 09:00:00',
                    'partner_id': self.env['res.partner'].create({'name': "By Phone"}).id,
                }
            )
        )
        self.assertFalse(booking.sudo().lead_id)

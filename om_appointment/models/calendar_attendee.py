from odoo import models


class CalendarAttendee(models.Model):
    _inherit = 'calendar.attendee'

    def _filter_om_appointment(self):
        """Without the customer and the person booked: the booking has its own emails for them."""
        bookings = self.env['om.appointment.booking'].sudo().search([('event_id', 'in', self.event_id.ids)])
        if not bookings:
            return self
        own = {
            (booking.event_id.id, partner.id)
            for booking in bookings
            for partner in booking.partner_id | booking.user_id.partner_id
        }
        return self.filtered(lambda attendee: (attendee.event_id.id, attendee.partner_id.id) not in own)

    def _filter_om_appointment_customer(self):
        """The customers of the bookings, and everybody in a meeting without booking."""
        bookings = self.env['om.appointment.booking'].sudo().search([('event_id', 'in', self.event_id.ids)])
        customers = {booking.event_id.id: booking.partner_id.id for booking in bookings}
        return self.filtered(
            lambda attendee: customers.get(attendee.event_id.id, attendee.partner_id.id) == attendee.partner_id.id
        )

    def _send_invitation_emails(self):
        if self.env.context.get('om_appointment_sync'):
            # created or changed from the booking
            return None
        return super(CalendarAttendee, self._filter_om_appointment())._send_invitation_emails()

    def _notify_attendees(self, mail_template, notify_author=False, force_send=False, completion_log_message=False):
        attendees = self
        if mail_template:
            changed = self.env.ref('calendar.calendar_template_meeting_changedate', raise_if_not_found=False)
            reminder = self.env.ref('om_appointment.mail_template_reminder', raise_if_not_found=False)
            if mail_template == changed:
                attendees = self._filter_om_appointment()
            elif mail_template == reminder:
                # it holds the link of the customer to move or cancel
                attendees = self._filter_om_appointment_customer()
        return super(CalendarAttendee, attendees)._notify_attendees(
            mail_template,
            notify_author=notify_author,
            force_send=force_send,
            completion_log_message=completion_log_message,
        )

    def write(self, vals):
        declined = (
            self.filtered(lambda attendee: attendee.state != 'declined')
            if vals.get('state') == 'declined'
            else self.browse()
        )
        res = super().write(vals)
        if declined:
            declined._log_om_appointment_declined()
        return res

    def _log_om_appointment_declined(self):
        """A customer who answers no to the invitation has not used the link to cancel: tell the team."""
        for booking in (
            self.env['om.appointment.booking']
            .sudo()
            .search([('event_id', 'in', self.event_id.ids), ('state', '=', 'confirmed')])
        ):
            if (
                booking.partner_id
                in self.filtered(lambda attendee, event=booking.event_id: attendee.event_id == event).partner_id
            ):
                user = booking.user_id or booking.type_id.user_id
                booking.message_post(
                    body=self.env._(
                        "%s answered no to the invitation of the calendar. The booking is kept: cancel it "
                        "to free its time.",
                        booking.contact_name,
                    ),
                    partner_ids=user.partner_id.ids,
                )

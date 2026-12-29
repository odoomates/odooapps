from odoo import api, fields, models


class CalendarEvent(models.Model):
    _inherit = 'calendar.event'

    om_appointment_booking_ids = fields.One2many(
        'om.appointment.booking',
        'event_id',
        string="Appointment Bookings",
        groups='om_appointment.group_appointment_user',
    )
    # the customer as attendee: removed when the booking goes to another contact
    om_appointment_partner_id = fields.Many2one(
        'res.partner', copy=False, readonly=True, export_string_translation=False
    )

    @api.model
    def _get_om_appointment_fields(self):
        return {
            'start',
            'stop',
            'duration',
            'start_date',
            'stop_date',
            'allday',
            'user_id',
            'active',
            'recurrence_update',
        }

    def write(self, vals):
        if not self._get_om_appointment_fields() & vals.keys() or self._is_om_appointment_busy():
            return super().write(vals)
        # a change of a series can archive or delete its meetings, then make new ones
        bookings = (self | self.recurrence_id.calendar_event_ids)._get_om_appointment_bookings()
        if not bookings:
            return super().write(vals)
        res = super(CalendarEvent, self.with_context(om_appointment_event_write=True)).write(vals)
        for booking in bookings:
            event = booking.event_id.exists()
            if not event.active and vals.get('active', True):
                event = self.exists().recurrence_id._om_appointment_get_nearest(booking.start) or event
            if event.active:
                event._om_appointment_update(booking)
            else:
                booking._cancel_with_event()
        return res

    def _is_om_appointment_busy(self):
        """Whether the booking changes the meeting, or a change of the meeting is not finished."""
        return self.env.context.get('om_appointment_sync') or self.env.context.get('om_appointment_event_write')

    def _om_appointment_update(self, booking):
        """The team moved or gave away the meeting in the calendar: so does the booking."""
        self.ensure_one()
        values = {}
        if booking.event_id != self:
            values['event_id'] = self.id
        if (self.start, self.stop) != (booking.start, booking.stop) and self.stop > self.start:
            values.update(start=self.start, duration=(self.stop - self.start).total_seconds() / 3600)
        if booking.user_id and self.user_id and self.user_id != booking.user_id:
            values['user_id'] = self.user_id.id
        if values:
            booking.with_context(om_appointment_sync=True).write(values)

    def _get_om_appointment_bookings(self):
        # sudo: whoever may change the meeting changes its booking
        return (
            self.env['om.appointment.booking']
            .sudo()
            .search([('event_id', 'in', self.ids), ('state', '!=', 'cancelled')])
        )

    def _before_calendar_cascade_unlink(self):
        if not self._is_om_appointment_busy():
            self._get_om_appointment_bookings()._cancel_with_event()
        return super()._before_calendar_cascade_unlink()

    def unlink(self):
        bookings = self._get_om_appointment_bookings() if self and not self._is_om_appointment_busy() else None
        res = super().unlink()
        if bookings:
            bookings._cancel_with_event()
        return res

    def action_open_om_appointment(self):
        self.ensure_one()
        return self.om_appointment_booking_ids[:1]._get_records_action()


class CalendarRecurrence(models.Model):
    _inherit = 'calendar.recurrence'

    def _om_appointment_get_nearest(self, start):
        """The meeting of the series that goes on with the appointment."""
        events = self.calendar_event_ids.filtered('active')
        return min(events, key=lambda event: abs(event.start - start), default=events)

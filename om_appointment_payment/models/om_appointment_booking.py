from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.misc import clean_context

PAID_STATES = ('authorized', 'done')
# what a payment that has started can take more than the time to pay
PAYMENT_MARGIN = timedelta(minutes=15)


class OmAppointmentBooking(models.Model):
    _inherit = 'om.appointment.booking'

    state = fields.Selection(
        selection_add=[('payment', "Waiting for Payment"), ('request',)],
        ondelete={'payment': lambda bookings: bookings._cancel_for_uninstall()},
    )
    cancelled_by = fields.Selection(selection_add=[('late', "Not paid in time")], ondelete={'late': 'set null'})
    hold_until = fields.Datetime(string="Held Until", readonly=True, copy=False)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary(string="Price", readonly=True, copy=False)
    payment_transaction_ids = fields.One2many(
        'payment.transaction', 'om_appointment_booking_id', string="Payments", groups='base.group_system'
    )
    payment_state = fields.Selection(
        [
            ('none', "Not Paid"),
            ('pending', "Pending"),
            ('paid', "Paid"),
            ('refunded', "Refunded"),
        ],
        compute='_compute_payment_state',
        compute_sudo=True,
        string="Payment",
    )
    payment_reference = fields.Char(compute='_compute_payment_state', compute_sudo=True)

    @api.depends('payment_transaction_ids.state', 'payment_transaction_ids.amount')
    def _compute_payment_state(self):
        for booking in self:
            transactions = booking.payment_transaction_ids
            paid = transactions.filtered(lambda tx: tx.state in PAID_STATES and tx.operation != 'refund')
            refunds = transactions.filtered(lambda tx: tx.state == 'done' and tx.operation == 'refund')
            pending = transactions.filtered(lambda tx: tx.state == 'pending')
            if paid:
                left = sum(paid.mapped('amount')) + sum(refunds.mapped('amount'))
                booking.payment_state = (
                    'paid' if booking.company_id.currency_id.compare_amounts(left, 0) > 0 else 'refunded'
                )
            else:
                booking.payment_state = 'pending' if pending else 'none'
            booking.payment_reference = ', '.join((paid or pending).mapped('reference')) or False

    def _get_pending_transaction(self):
        return self.payment_transaction_ids.filtered(lambda tx: tx.state == 'pending')[:1]

    def _cancel_for_uninstall(self):
        self.with_context(om_appointment_silent=True).write({'state': 'cancelled', 'cancelled_by': 'team'})

    @api.model
    def _get_holding_domain(self):
        return super()._get_holding_domain() & (
            Domain('state', '!=', 'payment') | Domain('hold_until', '>', fields.Datetime.now())
        )

    def _is_on_hold(self):
        """Whether the customer can still pay."""
        self.ensure_one()
        return self.state == 'payment' and bool(self.hold_until) and self.hold_until > fields.Datetime.now()

    @api.model
    def _prepare_online_values(self, appointment_type, start, values, booked, seats):
        res = super()._prepare_online_values(appointment_type, start, values, booked, seats)
        amount = appointment_type._get_price(seats)
        if amount:
            res.update(
                state='payment',
                amount=amount,
                hold_until=fields.Datetime.now() + timedelta(minutes=appointment_type.payment_minutes),
            )
        return res

    def write(self, vals):
        waiting = self.filtered(lambda booking: booking.state == 'payment')
        active = self.filtered(lambda booking: booking.state in ('request', 'confirmed'))
        res = super().write(vals)
        if 'state' in vals:
            for booking in waiting:
                if booking.state in ('request', 'confirmed'):
                    booking._notify_customer(booking.state)
                    booking._notify_staff('new')
            for booking in active:
                if booking.state == 'cancelled' and booking.payment_state == 'paid':
                    booking._ask_team_to_refund(self.env._("The appointment was cancelled after the payment."))
        return res

    def _notify_customer(self, kind):
        if self.env.context.get('om_appointment_silent'):
            return None
        return super()._notify_customer(kind)

    def _notify_staff(self, kind):
        if self.env.context.get('om_appointment_silent'):
            return None
        return super()._notify_staff(kind)

    # ------------------------------------------------------------------
    # Payment
    # ------------------------------------------------------------------

    def _payment_started(self):
        """The customer is on the page of the bank: keep the time a little longer, once for all the tries."""
        self.ensure_one()
        self.hold_until = max(
            self.hold_until, self.create_date + timedelta(minutes=self.type_id.payment_minutes) + PAYMENT_MARGIN
        )

    def _follow_payment(self, transaction):
        """Confirm the booking that is paid. A payment that takes days (a bank transfer) makes a request
        that the team can confirm before the money comes."""
        self.ensure_one()
        booking = self.with_context(om_appointment_customer=True)
        others = self.payment_transaction_ids.filtered(
            lambda tx: tx != transaction and tx.state in PAID_STATES and tx.operation != 'refund'
        )
        if transaction.state in PAID_STATES:
            if others:
                self._ask_team_to_refund(self.env._("This appointment was paid twice."))
            elif self.state == 'payment' or self.cancelled_by == 'late':
                # the time can be given to somebody else once the delay is over
                self.env['om.appointment.agenda'].sudo()._take(self.user_id, self.resource_id)
                if self.start > fields.Datetime.now() and (self._is_on_hold() or not self._is_time_taken()):
                    booking._confirm_paid()
                else:
                    self._release_hold()
                    self._ask_team_to_refund(self.env._("The payment came too late: the time is no longer free."))
            elif self.state == 'request':
                booking._confirm_paid()
            elif self.state == 'cancelled':
                self._ask_team_to_refund(self.env._("The payment came after the appointment was cancelled."))
        elif transaction.state == 'pending' and self._is_on_hold():
            booking.write({'state': 'request', 'hold_until': False})
            self.message_post(
                body=self.env._(
                    "The payment %s is not received yet. The appointment is confirmed when it comes, or by you.",
                    transaction.reference,
                )
            )
        elif transaction.state in ('cancel', 'error') and self.state in ('request', 'confirmed') and not others:
            self.message_post(
                body=self.env._("The payment %s failed: the appointment is not paid.", transaction.reference)
            )

    def _confirm_paid(self):
        self.ensure_one()
        state = 'request' if self.type_id.needs_approval else 'confirmed'
        if state != self.state:
            self.write({'state': state, 'hold_until': False})

    def _ask_team_to_refund(self, reason):
        self.ensure_one()
        user = self.type_id.user_id or self.user_id
        booking = self.with_env(self.env(su=True, context=clean_context(self.env.context)))
        booking.activity_schedule(
            'mail.mail_activity_data_todo',
            user_id=user.id,
            summary=self.env._("Refund or move a paid appointment"),
            note=self.env._(
                "%(reason)s %(customer)s paid %(amount)s (%(reference)s). Refund it, or agree on another time.",
                reason=reason,
                customer=self.contact_name,
                amount=self.currency_id.format(self.amount),
                reference=self.payment_reference or '',
            ),
        )

    def _release_hold(self):
        """The customer, or the delay, gives up a booking that is not paid."""
        self.filtered(lambda booking: booking.state == 'payment').with_context(om_appointment_silent=True).write(
            {'state': 'cancelled', 'cancelled_by': 'late'}
        )

    @api.model
    def _cron_cancel_unpaid(self):
        self.search([('state', '=', 'payment'), ('hold_until', '<=', fields.Datetime.now())])._release_hold()

    def action_confirm(self):
        self.filtered(lambda booking: booking.state == 'payment').write({'state': 'confirmed', 'hold_until': False})
        return super().action_confirm()

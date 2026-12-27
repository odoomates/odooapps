import base64
import hashlib
import secrets
import uuid
from datetime import timedelta

import pytz

try:
    import vobject
except ImportError:
    vobject = None

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command, Domain
from odoo.tools import email_normalize, format_date, format_time, formataddr, plaintext2html
from odoo.tools.misc import clean_context

from ..tools import check_links, get_links

ACTIVE_STATES = ('request', 'confirmed')


class OmAppointmentBooking(models.Model):
    _name = 'om.appointment.booking'
    _description = "Appointment Booking"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start desc, id desc'

    # compute_sudo=False: only with what the user may read of the type and of the contact
    name = fields.Char(compute='_compute_name', store=True, compute_sudo=False)
    type_id = fields.Many2one(
        'om.appointment.type', string="Appointment", required=True, index=True, ondelete='restrict', tracking=True
    )
    company_id = fields.Many2one(related='type_id.company_id', store=True, index=True)
    book_with = fields.Selection(related='type_id.book_with')
    state = fields.Selection(
        [
            ('request', "To Confirm"),
            ('confirmed', "Confirmed"),
            ('done', "Done"),
            ('no_show', "No-Show"),
            ('cancelled', "Cancelled"),
        ],
        string="Status",
        required=True,
        default='confirmed',
        index=True,
        tracking=True,
        copy=False,
        group_expand=True,
    )
    cancelled_by = fields.Selection(
        [
            ('customer', "The customer"),
            ('team', "The team"),
        ],
        readonly=True,
        copy=False,
    )
    cancel_reason = fields.Char(copy=False)

    # customer
    partner_id = fields.Many2one(
        'res.partner', string="Customer", required=True, index=True, ondelete='restrict', tracking=True
    )
    contact_name = fields.Char(
        compute='_compute_contact', store=True, readonly=False, required=True, precompute=True, compute_sudo=False
    )
    email = fields.Char(
        compute='_compute_contact', store=True, readonly=False, precompute=True, compute_sudo=False
    )
    email_normalized = fields.Char(compute='_compute_email_normalized', store=True, index=True)
    phone = fields.Char(
        compute='_compute_contact', store=True, readonly=False, precompute=True, compute_sudo=False
    )
    tz = fields.Char(string="Customer Time Zone", help="The time zone in which the customer reads the time.")
    lang = fields.Char(string="Customer Language")
    answer_ids = fields.One2many('om.appointment.answer', 'booking_id', string="Answers")
    is_online = fields.Boolean(string="Booked Online", readonly=True, copy=False)

    # who and when
    user_id = fields.Many2one(
        'res.users', string="With", index=True, ondelete='restrict', tracking=True, domain="[('share', '=', False)]"
    )
    resource_id = fields.Many2one('om.appointment.resource', index=True, ondelete='restrict', tracking=True)
    seats = fields.Integer(string="People", default=1, required=True)
    is_exclusive = fields.Boolean(
        compute='_compute_is_exclusive', store=True, precompute=True, string="Takes the Whole Resource"
    )
    start = fields.Datetime(required=True, index=True, tracking=True)
    duration = fields.Float(
        compute='_compute_duration', store=True, readonly=False, precompute=True, required=True, compute_sudo=False
    )
    stop = fields.Datetime(compute='_compute_stop', store=True, index=True, precompute=True)
    # the time that is kept, with the free time asked around the appointment when it was booked
    block_start = fields.Datetime(compute='_compute_block', store=True, precompute=True)
    block_stop = fields.Datetime(compute='_compute_block', store=True, precompute=True)
    is_conflict = fields.Boolean(compute='_compute_is_conflict')

    event_id = fields.Many2one(
        'calendar.event', string="Meeting", readonly=True, copy=False, index='btree_not_null', ondelete='set null'
    )
    video_url = fields.Char(compute='_compute_video_url', string="Video Link")
    access_token = fields.Char(
        default=lambda self: secrets.token_urlsafe(24),
        required=True,
        readonly=True,
        copy=False,
        groups='om_appointment.group_appointment_user',
    )
    customer_url = fields.Char(compute='_compute_customer_url', string="Customer Page")

    _access_token_unique = models.Constraint('UNIQUE (access_token)', "The customer link must be unique.")
    _seats_positive = models.Constraint('CHECK (seats > 0)', "A booking is for at least one person.")
    _duration_positive = models.Constraint('CHECK (duration > 0)', "An appointment lasts at least one minute.")

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends('type_id.name', 'contact_name')
    def _compute_name(self):
        for booking in self:
            booking.name = ' - '.join(filter(None, [booking.type_id.name, booking.contact_name]))

    @api.depends('partner_id')
    def _compute_contact(self):
        for booking in self:
            partner = booking.partner_id
            booking.contact_name = partner.name or partner.display_name or booking.contact_name
            booking.email = partner.email or booking.email
            booking.phone = partner.phone or booking.phone

    @api.depends('email')
    def _compute_email_normalized(self):
        for booking in self:
            booking.email_normalized = email_normalize(booking.email)

    @api.depends('type_id', 'resource_id')
    def _compute_is_exclusive(self):
        for booking in self:
            booking.is_exclusive = not (booking.resource_id and booking.type_id._is_shared())

    @api.depends('type_id')
    def _compute_duration(self):
        for booking in self:
            booking.duration = booking.type_id.duration or 1.0

    @api.onchange('type_id')
    def _onchange_type_id(self):
        users, resources = self.type_id.user_ids, self.type_id.resource_ids
        if self.book_with == 'resource':
            self.user_id = False
            if self.resource_id not in resources:
                self.resource_id = resources if len(resources) == 1 else False
        else:
            self.resource_id = False
            if self.user_id not in users:
                self.user_id = self.env.user if self.env.user in users else users[:1]

    @api.depends('start', 'duration')
    def _compute_stop(self):
        for booking in self:
            booking.stop = booking.start and booking.start + timedelta(minutes=round(booking.duration * 60))

    @api.depends('start', 'stop', 'type_id')
    def _compute_block(self):
        for booking in self:
            booking.block_start = booking.start and booking.start - timedelta(minutes=booking.type_id.buffer_before)
            booking.block_stop = booking.stop and booking.stop + timedelta(minutes=booking.type_id.buffer_after)

    @api.depends('type_id', 'user_id', 'resource_id', 'start', 'stop', 'state')
    def _compute_is_conflict(self):
        now = fields.Datetime.now()
        for booking in self:
            record = booking._get_booked()
            booking.is_conflict = bool(
                record
                and booking.start
                and booking.start > now
                and booking.state in ACTIVE_STATES
                and booking.type_id._is_busy(
                    record._origin, booking.start, booking.stop, booking._origin, booking.seats
                )
            )

    @api.depends('event_id.videocall_location')
    def _compute_video_url(self):
        for booking in self:
            # sudo: whoever reads the booking gets the link of its saved meeting
            booking.video_url = booking._origin.sudo().event_id.videocall_location

    @api.depends('access_token')
    def _compute_customer_url(self):
        for booking in self:
            token = booking.sudo().access_token
            booking.customer_url = token and f'{booking.get_base_url()}/appointment/booking/{token}'

    def _get_thread_with_access(self, thread_id, *, token=None, **kwargs):
        """The key of the customer opens the page of the booking, not its messages: whoever books with
        the email of a contact would write in their name."""
        return super()._get_thread_with_access(thread_id, **kwargs)

    def _get_booked(self):
        """The person or the resource this booking takes."""
        self.ensure_one()
        return self.resource_id if self.type_id.book_with == 'resource' else self.user_id

    @api.model
    def _get_holding_domain(self):
        """The bookings that keep their time from the others."""
        return Domain('state', '!=', 'cancelled')

    # ------------------------------------------------------------------
    # CRUD: the meeting and the emails follow the booking
    # ------------------------------------------------------------------

    def _check_event_vals(self, vals):
        """The booking makes its own meeting: nobody chooses it."""
        if not self.env.su and 'event_id' in vals:
            raise AccessError(self.env._("The meeting of a booking is set by the booking itself."))

    @api.model
    def _get_link_fields(self):
        """The records of a booking that the user must be able to read to choose them."""
        return {'type_id', 'partner_id', 'user_id', 'resource_id'}

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if vals.get('event_id'):
                    self._check_event_vals(vals)
            # no default value either
            vals_list = [{**vals, 'event_id': False} for vals in vals_list]
        # the person booked gets the email of the appointment, not the one of an assignment
        self = self.with_context(mail_auto_subscribe_no_notify=True)
        Resource = self.env['om.appointment.resource']
        self.env['om.appointment.agenda'].sudo()._take(
            self.env['res.users'].browse({vals['user_id'] for vals in vals_list if vals.get('user_id')}),
            Resource.browse({vals['resource_id'] for vals in vals_list if vals.get('resource_id')}),
        )
        bookings = super().create(vals_list)
        check_links(bookings, self._get_link_fields())
        for booking in bookings:
            if not booking._get_booked():
                raise UserError(self.env._("Choose with whom or in which resource the appointment is."))
        bookings._sync_event()
        for booking in bookings:
            if booking.state in ACTIVE_STATES:
                booking._notify_customer('request' if booking.state == 'request' else 'confirmed')
                booking._notify_staff('new')
        return bookings

    def write(self, vals):
        self._check_event_vals(vals)
        self = self.with_context(mail_auto_subscribe_no_notify=True)
        before = {
            booking.id: {
                'state': booking.state,
                'start': booking.start,
                'stop': booking.stop,
                'booked': booking._get_booked(),
            }
            for booking in self
        }
        if vals.get('state') == 'cancelled' and 'cancelled_by' not in vals:
            vals = {**vals, 'cancelled_by': 'team'}
        elif vals.get('state') and vals['state'] != 'cancelled':
            vals = {**vals, 'cancelled_by': False, 'cancel_reason': False}
        links = vals.keys() & self._get_link_fields()
        old_links = get_links(self, links)
        res = super().write(vals)
        check_links(self, links, old_links)
        if not vals.keys() & {'state', 'start', 'duration', 'user_id', 'resource_id', 'type_id', 'partner_id', 'seats'}:
            return res
        if vals.keys() & {'state', 'start', 'duration', 'user_id', 'resource_id'} and vals.get('state') != 'cancelled':
            self.env['om.appointment.agenda'].sudo()._take(self.user_id, self.resource_id)
        for booking in self:
            old = before[booking.id]
            if (
                old['state'] == 'cancelled'
                and booking.state != 'cancelled'
                and booking.start > fields.Datetime.now()
                and booking._is_time_taken()
            ):
                raise UserError(self.env._("%s cannot be restored: its time is no longer free.", booking.name))
        self._sync_event()
        for booking in self:
            old = before[booking.id]
            moved = (old['start'], old['stop']) != (booking.start, booking.stop)
            if booking.state != old['state'] and 'cancelled' in (booking.state, old['state']):
                kind = booking.state if booking.state in ('cancelled', 'request') else 'confirmed'
                refused = old['state'] == 'request' and vals.get('cancelled_by') == 'team'
                booking.with_context(om_appointment_refused=refused)._notify_customer(kind)
                booking._notify_staff('cancelled' if kind == 'cancelled' else 'new')
            elif old['state'] == 'request' and booking.state == 'confirmed':
                booking._notify_customer('confirmed')
            elif booking.state in ACTIVE_STATES and (moved or old['booked'] != booking._get_booked()):
                booking._notify_customer('moved')
                booking._notify_staff('new' if old['booked'] != booking._get_booked() else 'moved')
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_cancel_event(self):
        self._archive_event()

    def copy_data(self, default=None):
        return super().copy_data(default=dict(default or {}, is_online=False))

    # ------------------------------------------------------------------
    # Meeting in the calendar
    # ------------------------------------------------------------------

    def _event_env(self, event=None):
        """The calendar as the person booked: the synchronizations with other calendars only let
        the organizer change a meeting."""
        self.ensure_one()
        user = self.user_id if self.user_id.active else self.env['res.users'].browse(SUPERUSER_ID)
        event = (self.env['calendar.event'] if event is None else event).with_user(user).sudo()
        event = event.with_company(self.company_id)
        # the default values of the screen are not those of the meeting
        return event.with_context(
            clean_context(event.env.context), om_appointment_sync=True, tz=user.tz or self.type_id.tz
        )

    def _is_time_taken(self):
        self.ensure_one()
        return self.type_id._is_busy(self._get_booked(), self.start, self.stop, self, self.seats)

    def _needs_event(self):
        self.ensure_one()
        return self.state in ('confirmed', 'done', 'no_show')

    def _sync_event(self):
        """Create, update or archive the meeting of each booking."""
        if self.env.context.get('om_appointment_sync'):
            return
        for booking in self.sudo():
            event = booking.event_id
            if not booking._needs_event():
                booking._archive_event()
            elif not event:
                booking.event_id = booking._event_env().create(booking._prepare_event_values())
            else:
                values = booking._prepare_event_values()
                changes = {
                    fname: values[fname]
                    for fname in ('name', 'start', 'stop', 'user_id')
                    if event._fields[fname].convert_to_write(event[fname], event) != values[fname]
                }
                if not event.active:
                    changes['active'] = True
                old_users = event.user_id
                if 'user_id' in changes or booking.partner_id not in event.partner_ids:
                    attendees = {command[2]['partner_id'] for command in values['attendee_ids']}
                    gone = (event.partner_ids & (old_users.partner_id | event.om_appointment_partner_id)).ids
                    changes['partner_ids'] = [
                        *(Command.unlink(partner_id) for partner_id in gone if partner_id not in attendees),
                        *(
                            Command.link(partner_id)
                            for partner_id in attendees
                            if partner_id not in event.partner_ids.ids
                        ),
                    ]
                if changes:
                    booking._event_env(event).write(changes)
            if booking.event_id:
                booking.event_id.om_appointment_partner_id = booking.partner_id

    def _archive_event(self):
        if self.env.context.get('om_appointment_sync'):
            return
        for booking in self.sudo():
            if booking.event_id.active:
                booking._event_env(booking.event_id).write({'active': False})

    def _prepare_event_values(self):
        self.ensure_one()
        appointment_type = self.type_id.with_context(lang=self.user_id.lang or self.company_id.partner_id.lang)
        token = uuid.uuid4().hex
        video_url = False
        if appointment_type.location_type == 'online':
            video_url = (
                appointment_type.video_url
                or f'{self.get_base_url()}/{self.env["calendar.event"].DISCUSS_ROUTE}/{token}'
            )
        lines = [
            self.resource_id.name,
            self.seats > 1 and self.env._("People: %s", self.seats),
            appointment_type.location_type == 'phone' and self.env._("By phone: %s", self.phone or ''),
        ]
        answers = '\n\n'.join(f'{answer.name}\n{answer.value or ""}' for answer in self.answer_ids)
        partners = self.partner_id | self.user_id.partner_id
        return {
            'access_token': token,
            'name': self.name,
            'start': self.start,
            'stop': self.stop,
            'allday': False,
            'show_as': 'busy',
            'user_id': self.user_id.id,
            'partner_ids': [Command.set(partners.ids)],
            'attendee_ids': [Command.create({'partner_id': partner.id, 'state': 'accepted'}) for partner in partners],
            'alarm_ids': [Command.set(appointment_type.alarm_ids.ids)],
            'location': appointment_type._get_place() if appointment_type.location_type == 'address' else False,
            'videocall_location': video_url,
            'description': plaintext2html('\n'.join(line for line in lines if line)) if any(lines) else False,
            'notes': plaintext2html(answers) if answers else False,  # for the team only
            'res_id': False,
            'res_model_id': False,
        }

    def _cancel_with_event(self):
        """The meeting was removed from the calendar. One that is over only loses its link."""
        now = fields.Datetime.now()
        for booking in self.sudo():
            if booking.state in ACTIVE_STATES and booking.stop > now:
                booking.with_context(om_appointment_sync=True).write({'state': 'cancelled', 'cancelled_by': 'team'})

    # ------------------------------------------------------------------
    # Emails
    # ------------------------------------------------------------------

    def _notify_customer(self, kind):
        """Email the customer: ``request``, ``confirmed``, ``moved`` or ``cancelled``."""
        self.ensure_one()
        if (
            self.env.context.get('om_appointment_no_mail')
            or not self.email_normalized
            or self.stop < fields.Datetime.now()
        ):
            return
        template = self.env.ref(f'om_appointment.mail_template_{kind}', raise_if_not_found=False)
        if not template:
            return
        values = {}
        if kind != 'request' and (content := self._get_ics(cancelled=kind == 'cancelled')):
            # an update of the same entry in the calendar of the customer, not a second one
            values['attachments'] = [('appointment.ics', base64.b64encode(content))]
        self._send_template(template, values)

    def _notify_staff(self, kind):
        """Email the person booked, or the responsible: ``new``, ``moved`` or ``cancelled``."""
        self.ensure_one()
        user = self.user_id or self.type_id.user_id
        if (
            not self.type_id.notify_staff
            or not user.email
            or self.stop < fields.Datetime.now()
            or user == self.env.user
            and not self.env.context.get('om_appointment_customer')
        ):
            return
        template = self.env.ref('om_appointment.mail_template_staff', raise_if_not_found=False)
        if template:
            self._send_template(
                template.with_context(om_appointment_notice=kind, om_appointment_user=user.id),
                {'email_to': user.email_formatted},
            )

    def _send_template(self, template, values):
        self.ensure_one()
        template = template.with_env(template.env(context=clean_context(template.env.context)))
        mail_id = template.sudo().send_mail(self.id, force_send=False, email_values=values)
        self.env['mail.mail'].sudo().browse(mail_id).send_after_commit()

    def _appointment_when(self, user_id=None):
        """The date and time as the customer, or a member of the team, reads them."""
        self.ensure_one()
        user = self.env['res.users'].sudo().browse(user_id)
        tz = user.tz if user else self.tz
        return self._format_when(tz or self.type_id.tz, user.lang if user else self.lang)

    def _format_when(self, tz, lang=None):
        self.ensure_one()
        tzinfo = pytz.timezone(tz)
        start, stop = (value.replace(tzinfo=pytz.utc).astimezone(tzinfo) for value in (self.start, self.stop))
        time_from = format_time(self.env, start.time(), time_format='short', lang_code=lang)
        time_to = format_time(self.env, stop.time(), time_format='short', lang_code=lang)
        day = format_date(self.env, start.date(), lang_code=lang, date_format='full')
        if stop.date() != start.date() and stop.time() != stop.time().min:
            time_to = f"{format_date(self.env, stop.date(), lang_code=lang, date_format='full')}, {time_to}"
        return self.env._(
            "%(day)s, %(time_from)s - %(time_to)s (%(tz)s)",
            day=day,
            time_from=time_from,
            time_to=time_to,
            tz=tz.replace('_', ' '),
        )

    def _get_ics(self, cancelled=False):
        """The calendar file of the customer, with the same identifier each time: a calendar that
        already has the appointment moves or removes it."""
        self.ensure_one()
        if not vobject:
            return None
        calendar = vobject.iCalendar()
        calendar.add('method').value = 'CANCEL' if cancelled else 'PUBLISH'
        event = calendar.add('vevent')
        secret = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        event.add('uid').value = f'{hashlib.sha256(f"{secret}-{self.id}".encode()).hexdigest()[:32]}@om-appointment'
        # grows with each change
        event.add('sequence').value = str(int(fields.Datetime.now().timestamp()) - 1_700_000_000)
        event.add('status').value = 'CANCELLED' if cancelled else 'CONFIRMED'
        event.add('created').value = fields.Datetime.now().replace(tzinfo=pytz.utc)
        event.add('dtstart').value = self.start.replace(tzinfo=pytz.utc)
        event.add('dtend').value = self.stop.replace(tzinfo=pytz.utc)
        event.add('summary').value = self._get_customer_title()
        event.add('description').value = self.customer_url
        video_url = self.sudo().event_id.videocall_location
        event.add('location').value = (
            video_url if self.type_id.location_type == 'online' and video_url else self.type_id._get_place()
        )
        return calendar.serialize().encode()

    def _get_customer_title(self):
        """The appointment as the customer knows it: with whom, or where."""
        self.ensure_one()
        booked = self.sudo()._get_booked()
        return f'{self.type_id.name} - {booked.name}' if booked else self.type_id.name

    # ------------------------------------------------------------------
    # Actions of the team
    # ------------------------------------------------------------------

    def action_confirm(self):
        self.filtered(lambda booking: booking.state == 'request').write({'state': 'confirmed'})

    def action_done(self):
        self.filtered(lambda booking: booking.state in ('confirmed', 'no_show')).write({'state': 'done'})

    def action_no_show(self):
        self.filtered(lambda booking: booking.state in ('confirmed', 'done')).write({'state': 'no_show'})

    def action_cancel(self):
        self.filtered(lambda booking: booking.state in ACTIVE_STATES).write(
            {'state': 'cancelled', 'cancelled_by': 'team'}
        )

    def action_open_event(self):
        self.ensure_one()
        return self.event_id._get_records_action()

    def action_open_customer_page(self):
        self.ensure_one()
        # the address holds the key of the customer
        self.check_access('read')
        return {'type': 'ir.actions.act_url', 'url': self.customer_url, 'target': 'new'}

    # ------------------------------------------------------------------
    # Online bookings
    # ------------------------------------------------------------------

    @api.model
    def _book_online(self, appointment_type, start, values, bookable=None, seats=1, answers=(), partner=None):
        """Book a time for a visitor of the public page.

        :param datetime start: naive UTC
        :param dict values: ``contact_name``, ``email``, ``phone``, ``tz`` and ``lang``
        :param bookable: who or what the customer chose, if any
        :param list answers: ``(question, answer)``
        :param partner: contact of the visitor who is signed in
        :raise SlotTaken: when the time is not free
        """
        booked = appointment_type._find_free(start, bookable, seats)
        # taken here, before the slow part: a second visitor waits, then finds the time taken
        self.env['om.appointment.agenda'].sudo()._take(
            booked if booked._name == 'res.users' else self.env['res.users'],
            booked if booked._name == 'om.appointment.resource' else self.env['om.appointment.resource'],
        )
        booking = self.with_context(om_appointment_customer=True).create(
            {
                **self._prepare_online_values(appointment_type, start, values, booked, seats),
                'partner_id': (partner or self._find_or_create_contact(appointment_type, values)).id,
                'answer_ids': [
                    Command.create({'question_id': question.id, 'name': question.name, 'value': answer})
                    for question, answer in answers
                    if answer
                ],
            }
        )
        return self.browse(booking.id)

    @api.model
    def _prepare_online_values(self, appointment_type, start, values, booked, seats):
        return {
            'type_id': appointment_type.id,
            'state': 'request' if appointment_type.needs_approval else 'confirmed',
            'user_id': booked.id if booked._name == 'res.users' else False,
            'resource_id': booked.id if booked._name == 'om.appointment.resource' else False,
            'start': start,
            'duration': appointment_type.duration,
            'seats': seats,
            'is_online': True,
            **{fname: values.get(fname) or False for fname in ('contact_name', 'email', 'phone', 'tz', 'lang')},
        }

    @api.model
    def _find_or_create_contact(self, appointment_type, values):
        """The contact with this email, left as it is, or a new one.

        Anybody can type any email: a contact who is a colleague is never used, or a stranger
        could fill the calendar of any member of the team."""
        Partner = self.env['res.partner']
        partner = Partner.search(
            [
                ('email_normalized', '=', email_normalize(values['email'])),
                ('company_id', 'in', [False, appointment_type.company_id.id]),
                '!',
                ('user_ids', 'any', [('share', '=', False)]),
            ],
            order='id',
            limit=1,
        )
        return partner or Partner.create(
            {
                'name': values['contact_name'],
                'email': values['email'],
                'phone': values.get('phone') or False,
                'lang': values.get('lang') or False,
                'tz': values.get('tz') or False,
                'company_id': False,
            }
        )

    @api.model
    def _has_too_many(self, email):
        """Whether this email already has the most bookings to come."""
        limit = int(self.env['ir.config_parameter'].sudo().get_param('om_appointment.max_per_email', 5))
        return (
            bool(limit)
            and self.sudo().search_count(
                self._get_holding_domain()
                & Domain(
                    [
                        ('email_normalized', '=', email_normalize(email)),
                        ('is_online', '=', True),
                        ('start', '>', fields.Datetime.now()),
                    ]
                ),
                limit=limit,
            )
            >= limit
        )

    def _can_customer_change(self, change):
        """Whether the customer can still ``move`` or ``cancel`` this booking."""
        self.ensure_one()
        allowed = self.type_id.allow_move if change == 'move' else self.type_id.allow_cancel
        return (
            allowed
            and self.state in ACTIVE_STATES
            and self.start - timedelta(hours=self.type_id.change_limit) > fields.Datetime.now()
        )

    def _get_move_bookable(self):
        """The customer keeps the person or resource they chose."""
        self.ensure_one()
        booked = self._get_booked()
        if self.type_id.assign_method == 'choose' and booked in self.type_id._get_bookable():
            return booked
        return None

    def _move_online(self, start):
        """:raise SlotTaken: when the time is not free"""
        self.ensure_one()
        if not self._can_customer_change('move'):
            raise UserError(self.env._("This appointment can no longer be moved online. Please contact us."))
        if start == self.start:
            return
        booked = self.type_id._find_free(
            start, self._get_move_bookable(), self.seats, ignore=self, prefer=self._get_booked()
        )
        self.with_context(om_appointment_customer=True).write(
            {
                'start': start,
                'duration': self.type_id.duration,
                'user_id' if booked._name == 'res.users' else 'resource_id': booked.id,
            }
        )

    def _cancel_online(self, reason=False):
        self.ensure_one()
        if not self._can_customer_change('cancel'):
            raise UserError(self.env._("This appointment can no longer be cancelled online. Please contact us."))
        self.with_context(om_appointment_customer=True).write(
            {'state': 'cancelled', 'cancelled_by': 'customer', 'cancel_reason': (reason or '').strip()[:200] or False}
        )

    def _get_customer_email(self):
        self.ensure_one()
        return formataddr((self.contact_name, self.email_normalized))

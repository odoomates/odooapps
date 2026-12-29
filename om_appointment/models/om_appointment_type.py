from bisect import bisect_left
from collections import defaultdict
from datetime import time, timedelta

import pytz
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools import is_html_empty
from odoo.tools.intervals import Intervals

from odoo.addons.base.models.res_partner import _tz_get

from ..tools import check_links, get_links, localize

MAX_DAYS_AHEAD = 366
DAY = timedelta(days=1)
INSTANT = timedelta(microseconds=1)


class SlotTaken(UserError):
    """The time asked for cannot be booked (any more)."""


def _naive_utc(value):
    """Naive UTC datetime; the end of a day written 23:59:59.999999 is midnight."""
    value = value.astimezone(pytz.utc).replace(tzinfo=None)
    return value + timedelta(microseconds=1) if value.microsecond == 999999 else value


class OmAppointmentType(models.Model):
    _name = 'om.appointment.type'
    _description = "Appointment Type"
    _inherit = ['mail.thread']
    _order = 'sequence, id'

    @api.model
    def _default_hour_ids(self):
        return [Command.create({'weekday': str(day), 'hour_from': 9, 'hour_to': 17}) for day in range(5)]

    @api.model
    def _default_alarm_ids(self):
        return self.env.ref('om_appointment.alarm_email_1_day', raise_if_not_found=False) or False

    name = fields.Char(string="Appointment", required=True, translate=True, tracking=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer()
    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)
    user_id = fields.Many2one(
        'res.users',
        string="Responsible",
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]",
        help="Receives the bookings of rooms and other resources, and the requests to confirm.",
    )
    slug = fields.Char(
        string="Page Address",
        copy=False,
        index=True,
        compute='_compute_slug',
        store=True,
        readonly=False,
        help="The last part of the address of the booking page.",
    )
    share_url = fields.Char(string="Booking Page", compute='_compute_share_url')
    embed_code = fields.Char(compute='_compute_share_url', help="Paste it in the page of any website.")
    is_published = fields.Boolean(
        string="Open for Booking", copy=False, tracking=True, help="Customers can open the page and book."
    )
    is_listed = fields.Boolean(
        string="In the List of Appointments",
        default=True,
        help="Off: only those who have the link of the page find it.",
    )
    description = fields.Html(translate=True, help="Shown on the booking page.")
    confirmation_message = fields.Html(
        translate=True, help="Shown after the booking and in the confirmation email: what to bring, how to get there..."
    )

    # what
    duration = fields.Float(default=1.0, required=True, help="In hours.")
    location_type = fields.Selection(
        [
            ('online', "Online"),
            ('address', "At an address"),
            ('phone', "By phone"),
        ],
        string="Where",
        required=True,
        default='online',
    )
    location_id = fields.Many2one('res.partner', string="Address")
    video_url = fields.Char(string="Video Link", help="Your own meeting link. Empty: a video call of Odoo Discuss.")
    phone_required = fields.Boolean(
        string="Phone Number Needed", compute='_compute_phone_required', store=True, readonly=False
    )

    # who
    book_with = fields.Selection(
        [
            ('user', "People"),
            ('resource', "Rooms and other resources"),
        ],
        string="Book",
        required=True,
        default='user',
    )
    user_ids = fields.Many2many(
        'res.users',
        string="People",
        domain="[('share', '=', False), ('company_ids', 'in', company_id)]",
        default=lambda self: self.env.user,
    )
    resource_ids = fields.Many2many(
        'om.appointment.resource', string="Resources", domain="[('company_id', 'in', (company_id, False))]"
    )
    assign_method = fields.Selection(
        [
            ('choose', "The customer chooses"),
            ('auto', "Given to the least busy"),
        ],
        string="Assignment",
        required=True,
        default='choose',
    )
    share_slots = fields.Boolean(
        string="Several Bookings at the Same Time",
        help="A resource is booked until all its seats are taken. Off: one booking takes the whole resource.",
    )
    ask_seats = fields.Boolean(string="Ask the Number of People")
    max_seats = fields.Integer(string="Most People per Booking", default=10)

    # when
    availability = fields.Selection(
        [
            ('hours', "The opening hours below"),
            ('schedule', "The working schedule of each one"),
            ('both', "The opening hours, inside the working schedule"),
        ],
        required=True,
        default='hours',
    )
    tz = fields.Selection(
        _tz_get,
        string="Time Zone",
        required=True,
        default=lambda self: self.env.user.tz or self.env.company.tz or 'UTC',
        help="Time zone of the opening hours, and of the page for an appointment at an address.",
    )
    hour_ids = fields.One2many(
        'om.appointment.hours',
        'type_id',
        string="Opening Hours",
        copy=True,
        default=lambda self: self._default_hour_ids(),
    )
    closed_on_holidays = fields.Boolean(
        string="Closed on Public Holidays",
        default=True,
        help="Public holidays are the time off of the working schedule without a person or resource.",
    )
    slot_step = fields.Integer(string="A Start Every", default=30, required=True, help="In minutes.")
    buffer_before = fields.Integer(string="Free Time Before", help="In minutes.")
    buffer_after = fields.Integer(string="Free Time After", help="In minutes.")
    min_notice = fields.Float(string="Minimum Notice", default=2.0, help="In hours.")
    max_days = fields.Integer(string="Days Ahead", default=30, required=True, help="How far ahead customers can book.")
    max_per_day = fields.Integer(
        string="Most Bookings per Day", help="For each person or resource, with this appointment type. 0: no limit."
    )

    # afterwards
    needs_approval = fields.Boolean(
        string="Confirm by Hand", help="A booking is a request until the team accepts it. Its time is held meanwhile."
    )
    allow_move = fields.Boolean(string="Customers Can Move It", default=True)
    allow_cancel = fields.Boolean(string="Customers Can Cancel It", default=True)
    change_limit = fields.Float(
        string="Until", default=4.0, help="Hours before the appointment after which customers cannot move or cancel it."
    )
    alarm_ids = fields.Many2many('calendar.alarm', string="Reminders", default=lambda self: self._default_alarm_ids())
    notify_staff = fields.Boolean(
        string="Email the Team", default=True, help="The person booked, or the responsible for a resource."
    )
    question_ids = fields.One2many('om.appointment.question', 'type_id', string="Questions", copy=True)

    booking_ids = fields.One2many('om.appointment.booking', 'type_id', string="Bookings")
    booking_count = fields.Integer(string="Coming Bookings", compute='_compute_booking_count')
    request_count = fields.Integer(string="To Confirm", compute='_compute_booking_count')

    _slug_unique = models.Constraint('UNIQUE (slug)', "Another appointment type already has this page address.")
    _duration_valid = models.Constraint(
        'CHECK (duration >= 0.08 AND duration <= 24)', "The duration must be between 5 minutes and 24 hours."
    )
    _step_valid = models.Constraint(
        'CHECK (slot_step >= 5 AND slot_step <= 1440)',
        "The time between two starts must be between 5 minutes and one day.",
    )
    _days_valid = models.Constraint(
        f'CHECK (max_days >= 1 AND max_days <= {MAX_DAYS_AHEAD})', "Customers can book from 1 to 366 days ahead."
    )
    _positive_values = models.Constraint(
        'CHECK (buffer_before >= 0 AND buffer_after >= 0 AND buffer_before <= 1440 AND buffer_after <= 1440 '
        'AND min_notice >= 0 AND change_limit >= 0 AND COALESCE(max_per_day, 0) >= 0)',
        "Free time, notice and limits cannot be negative, and the free time is one day at most.",
    )

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------

    @api.depends('name')
    def _compute_slug(self):
        for appointment_type in self:
            # a link already given out keeps working when the name changes
            if not appointment_type.slug and appointment_type.name:
                appointment_type.slug = appointment_type._unique_slug(appointment_type.name)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if 'name' not in (default or {}):
            for appointment_type, vals in zip(self, vals_list, strict=True):
                vals['name'] = self.env._("%s (copy)", appointment_type.name)
        return vals_list

    def _unique_slug(self, name):
        slugify = self.env['ir.http']._slugify
        base = slugify(name, max_length=60) or 'appointment'
        if base in self._reserved_slugs():
            base = f'{base}-1'
        taken = set(
            self.env['om.appointment.type']
            .sudo()
            .with_context(active_test=False)
            .search([('slug', '=like', f'{base}%'), ('id', 'not in', self._origin.ids)])
            .mapped('slug')
        )
        slug, number = base, 1
        while slug in taken:
            number += 1
            slug = f'{base}-{number}'
        return slug

    @api.model
    def _reserved_slugs(self):
        return {'booking'}

    @api.constrains('slug')
    def _check_slug(self):
        for appointment_type in self:
            slug = appointment_type.slug
            if not slug or slug != self.env['ir.http']._slugify(slug) or slug in self._reserved_slugs():
                raise ValidationError(
                    self.env._(
                        "The page address can only have small letters, digits and dashes, "
                        "and cannot be a reserved word."
                    )
                )

    @api.depends('slug', 'name')
    def _compute_share_url(self):
        for appointment_type in self:
            url = appointment_type.slug and f'{appointment_type.get_base_url()}/appointment/{appointment_type.slug}'
            appointment_type.share_url = url
            appointment_type.embed_code = url and str(
                Markup(
                    '<iframe src="%s?embed=1" title="%s" style="width:100%%;height:900px;border:0" loading="lazy">'
                    '</iframe>',
                )
                % (url, appointment_type.name or '')
            )

    @api.depends('location_type')
    def _compute_phone_required(self):
        for appointment_type in self:
            appointment_type.phone_required = appointment_type.location_type == 'phone'

    def _compute_booking_count(self):
        counts = defaultdict(lambda: [0, 0])
        for appointment_type, state, count in self.env['om.appointment.booking']._read_group(
            [
                ('type_id', 'in', self.ids),
                ('state', 'in', ('request', 'confirmed')),
                ('stop', '>=', fields.Datetime.now()),
            ],
            ['type_id', 'state'],
            ['__count'],
        ):
            counts[appointment_type.id][state == 'request'] += count
        for appointment_type in self:
            confirmed, requests = counts[appointment_type.id]
            appointment_type.booking_count = confirmed + requests
            appointment_type.request_count = requests

    @api.constrains(
        'is_published',
        'book_with',
        'user_ids',
        'resource_ids',
        'availability',
        'hour_ids',
        'location_type',
        'location_id',
    )
    def _check_ready(self):
        for appointment_type in self.filtered('is_published'):
            if not appointment_type._get_bookable():
                raise ValidationError(
                    self.env._(
                        "Choose the people or the resources of %s before opening it for booking.", appointment_type.name
                    )
                )
            if appointment_type.availability != 'schedule' and not appointment_type.hour_ids:
                raise ValidationError(
                    self.env._("Add the opening hours of %s before opening it for booking.", appointment_type.name)
                )
            if appointment_type.location_type == 'address' and not appointment_type.location_id:
                raise ValidationError(
                    self.env._("Add the address of %s before opening it for booking.", appointment_type.name)
                )

    @api.constrains('video_url')
    def _check_video_url(self):
        for appointment_type in self:
            if appointment_type.video_url and not appointment_type.video_url.startswith(('https://', 'http://')):
                raise ValidationError(self.env._("The video link must start with https://"))

    @api.model
    def _get_link_fields(self):
        """The records of a type that the user must be able to read to choose them: customers see them."""
        return {'company_id', 'user_id', 'user_ids', 'resource_ids', 'location_id', 'alarm_ids'}

    @api.model_create_multi
    def create(self, vals_list):
        appointment_types = super().create(vals_list)
        check_links(appointment_types, self._get_link_fields())
        return appointment_types

    def write(self, vals):
        links = vals.keys() & self._get_link_fields()
        old_links = get_links(self, links)
        res = super().write(vals)
        check_links(self, links, old_links)
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_keep_history(self):
        if self.env['om.appointment.booking'].sudo().search_count([('type_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._("This appointment type has bookings. Archive it instead."))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_open_page(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': f'/appointment/{self.slug}', 'target': 'new'}

    def action_toggle_published(self):
        for appointment_type in self:
            appointment_type.is_published = not appointment_type.is_published

    def action_view_bookings(self):
        action = self.env['ir.actions.actions']._for_xml_id('om_appointment.action_om_appointment_booking')
        return {
            **action,
            'domain': [('type_id', 'in', self.ids)],
            'context': {'default_type_id': self.id, 'search_default_upcoming': 1},
        }

    # ------------------------------------------------------------------
    # Public page
    # ------------------------------------------------------------------

    @api.model
    def _get_public_domain(self):
        """The appointment types a visitor can open."""
        return Domain('is_published', '=', True)

    def _get_bookable(self):
        """The people or the resources this appointment is booked with."""
        self.ensure_one()
        if self.book_with == 'resource':
            return self.sudo().resource_ids.filtered('active')
        return self.sudo().user_ids.filtered(lambda user: user.active and not user.share)

    def _get_public_job(self, user):
        """What the page says under the name of a person."""
        return ''

    def _get_duration(self):
        self.ensure_one()
        return timedelta(minutes=round(self.duration * 60))

    def _get_page_tz(self, visitor_tz):
        """Online and by phone, the visitor reads their own time. At an address, the time of the place."""
        self.ensure_one()
        if self.location_type == 'address' or visitor_tz not in self._known_timezones():
            return self.tz
        return visitor_tz

    @api.model
    def _known_timezones(self):
        return {code for code, _label in _tz_get(self)}

    def _get_seats_choices(self):
        self.ensure_one()
        if self.book_with != 'resource' or not self.ask_seats:
            return []
        most = max(self._get_bookable().mapped('capacity'), default=1)
        return list(range(1, max(min(most, self.max_seats or most), 1) + 1))

    # ------------------------------------------------------------------
    # Free times
    # ------------------------------------------------------------------

    def _get_horizon(self):
        """The first and the last moment an appointment can start, in naive UTC."""
        self.ensure_one()
        now = fields.Datetime.now()
        tz = pytz.timezone(self.tz)
        last_day = now.replace(tzinfo=pytz.utc).astimezone(tz).date() + timedelta(days=self.max_days + 1)
        return now + timedelta(hours=self.min_notice), _naive_utc(localize(last_day, time.min, tz))

    def _get_slots(self, start, stop, bookable=None, seats=1, ignore=None):
        """The free times that start in a period.

        This is the only source of free times: the page shows what it returns, and a booking is
        accepted only for a time that it returns.

        :param datetime start: naive UTC, included
        :param datetime stop: naive UTC, excluded
        :param bookable: the people or resources to look at, all those of the type by default
        :param int seats: number of people
        :param ignore: a booking that does not count, the one being moved
        :return: ``{naive UTC start: [id of the people or resources that are free]}``, in order
        :rtype: dict
        """
        self.ensure_one()
        self = self.sudo()
        ignore = (ignore or self.env['om.appointment.booking']).sudo()
        bookable = self._get_bookable() if bookable is None else bookable.sudo() & self._get_bookable()
        first, last = self._get_horizon()
        start, stop = max(start, first), min(stop, last)
        if start >= stop or not bookable:
            return {}
        duration, step = self._get_duration(), timedelta(minutes=self.slot_step)
        if self.book_with == 'resource':
            bookable = bookable.filtered(lambda resource: resource.capacity >= seats)
        opening = self._get_opening_intervals(bookable, start, stop + duration)
        blocked = self._get_blocked_starts(bookable, start, stop, ignore)
        shared = self._get_shared_seats(bookable, start, stop + duration, ignore)
        full_days = self._get_full_days(bookable, start, stop, ignore)
        tz = pytz.timezone(self.tz)

        slots = defaultdict(list)
        for record in bookable:
            record_blocked, record_shared = blocked[record.id], shared.get(record.id)
            for open_from, open_to in opening[record.id]:
                slot = open_from
                if slot < start:
                    # stay on the grid that begins with the opening
                    slot += -((open_from - start) // step) * step
                position = 0
                while slot < stop and slot + duration <= open_to:
                    while position < len(record_blocked) and record_blocked[position][1] <= slot:
                        position += 1
                    if position < len(record_blocked) and record_blocked[position][0] < slot:
                        # go on at the first start of the grid that is free again
                        slot += -((slot - record_blocked[position][1]) // step) * step
                        continue
                    if not (
                        full_days and (record.id, slot.replace(tzinfo=pytz.utc).astimezone(tz).date()) in full_days
                    ) and not (
                        record_shared
                        and self._count_seats(record_shared, slot, slot + duration) + seats > record.capacity
                    ):
                        slots[slot].append(record.id)
                    slot += step
        return dict(sorted(slots.items()))

    def _get_opening_intervals(self, bookable, start, stop):
        """When each person or resource can be booked, before looking at what they already have.

        :return: ``{id: [(naive UTC start, naive UTC stop)]}``
        """
        # one day more on each side: an opening that began before the period keeps its grid, and goes over midnight
        start, stop = (start - DAY).replace(tzinfo=pytz.utc), (stop + DAY).replace(tzinfo=pytz.utc)
        hours = self._get_hours_intervals(start, stop) if self.availability != 'schedule' else None
        if self.availability == 'hours':
            result = dict.fromkeys(bookable.ids, hours)
        else:
            result = self._get_schedule_intervals(bookable, start, stop)
            if hours is not None:
                result = {record_id: intervals & hours for record_id, intervals in result.items()}
        return {
            record_id: [(begin, end) for begin, end, _records in intervals] for record_id, intervals in result.items()
        }

    def _get_hours_intervals(self, start, stop):
        """The weekly opening hours, in naive UTC."""
        tz = pytz.timezone(self.tz)
        lines = [(int(line.weekday), *line._get_times()) for line in self.hour_ids]
        intervals = []
        day, last_day = start.astimezone(tz).date() - DAY, stop.astimezone(tz).date()
        while day <= last_day:
            for weekday, time_from, time_to, next_day in lines:
                if weekday == day.weekday():
                    intervals.append(
                        (
                            _naive_utc(localize(day, time_from, tz)),
                            _naive_utc(localize(day + DAY if next_day else day, time_to, tz)),
                            self.env['om.appointment.hours'],
                        )
                    )
            day += DAY
        return Intervals(intervals)

    def _get_work_resources(self, bookable):
        """The ``resource.resource`` behind each person or resource, with its schedule and days off.

        :return: ``{id: resource.resource}``, empty for a person without one
        """
        if self.book_with == 'resource':
            return {record.id: record.resource_id for record in bookable}
        resources = self.env['resource.resource'].search(
            [
                ('user_id', 'in', bookable.ids),
                ('company_id', 'in', [self.company_id.id, False]),
            ],
            order='company_id, id',
        )
        result = dict.fromkeys(bookable.ids, self.env['resource.resource'])
        for resource in reversed(resources):
            result[resource.user_id.id] = resource
        return result

    def _get_schedule_intervals(self, bookable, start, stop):
        """The working schedules without the time off, in naive UTC."""
        resources = self._get_work_resources(bookable)
        work = (
            self.env['resource.resource']
            .union(*resources.values())
            ._get_valid_work_intervals(start, stop, compute_leaves=False)[0]
        )
        calendar = self.company_id.resource_calendar_id
        result, by_tz = {}, {}
        for record in bookable:
            resource = resources[record.id]
            if resource:
                intervals = work[resource.id]
            else:
                # no schedule of their own: the hours of the company, in their time zone
                tz = record.tz or self.tz
                if tz not in by_tz:
                    # a company without a schedule works around the clock
                    by_tz[tz] = (
                        calendar._work_intervals_batch(start, stop, tz=pytz.timezone(tz), compute_leaves=False)[False]
                        if calendar
                        else Intervals([(start, stop, self.env['resource.calendar.attendance'])])
                    )
                intervals = by_tz[tz]
            result[record.id] = Intervals(
                [
                    (_naive_utc(begin), _naive_utc(end), self.env['om.appointment.hours'])
                    for begin, end, _records in intervals
                ]
            )
        return result

    def _get_blocked_starts(self, bookable, start, stop, ignore):
        """The periods in which an appointment cannot start, from the time off, the calendars and
        the other bookings, with the free time asked around an appointment.

        :return: ``{id: [(after, before)]}``, sorted, without overlap; both ends can be booked
        """
        duration = self._get_duration()
        before, after = timedelta(minutes=self.buffer_before), timedelta(minutes=self.buffer_after)
        blocked = defaultdict(list)

        def block(record_id, busy_from, busy_to, kept_from=None, kept_to=None):
            # kept: the other appointment asks for free time around it as well
            blocked[record_id].append(
                (min(busy_from - after, kept_from or busy_from) - duration, max(busy_to + before, kept_to or busy_to))
            )

        margin = DAY + DAY
        for record_id, leave_from, leave_to in self._get_days_off(bookable, start - margin, stop + margin):
            blocked[record_id].append((leave_from - duration, leave_to))
        if self.book_with == 'user':
            for record_id, busy_from, busy_to in self._get_busy_events(bookable, start - margin, stop + margin, ignore):
                block(record_id, busy_from, busy_to)
        shared = self._is_shared()
        for booking in self._get_other_bookings(bookable, start - margin, stop + margin, ignore):
            record = booking.resource_id or booking.user_id
            if shared and not booking.is_exclusive:
                # seats are counted while both overlap; the free time counts only between two that do not,
                # and then the start that touches the other booking is blocked as well
                gap_before = max(after, booking.start - booking.block_start)
                gap_after = max(before, booking.block_stop - booking.stop)
                if gap_before:
                    blocked[record.id].append(
                        (booking.start - gap_before - duration, booking.start - duration + INSTANT)
                    )
                if gap_after:
                    blocked[record.id].append((booking.stop - INSTANT, booking.stop + gap_after))
            else:
                block(record.id, booking.start, booking.stop, booking.block_start, booking.block_stop)
        return defaultdict(list, {record_id: self._merge_blocked(periods) for record_id, periods in blocked.items()})

    @api.model
    def _merge_blocked(self, periods):
        # open periods: (9, 10) and (10, 11) leave a start at 10
        merged = []
        for begin, end in sorted(period for period in periods if period[0] < period[1]):
            if merged and begin < merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((begin, end))
        return merged

    def _is_shared(self):
        return self.book_with == 'resource' and self.share_slots

    def _get_days_off(self, bookable, start, stop):
        """Time off of the people and resources, and public holidays: ``(id, from, to)``."""
        resources = self._get_work_resources(bookable)
        records_by_resource = {resource.id: record_id for record_id, resource in resources.items() if resource}
        company = self.company_id
        leaves = self.env['resource.calendar.leaves'].search(
            [
                ('date_from', '<', stop),
                ('date_to', '>', start),
                ('time_type', '=', 'leave'),
                '|',
                ('resource_id', 'in', list(records_by_resource)),
                '&',
                ('resource_id', '=', False),
                ('company_id', 'in', [company.id, False]),
            ]
        )
        for leave in leaves:
            # 23:59:59 is how the end of a day off is written
            leave_to = leave.date_to + timedelta(seconds=1) if leave.date_to.second == 59 else leave.date_to
            if leave.resource_id:
                yield records_by_resource[leave.resource_id.id], leave.date_from, leave_to
            elif self.closed_on_holidays:
                for record_id, resource in resources.items():
                    calendar = resource.calendar_id or company.resource_calendar_id
                    if not leave.calendar_id or leave.calendar_id == calendar:
                        yield record_id, leave.date_from, leave_to

    def _get_busy_events(self, users, start, stop, ignore):
        """Meetings of the calendar shown as busy: ``(user id, from, to)``."""
        users_by_partner = {user.partner_id.id: user for user in users}
        events_by_partner = users.partner_id._get_busy_calendar_events(start, stop)
        # read the meetings of everybody at once
        prefetch_ids = [event_id for events in events_by_partner.values() for event_id in events.ids]
        for partner_id, user in users_by_partner.items():
            events = events_by_partner.get(partner_id)
            if not events:
                continue
            for event in (events - ignore.event_id).with_prefetch(prefetch_ids):
                if any(
                    attendee.partner_id.id == partner_id and attendee.state == 'declined'
                    for attendee in event.attendee_ids
                ):
                    continue
                if event.allday:
                    # the hours of a whole day are not in UTC: it is the day of the person
                    tz = pytz.timezone(user.tz or self.tz)
                    yield (
                        user.id,
                        _naive_utc(localize(event.start_date or event.start.date(), time.min, tz)),
                        _naive_utc(localize((event.stop_date or event.stop.date()) + DAY, time.min, tz)),
                    )
                else:
                    yield user.id, event.start, event.stop

    def _get_bookings_domain(self, bookable):
        fname = 'resource_id' if self.book_with == 'resource' else 'user_id'
        return Domain(fname, 'in', bookable.ids) & self.env['om.appointment.booking']._get_holding_domain()

    def _get_other_bookings(self, bookable, start, stop, ignore):
        return self.env['om.appointment.booking'].search(
            self._get_bookings_domain(bookable)
            & Domain('block_start', '<', stop)
            & Domain('block_stop', '>', start)
            & Domain('id', 'not in', ignore.ids)
        )

    def _get_shared_seats(self, bookable, start, stop, ignore):
        """The seats taken in each resource that several bookings share: ``{id: [(from, to, seats)]}``."""
        if not self._is_shared():
            return {}
        seats = defaultdict(lambda: defaultdict(int))
        for booking in self._get_other_bookings(bookable, start, stop, ignore):
            if not booking.is_exclusive:
                seats[booking.resource_id.id][booking.start, booking.stop] += booking.seats
        return {
            resource_id: sorted((*period, count) for period, count in periods.items())
            for resource_id, periods in seats.items()
        }

    @api.model
    def _count_seats(self, taken, start, stop):
        """The most seats taken at any moment between two times."""
        overlapping = [period for period in taken[: bisect_left(taken, (stop,))] if period[1] > start]
        return max(
            (
                sum(count for begin, end, count in overlapping if begin <= moment < end)
                for moment in (max(period[0], start) for period in overlapping)
            ),
            default=0,
        )

    def _get_full_days(self, bookable, start, stop, ignore):
        """The days on which a person or resource has the most bookings allowed: ``{(id, day)}``."""
        if not self.max_per_day:
            return set()
        tz = pytz.timezone(self.tz)
        counts = defaultdict(int)
        for booking in self.env['om.appointment.booking'].search(
            self._get_bookings_domain(bookable)
            & Domain('type_id', '=', self.id)
            & Domain('id', 'not in', ignore.ids)
            & Domain('start', '>=', start - DAY)
            & Domain('start', '<', stop + DAY),
        ):
            record = booking.resource_id or booking.user_id
            counts[record.id, booking.start.replace(tzinfo=pytz.utc).astimezone(tz).date()] += 1
        return {key for key, count in counts.items() if count >= self.max_per_day}

    # ------------------------------------------------------------------
    # Booking a time
    # ------------------------------------------------------------------

    def _find_free(self, start, bookable=None, seats=1, ignore=None, prefer=None):
        """Who takes an appointment at this time: the person or resource given, or the least busy.

        :raise SlotTaken: when nobody is free, or the time is not one that can be booked
        """
        self.ensure_one()
        free_ids = self._get_slots(start, start + timedelta(microseconds=1), bookable, seats, ignore).get(start)
        if not free_ids:
            raise SlotTaken(self.env._("This time is no longer free. Please choose another one."))
        free = self._get_bookable().browse(free_ids)
        if prefer and prefer in free:
            return prefer
        return self._get_least_busy(free, start, seats)

    def _get_least_busy(self, free, start, seats=1):
        if len(free) <= 1:
            return free
        fname = 'resource_id' if self.book_with == 'resource' else 'user_id'
        Booking = self.env['om.appointment.booking'].sudo()
        tz = pytz.timezone(self.tz)
        day = start.replace(tzinfo=pytz.utc).astimezone(tz).date()
        week = day - timedelta(days=day.weekday())
        counts = dict(
            Booking._read_group(
                self._get_bookings_domain(free)
                & Domain('start', '>=', _naive_utc(localize(week, time.min, tz)))
                & Domain('start', '<', _naive_utc(localize(week + timedelta(days=7), time.min, tz))),
                [fname],
                ['__count'],
            )
        )
        last = dict(Booking._read_group([(fname, 'in', free.ids)], [fname], ['id:max']))
        # fewest bookings that week, then the smallest resource that fits, then the one who waits the longest
        return min(
            free,
            key=lambda record: (
                counts.get(record, 0),
                record.capacity if self.book_with == 'resource' else 0,
                last.get(record, 0),
                record.id,
            ),
        )

    def _is_busy(self, record, start, stop, ignore=None, seats=1):
        """Whether a person or resource already has something at this time. For the team, who can book anyway."""
        self.ensure_one()
        ignore = (ignore or self.env['om.appointment.booking']).sudo()
        self = self.sudo()
        for _record_id, busy_from, busy_to in self._get_days_off(record.sudo(), start, stop):
            if busy_from < stop and busy_to > start:
                return True
        if self.book_with == 'user' and any(
            busy_from < stop and busy_to > start
            for _record_id, busy_from, busy_to in self._get_busy_events(record.sudo(), start - DAY, stop + DAY, ignore)
        ):
            return True
        others = self._get_other_bookings(record, start, stop, ignore).filtered(
            lambda booking: booking.start < stop and booking.stop > start
        )
        if self._is_shared() and not any(others.mapped('is_exclusive')):
            return sum(others.mapped('seats')) + seats > record.capacity
        return bool(others)

    def _get_place(self):
        """Where the appointment is, in one line."""
        self.ensure_one()
        self = self.sudo()
        if self.location_type == 'address' and self.location_id:
            return self.location_id.contact_address_inline or self.location_id.name
        return dict(self._fields['location_type']._description_selection(self.env))[self.location_type]

    def _get_confirmation_message(self):
        self.ensure_one()
        return Markup() if is_html_empty(self.confirmation_message) else self.confirmation_message


class OmAppointmentHours(models.Model):
    _name = 'om.appointment.hours'
    _description = "Appointment Opening Hours"
    _order = 'weekday, hour_from'

    type_id = fields.Many2one('om.appointment.type', required=True, index=True, ondelete='cascade')
    weekday = fields.Selection(
        [
            ('0', "Monday"),
            ('1', "Tuesday"),
            ('2', "Wednesday"),
            ('3', "Thursday"),
            ('4', "Friday"),
            ('5', "Saturday"),
            ('6', "Sunday"),
        ],
        string="Day",
        required=True,
        default='0',
    )
    hour_from = fields.Float(string="From", required=True, default=9)
    hour_to = fields.Float(string="To", required=True, default=17, help="Earlier than the start: the next day.")

    _hours_valid = models.Constraint(
        'CHECK (hour_from >= 0 AND hour_from < 24 AND hour_to >= 0 AND hour_to <= 24 AND hour_from != hour_to)',
        "The opening hours go from 0:00 to 24:00, and the end is not the start.",
    )

    def write(self, vals):
        if vals.get('type_id'):
            self.env['om.appointment.type'].browse(vals['type_id']).check_access('write')
        return super().write(vals)

    def _get_times(self):
        """``(from, to, whether it ends the next day)``"""
        self.ensure_one()
        start, stop = round(self.hour_from * 60), round(self.hour_to * 60) % 1440
        return time(*divmod(start, 60)), time(*divmod(stop, 60)), stop <= start

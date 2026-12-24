from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import consteq

from odoo.addons.base.models.res_partner import _tz_get

RECENT_DEFAULT = 6


class OmQueue(models.Model):
    _name = 'om.queue'
    _inherit = ['om.screen.media.mixin']
    _description = "Queue"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    service_ids = fields.One2many('om.queue.service', 'queue_id', string="Services")
    counter_ids = fields.One2many('om.queue.counter', 'queue_id', string="Counters")
    tz = fields.Selection(
        _tz_get, string="Time Zone", required=True, default=lambda self: self.env.user.tz or 'UTC',
        help="The day of the numbers, the opening hours and the clock of the display follow this time zone.")
    reset_daily = fields.Boolean(
        string="New Numbers Every Day", default=True,
        help="Every service starts again at 1 each day. The open tokens of an earlier day are closed when the "
             "first token of the new day is issued, as set in Tokens of Earlier Days.")
    leftover_policy = fields.Selection(
        [('finish_serving', "Cancel waiting, finish served"), ('cancel_all', "Cancel all")],
        string="Tokens of Earlier Days", default='finish_serving', required=True,
        help="What happens to the open tokens of an earlier day when a new day starts. Cancel waiting, finish "
             "served: waiting and called tokens are cancelled, a token being served is marked done. Cancel all: "
             "every open token is cancelled.")
    hour_from = fields.Float(
        string="Opens At", help="Reception issues tokens from this hour. Leave both hours empty to issue at any time.")
    hour_to = fields.Float(string="Closes At", help="Reception issues tokens until this hour.")
    # display
    access_token = fields.Char(
        copy=False, readonly=True, groups='om_queue.group_om_queue_manager', default=lambda self: str(uuid4()))
    display_url = fields.Char(
        string="Display Link", compute='_compute_display_url', groups='om_queue.group_om_queue_manager')
    recent_count = fields.Integer(
        string="Last Calls Shown", default=RECENT_DEFAULT, help="How many earlier calls the display lists.")
    show_clock = fields.Boolean(string="Clock", default=True)
    message = fields.Char(
        string="Scrolling Message", translate=True,
        help="A line that scrolls at the bottom of the display: opening hours, a welcome, a notice.")
    chime = fields.Boolean(default=True, help="The display plays a short chime on each call.")
    voice = fields.Boolean(
        string="Voice Call", default=True,
        help="The display reads each call aloud, such as \"Token A 12, Counter 3\", with the voice of the browser.")
    voice_lang = fields.Selection(
        '_get_lang_selection', string="Voice Language", default=lambda self: self.env.lang or 'en_US',
        help="The language of the spoken calls and of the texts of the display.")
    media_ids = fields.One2many('om.queue.media', 'queue_id', string="Images and Videos")
    # figures
    waiting_count = fields.Integer(string="Waiting", compute='_compute_counts')
    today_count = fields.Integer(string="Tokens Today", compute='_compute_counts')

    _check_hours = models.Constraint(
        'CHECK(hour_from >= 0 AND hour_to >= 0 AND hour_from <= 24 AND hour_to <= 24)',
        "The opening hours are between 0 and 24.",
    )
    _check_recent_count = models.Constraint(
        'CHECK(recent_count >= 0 AND recent_count <= 20)',
        "The display lists between 0 and 20 earlier calls.",
    )

    @api.model
    def _get_lang_selection(self):
        return self.env['res.lang'].get_installed()

    @api.depends('access_token')
    def _compute_display_url(self):
        for queue in self:
            queue.display_url = queue.id and f"{queue.get_base_url()}/queue/{queue.id}/display/{queue.access_token}"

    def _compute_counts(self):
        Token = self.env['om.queue.token']
        for queue in self:
            domain = queue._token_domain()
            queue.waiting_count = Token.search_count(domain & Domain('state', '=', 'waiting'))
            queue.today_count = Token.search_count(
                Domain('queue_id', '=', queue.id) & Domain('date', '=', queue._today()))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _now_local(self):
        self.ensure_one()
        return datetime.now(ZoneInfo(self.tz or 'UTC'))

    def _today(self):
        return self._now_local().date()

    def _token_domain(self):
        """ The tokens the screens work with: those of today when the numbers start again every day. """
        self.ensure_one()
        domain = Domain('queue_id', '=', self.id)
        if self.reset_daily:
            domain &= Domain('date', '=', self._today())
        return domain

    def _is_open(self):
        self.ensure_one()
        if not self.hour_from and not self.hour_to:
            return True
        now = self._now_local()
        hour = now.hour + now.minute / 60
        return self.hour_from <= hour < (self.hour_to or 24)

    def _check_display_token(self, access_token):
        """ The display link is the only key of the display: compared in constant time. """
        self.ensure_one()
        return bool(access_token) and consteq(self.sudo().access_token or '', access_token)

    def _notify_display(self, call=None):
        """ Tell the displays and the counter screens to read the queue again, once per transaction. """
        precommit = self.env.cr.precommit
        pending = precommit.data.get('om_queue.queues')
        if pending is None:
            pending = precommit.data['om_queue.queues'] = {}
            precommit.add(self.sudo().browse()._notify_flush)
        for queue in self:
            calls = pending.setdefault(queue.id, [])
            if call:
                calls.append(call)

    @api.model
    def _notify_flush(self):
        pending = self.env.cr.precommit.data.pop('om_queue.queues', {})
        for queue in self.browse(pending).exists():
            # only numbers and counter names: anyone with the link of the display reads this
            self.env['bus.bus']._sendone(queue.access_token, 'om_queue', {
                'queue_id': queue.id, 'screen_id': queue.id, 'calls': pending[queue.id],
            })

    # ------------------------------------------------------------------
    # API for other modules
    # ------------------------------------------------------------------

    @api.model
    def issue_token(self, service, partner=None, origin=None, priority=False, note=None, phone=None):
        """ Issue a token for a service: the next number of the day.

        Other modules call this, as the appointments do on check-in. Opening hours are not checked here: they
        only stop the reception screen.

        :param service: an ``om.queue.service`` record or id
        :param partner: optional ``res.partner`` record or id
        :param origin: optional text: what the token is for, such as a document reference
        :return: the new ``om.queue.token``
        """
        service = self.env['om.queue.service'].browse(int(service)) if isinstance(service, int) else service
        partner = self.env['res.partner'].browse(int(partner)) if isinstance(partner, int) else partner
        service.ensure_one()
        if not service.active or not service.queue_id.active:
            raise UserError(self.env._("The service %s is archived: it does not issue tokens.", service.display_name))
        token = self.env['om.queue.token'].create({
            'service_id': service.id,
            'partner_id': partner.id if partner else False,
            'phone': phone or (partner.phone if partner else False),
            'origin': origin,
            'priority': bool(priority),
            'note': note,
        })
        return token

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_open_display(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.display_url, 'target': 'new'}

    def action_new_display_link(self):
        """ A new link: the displays with the old one stop showing the queue. """
        self.check_access('write')
        for queue in self:
            queue.sudo().access_token = str(uuid4())

    def action_close_day(self):
        """ Cancel the tokens that were not served, at the end of the day. """
        self.check_access('write')
        tokens = self.env['om.queue.token'].search(
            [('queue_id', 'in', self.ids), ('state', 'in', ('waiting', 'called'))])
        tokens._set_state('cancelled')
        serving = self.env['om.queue.token'].search([('queue_id', 'in', self.ids), ('state', '=', 'serving')])
        serving._set_state('done')

    def action_view_tokens(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('om_queue.action_om_queue_token')
        action['domain'] = [('queue_id', '=', self.id)]
        action['context'] = {'default_queue_id': self.id, 'search_default_filter_today': 1}
        return action

    # ------------------------------------------------------------------
    # Display (public, through the controller)
    # ------------------------------------------------------------------

    def _display_data(self):
        """ What the display shows. Numbers, services and counter names only: never a name or a phone. """
        self.ensure_one()
        queue = self.sudo()
        Token = self.env['om.queue.token'].sudo()
        domain = queue._token_domain()
        serving = Token.search(domain & Domain('state', 'in', ('called', 'serving')), order='called_at desc, id desc')
        recent = Token.search(
            domain & Domain('state', 'in', ('done', 'no_show')) & Domain('called_at', '!=', False),
            order='called_at desc, id desc', limit=queue.recent_count) if queue.recent_count else Token
        waiting = dict(Token._read_group(domain & Domain('state', '=', 'waiting'), ['service_id'], ['__count']))
        lang_env = queue.with_context(lang=queue.voice_lang or 'en_US').env
        return {
            'screen': {
                'id': queue.id,
                'name': queue.with_env(lang_env).name,
                'company': queue.company_id.name,
                'message': queue.with_env(lang_env).message or '',
                'show_clock': queue.show_clock,
                'chime': queue.chime,
                'voice': queue.voice,
                'lang': (queue.voice_lang or 'en_US').replace('_', '-'),
                'tz': queue.tz,
                'channel': queue.access_token,
            },
            'serving': [token._display_values(lang_env) for token in serving],
            'recent': [token._display_values(lang_env) for token in recent],
            'waiting': [
                {'service': service.with_env(lang_env).name, 'prefix': service.prefix or '', 'color': service.color,
                 'count': waiting.get(service, 0)}
                for service in queue.service_ids if service.active
            ],
            'waiting_total': sum(waiting.values()),
            'media': queue._media_values(
                queue.media_ids, f"/queue/{queue.id}/display/{queue.access_token}/media"),
            'now': fields.Datetime.to_string(fields.Datetime.now()),
        }

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------

    @api.model
    def get_queues(self):
        """ The queues the user can open, for the counter and reception screens. """
        return [
            {
                'id': queue.id, 'name': queue.name, 'waiting': queue.waiting_count,
                'counters': [{'id': counter.id, 'name': counter.name, 'user': counter.user_id.name or ''}
                             for counter in queue.counter_ids],
                'services': [{'id': service.id, 'name': service.name, 'prefix': service.prefix or '',
                              'color': service.color} for service in queue.service_ids],
            }
            for queue in self.search([])
        ]

    def get_reception(self):
        """ The reception screen: services with their waiting tokens and an estimate of the wait. """
        self.ensure_one()
        self.check_access('read')
        Token = self.env['om.queue.token']
        domain = self._token_domain()
        waiting = dict(Token._read_group(domain & Domain('state', '=', 'waiting'), ['service_id'], ['__count']))
        last = Token.search(domain, order='id desc', limit=10)
        return {
            'queue': {'id': self.id, 'name': self.name, 'is_open': self._is_open(),
                      'channel': self.sudo().access_token},
            'services': [
                {'id': service.id, 'name': service.name, 'prefix': service.prefix or '', 'color': service.color,
                 'waiting': waiting.get(service, 0), 'wait_minutes': service._estimated_wait(waiting.get(service, 0))}
                for service in self.service_ids
            ],
            'last': [token._screen_values() for token in last],
        }

    def issue_from_reception(self, service_id, partner_id=False, phone=False, priority=False, note=False):
        """ The reception issues a token, inside the opening hours. """
        self.ensure_one()
        service = self.env['om.queue.service'].browse(int(service_id))
        if service.queue_id != self:
            raise UserError(self.env._("This service belongs to another queue."))
        if not self._is_open():
            raise UserError(self.env._(
                "The queue %(queue)s is closed: tokens are issued from %(start)s to %(end)s.",
                queue=self.name, start=self._format_hour(self.hour_from), end=self._format_hour(self.hour_to)))
        token = self.issue_token(service, partner=partner_id or None, priority=priority, note=note, phone=phone)
        return token._screen_values()

    @api.model
    def _format_hour(self, hour):
        hours, minutes = divmod(round(hour * 60), 60)
        return f"{hours:02d}:{minutes:02d}"


    def _create_demo_tokens(self):
        """ Some tokens of today in every state, for the demo data. """
        general, payments = self.service_ids[:2]
        counter_1, counter_2 = self.counter_ids[:2]
        partners = self.env['res.partner'].search([('is_company', '=', False)], limit=3)
        tokens = self.env['om.queue.token']
        for service, partner in ((general, partners[:1]), (payments, None), (general, None), (general, partners[1:2]),
                                 (payments, partners[2:3]), (general, None), (payments, None), (general, None)):
            tokens |= self.issue_token(service, partner=partner or None)
        tokens[0]._call(counter_1)
        tokens[0]._set_state('done')
        tokens[1]._call(counter_2)
        tokens[1]._set_state('serving')
        tokens[2]._call(counter_1)
        tokens[2]._set_state('no_show')
        tokens[3]._call(counter_1)
        tokens[5].sudo().write({'priority': True})

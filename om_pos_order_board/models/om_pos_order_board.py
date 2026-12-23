from datetime import timedelta
from uuid import uuid4

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import consteq

from odoo.addons.base.models.res_partner import _tz_get

# an order that nobody finished is not of today
OLD_HOURS = 12
# an order for later is on the board when the kitchen can start it
EARLY_MINUTES = 60


class OmPosOrderBoard(models.Model):
    """ A screen for the customers: the numbers of their orders, in preparation and ready. """
    _name = 'om.pos.order.board'
    _inherit = ['om.screen.media.mixin']
    _description = "Order Board"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    config_ids = fields.Many2many(
        'pos.config', 'om_pos_order_board_config_rel', 'board_id', 'config_id', string="Points of Sale",
        domain="[('company_id', '=', company_id)]",
        help="The board shows the orders of these Points of Sale that a kitchen screen shows.")
    preset_ids = fields.Many2many(
        'pos.preset', 'om_pos_order_board_preset_rel', 'board_id', 'preset_id', string="Only These Services",
        help="Takeaway or delivery only, for example. Empty: all orders.")
    show_tables = fields.Boolean(
        string="Orders at Tables", help="Show the orders of the tables too. A waiter brings them, so usually not.")
    show_service = fields.Boolean(
        string="Show the Service", default=True, help="Takeaway, delivery... under the number of the order.")
    ready_minutes = fields.Integer(
        string="Remove After (Minutes)", default=10,
        help="A ready order leaves the customer screen after this time, also when nobody tapped it at the counter. "
             "It stays on the counter screen. 0: only when it is collected.")
    show_clock = fields.Boolean(string="Clock", default=True)
    tz = fields.Selection(
        _tz_get, string="Time Zone", required=True, default=lambda self: self.env.user.tz or 'UTC')
    message = fields.Char(string="Scrolling Message", translate=True)
    chime = fields.Boolean(default=True, help="A short chime when an order is ready.")
    voice = fields.Boolean(
        string="Voice Call", default=True, help="\"Order 245, please collect\", with the voice of the browser.")
    voice_lang = fields.Selection(
        '_get_lang_selection', string="Language", default=lambda self: self.env.lang or 'en_US',
        help="The language of the voice and of the texts of the screen.")
    media_ids = fields.One2many('om.pos.order.board.media', 'board_id', string="Images and Videos")
    access_token = fields.Char(
        copy=False, readonly=True, groups='point_of_sale.group_pos_manager', default=lambda self: str(uuid4()))
    board_url = fields.Char(
        string="Screen Link", compute='_compute_board_url', groups='point_of_sale.group_pos_manager')

    _check_ready_minutes = models.Constraint('CHECK(ready_minutes >= 0)', "The minutes cannot be negative.")

    @api.model
    def _get_lang_selection(self):
        return self.env['res.lang'].get_installed()

    @api.depends('access_token')
    def _compute_board_url(self):
        for board in self:
            board.board_url = board.id and f"{board.get_base_url()}/order-board/{board.id}/{board.access_token}"

    def _check_board_token(self, access_token):
        self.ensure_one()
        return bool(access_token) and consteq(self.sudo().access_token or '', access_token)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_open_board(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.board_url, 'target': 'new'}

    def action_open_counter(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('om_pos_order_board.action_om_pos_order_board_counter')
        action['context'] = {'om_pos_order_board_id': self.id}
        return action

    def action_new_link(self):
        """ The screens with the old link stop showing the board. """
        self.check_access('write')
        for board in self:
            board.sudo().access_token = str(uuid4())

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def _order_domain(self):
        self.ensure_one()
        now = fields.Datetime.now()
        domain = Domain('config_id', 'in', self.config_ids.ids) & Domain(
            'create_date', '>=', now - timedelta(hours=OLD_HOURS))
        if self.preset_ids:
            domain &= Domain('preset_id', 'in', self.preset_ids.ids)
        if not self.show_tables:
            domain &= Domain('at_table', '=', False)
        return domain

    def _get_orders(self):
        """ :return: the orders in preparation, the oldest first, and those that are ready, the last one first """
        self.ensure_one()
        Order = self.env['om.pos.board.order'].sudo()
        domain = self.sudo()._order_domain()
        soon = fields.Datetime.now() + timedelta(minutes=EARLY_MINUTES)
        preparing = Order.search(
            domain & Domain('state', '=', 'preparing')
            & (Domain('preset_time', '=', False) | Domain('preset_time', '<=', soon)), order='create_date, id')
        ready = Order.search(domain & Domain('state', '=', 'ready'), order='ready_date desc, id desc')
        return preparing, ready

    def _notify_boards(self):
        """ Tell the screens to read their orders again, once per transaction. """
        precommit = self.env.cr.precommit
        pending = precommit.data.get('om_pos_order_board.boards')
        if pending is None:
            pending = precommit.data['om_pos_order_board.boards'] = set()
            precommit.add(self.sudo().browse()._notify_flush)
        pending.update(self.ids)

    @api.model
    def _notify_flush(self):
        pending = self.env.cr.precommit.data.pop('om_pos_order_board.boards', ())
        for board in self.browse(sorted(pending)).exists():
            self.env['bus.bus']._sendone(board.access_token, 'om_pos_order_board', {'screen_id': board.id})

    def _board_data(self):
        """ What the public screen shows: numbers and services, never a name or a dish. """
        self.ensure_one()
        board = self.sudo()
        board_lang = board.with_context(lang=board.voice_lang or 'en_US')
        preparing, ready = board._get_orders()
        if board.ready_minutes:
            limit = fields.Datetime.now() - timedelta(minutes=board.ready_minutes)
            ready = ready.filtered(lambda order: order.ready_date >= limit)
        return {
            'screen': {
                'id': board.id,
                'name': board_lang.name,
                'company': board.company_id.name,
                'message': board_lang.message or '',
                'show_clock': board.show_clock,
                'chime': board.chime,
                'voice': board.voice,
                'lang': (board.voice_lang or 'en_US').replace('_', '-'),
                'tz': board.tz,
                'channel': board.access_token,
            },
            'preparing': [order._board_values(board_lang) for order in preparing],
            'ready': [order._board_values(board_lang) for order in ready],
            'media': board._media_values(
                board.media_ids, f"/order-board/{board.id}/{board.access_token}/media"),
            'now': fields.Datetime.to_string(fields.Datetime.now()),
        }

    # ------------------------------------------------------------------
    # Counter screen, for the kitchen users
    # ------------------------------------------------------------------

    @api.model
    def get_boards(self):
        return [{'id': board.id, 'name': board.name} for board in self.search([])]

    def get_counter(self):
        """ The orders to hand out, those that left the customer screen included. """
        self.ensure_one()
        self.check_access('read')
        preparing, ready = self._get_orders()
        collected = self.env['om.pos.board.order'].sudo().search(
            self.sudo()._order_domain() & Domain('state', '=', 'collected') & Domain('by_hand', '=', True),
            order='collected_date desc, id desc', limit=5)
        return {
            'board': {'id': self.id, 'name': self.name, 'channel': self.sudo().access_token},
            'preparing': [order._counter_values() for order in preparing],
            'ready': [order._counter_values() for order in ready.sorted(lambda order: (order.ready_date, order.id))],
            'collected': [order._counter_values() for order in collected],
            'now': fields.Datetime.to_string(fields.Datetime.now()),
        }

    def _counter_order(self, order_id):
        """ An order of this board, for a user who may read the board. """
        self.ensure_one()
        self.check_access('read')
        return self.env['om.pos.board.order'].sudo().search(
            self.sudo()._order_domain() & Domain('id', '=', int(order_id)))

    def collect_order(self, order_id):
        """ The customer has the order: it leaves this board and the kitchen screens. """
        self._counter_order(order_id)._collect()
        return self.get_counter()

    def restore_order(self, order_id):
        """ Tapped by mistake: ready again. """
        self._counter_order(order_id)._restore()
        return self.get_counter()

    def call_order(self, order_id):
        """ Nobody came: call the number once more. """
        self._counter_order(order_id)._call_again()
        return self.get_counter()

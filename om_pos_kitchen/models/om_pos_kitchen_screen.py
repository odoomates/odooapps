from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import SQL

RECENT_LIMIT = 30
PRODUCT_LIMIT = 50
OLD_HOURS = 12
# the values of KeyboardEvent.key
DEFAULT_KEYS = {
    'next_card': 'ArrowRight',
    'previous_card': 'ArrowLeft',
    'next_dish': 'ArrowDown',
    'previous_dish': 'ArrowUp',
    'next_stage': 'Enter',
    'undo': 'Backspace',
    'recall': 'r',
    'summary': 'd',
    'help': '?',
}


class OmPosKitchenScreen(models.Model):
    _name = 'om.pos.kitchen.screen'
    _description = "Kitchen Screen"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    config_ids = fields.Many2many(
        'pos.config', 'om_pos_kitchen_screen_config_rel', 'screen_id', 'config_id', string="Points of Sale",
        domain="[('company_id', '=', company_id)]",
        help="The orders of these Points of Sale are shown on the screen.")
    category_ids = fields.Many2many(
        'pos.category', 'om_pos_kitchen_screen_category_rel', 'screen_id', 'category_id', string="Product Categories",
        help="The dishes of these Point of Sale categories and of their subcategories. Empty: all categories.")
    stage_ids = fields.One2many(
        'om.pos.kitchen.stage', 'screen_id', string="Stages", copy=True,
        default=lambda self: self._default_stage_ids())
    warning_minutes = fields.Integer(
        string="Warning After", default=10, help="Minutes after which the card of an order changes colour.")
    late_minutes = fields.Integer(
        string="Late After", default=15, help="Minutes after which the card of an order is red.")
    notify_pos = fields.Boolean(
        string="Ready Message", default=True,
        help="Tell the Point of Sale when dishes reach a stage marked as ready.")
    key_next_card = fields.Char(string="Next Order", help="Empty: arrow right.")
    key_previous_card = fields.Char(string="Previous Order", help="Empty: arrow left.")
    key_next_dish = fields.Char(string="Next Dish", help="Empty: arrow down.")
    key_previous_dish = fields.Char(string="Previous Dish", help="Empty: arrow up.")
    key_next_stage = fields.Char(string="Next Stage", help="Empty: Enter.")
    key_undo = fields.Char(string="Undo", help="Empty: Backspace.")
    key_recall = fields.Char(string="Bring Back Last Order", help="Empty: R.")
    key_summary = fields.Char(string="Dishes to Make", help="Empty: D.")
    key_help = fields.Char(string="Show the Keys", help="Empty: ?")
    access_token = fields.Char(
        copy=False, readonly=True, groups='base.group_system', default=lambda self: str(uuid4()))
    open_ticket_count = fields.Integer(string="Open Orders", compute='_compute_open_ticket_count')
    uncategorised_count = fields.Integer(compute='_compute_uncategorised_count')

    _check_minutes = models.Constraint(
        'CHECK(warning_minutes > 0 AND late_minutes >= warning_minutes)',
        "An order is late after its warning, and both are at least one minute.",
    )

    @api.model
    def _default_stage_ids(self):
        return [fields.Command.create(values) for values in (
            {'name': self.env._("To Do"), 'sequence': 1},
            {'name': self.env._("Preparing"), 'sequence': 2},
            {'name': self.env._("Ready"), 'sequence': 3, 'is_ready': True},
            {'name': self.env._("Served"), 'sequence': 4},
        )]

    def _compute_open_ticket_count(self):
        counts = dict(self.env['om.pos.kitchen.ticket']._read_group(
            [('screen_id', 'in', self.ids), ('is_open', '=', True)], ['screen_id'], ['__count']))
        for screen in self:
            screen.open_ticket_count = counts.get(screen, 0)

    @api.depends('company_id')
    def _compute_uncategorised_count(self):
        for screen in self:
            screen.uncategorised_count = self.env['product.template'].sudo().search_count([
                ('available_in_pos', '=', True), ('sale_ok', '=', True), ('pos_categ_ids', '=', False),
                ('company_id', 'in', [False, screen.company_id.id]),
            ])

    @api.constrains('stage_ids')
    def _check_stage_ids(self):
        for screen in self:
            if len(screen.stage_ids) < 2:
                raise ValidationError(self.env._("A kitchen screen needs at least two stages: one for the work, "
                                                 "and the last one for the dishes that are done."))

    @api.constrains('config_ids', 'company_id')
    def _check_company_configs(self):
        for screen in self:
            if screen.config_ids.company_id - screen.company_id:
                raise ValidationError(self.env._("The Points of Sale of %s belong to another company.", screen.name))

    @api.constrains(*(f'key_{action}' for action in DEFAULT_KEYS))
    def _check_keys(self):
        for screen in self:
            used = {}
            for action, key in screen._keys().items():
                other = used.setdefault(key.lower(), action)
                if other != action:
                    raise ValidationError(self.env._(
                        "The key %(key)s is used for %(action)s and for %(other)s.", key=key,
                        action=self._fields[f'key_{action}']._description_string(self.env),
                        other=self._fields[f'key_{other}']._description_string(self.env)))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _keys(self):
        """ The key of each action of the keyboard or bump bar. """
        self.ensure_one()
        return {action: self[f'key_{action}'] or default for action, default in DEFAULT_KEYS.items()}

    def _shown_category_ids(self):
        """ The categories of the screen with their subcategories; None when all are shown. """
        self.ensure_one()
        if not self.category_ids:
            return None
        return set(self.env['pos.category'].with_context(active_test=False).search(
            [('id', 'child_of', self.category_ids.ids)]).ids)

    def _notify_tickets(self, tickets):
        """ Tell the tablets of each screen which cards to read again, once per transaction. """
        for ticket in tickets:
            self._notify_screen(ticket.screen_id, [ticket.id])

    @api.model
    def _notify_screen(self, screen, ticket_ids, message=None):
        precommit = self.env.cr.precommit
        pending = precommit.data.get('om_pos_kitchen.screens')
        if pending is None:
            pending = precommit.data['om_pos_kitchen.screens'] = {}
            precommit.add(self.sudo().browse()._notify_flush)
        payload = pending.setdefault(screen.id, {'ticket_ids': set(), 'messages': []})
        payload['ticket_ids'].update(ticket_ids)
        if message:
            payload['messages'].append(message)

    @api.model
    def _notify_flush(self):
        pending = self.env.cr.precommit.data.pop('om_pos_kitchen.screens', {})
        for screen in self.browse(pending).exists():
            payload = pending[screen.id]
            self.env['bus.bus']._sendone(screen.access_token, 'om_pos_kitchen', {
                'screen_id': screen.id,
                'ticket_ids': sorted(payload['ticket_ids']),
                'messages': payload['messages'],
            })

    def _check_kitchen(self):
        """ The kitchen users read their screens and do everything else through the methods below. """
        self.ensure_one()
        self.check_access('read')
        return self.sudo()

    # ------------------------------------------------------------------
    # Screen: read
    # ------------------------------------------------------------------

    @api.model
    def get_screens(self):
        """ The screens the user can open. """
        return [
            {'id': screen.id, 'name': screen.name, 'open_tickets': screen.open_ticket_count,
             'configs': screen.sudo().config_ids.mapped('name')}
            for screen in self.search([])
        ]

    def get_board(self):
        """ Everything the screen shows: its settings and its open cards. """
        screen = self._check_kitchen()
        tickets = self.env['om.pos.kitchen.ticket'].sudo().search(
            [('screen_id', '=', screen.id), ('is_open', '=', True)])
        return {
            'screen': {
                'id': screen.id,
                'name': screen.name,
                'channel': screen.access_token,
                'warning_minutes': screen.warning_minutes,
                'late_minutes': screen.late_minutes,
                'configs': screen.config_ids.mapped('name'),
                'keys': screen._keys(),
                'stages': [
                    {'id': stage.id, 'name': stage.name, 'is_ready': stage.is_ready} for stage in screen.stage_ids
                ],
            },
            'tickets': tickets._kitchen_data(),
            'old_tickets': len(tickets._filtered_old()),
            'user_id': self.env.uid,
            'now': self._now(),
        }

    def get_tickets(self, ticket_ids):
        """ The cards that changed; those that are no longer open are left out. """
        screen = self._check_kitchen()
        tickets = self.env['om.pos.kitchen.ticket'].sudo().search(
            [('screen_id', '=', screen.id), ('is_open', '=', True), ('id', 'in', ticket_ids)])
        return {'ticket_ids': ticket_ids, 'tickets': tickets._kitchen_data(), 'now': self._now()}

    def get_recent(self):
        """ The last finished cards, to bring one back. """
        screen = self._check_kitchen()
        tickets = self.env['om.pos.kitchen.ticket'].sudo().search(
            [('screen_id', '=', screen.id), ('is_open', '=', False), ('line_ids.done', '=', True)],
            order='finish_date desc, id desc', limit=RECENT_LIMIT)
        return tickets._kitchen_data()

    @api.model
    def _now(self):
        return fields.Datetime.to_string(fields.Datetime.now())

    # ------------------------------------------------------------------
    # Screen: actions
    # ------------------------------------------------------------------

    def _lock_lines(self, line_ids):
        """ The dishes of the screen among the ids, locked: two taps at the same time are done one after the
        other, and the second one sees what the first one did. """
        self.ensure_one()
        lines = self.env['om.pos.kitchen.line'].search(
            [('screen_id', '=', self.id), ('id', 'in', [int(line_id) for line_id in line_ids])], order='id')
        if lines:
            self.env.cr.execute(SQL(
                "SELECT id FROM om_pos_kitchen_line WHERE id IN %s ORDER BY id FOR UPDATE", tuple(lines.ids)))
        return lines

    def move_lines(self, moves):
        """ Put dishes in another stage.

        :param moves: list of (dish, stage the user saw, new stage). A dish that is no longer in the stage the
            user saw is left alone: somebody else moved it first.
        """
        screen = self._check_kitchen()
        tickets, skipped = screen._move_lines(moves, fields.Datetime.now())
        data = self.get_tickets(tickets.ids)
        data['skipped'] = len(skipped)
        return data

    def _move_lines(self, moves, moment, seen_highlights=None):
        """ :param moment: when the cook tapped
            :param seen_highlights: the dishes the cook saw as new or changed; None when it is not known
            :return: the cards of these dishes, and {dish: why it was left alone} """
        self.ensure_one()
        moves = {int(line_id): (seen, new) for line_id, seen, new in moves}
        stages = {stage.id: stage for stage in self.stage_ids}
        lines = self._lock_lines(moves)
        skipped = dict.fromkeys(moves.keys() - set(lines.ids), 'cancelled')
        ready = lines.browse()
        moved = False
        for line in lines:
            seen, new = moves[line.id]
            if line.quantity <= 0:
                skipped[line.id] = 'cancelled'
            elif line.stage_id.id != seen or new not in stages:
                skipped[line.id] = 'changed'
            elif seen != new:
                stage = stages[new]
                if stage.is_ready and line.stage_id._is_before(stage):
                    # coming back from a later stage is a correction, not news for the waiter
                    ready |= line
                # a change that came after the tap was not seen yet
                line._set_stage(
                    stage, moment, keep_highlight=seen_highlights is not None and line.id not in seen_highlights)
                moved = True
        tickets = lines.ticket_id
        if moved:
            tickets._kitchen_changed(ready_lines=ready if self.notify_pos else None)
        return tickets, skipped

    def acknowledge(self, line_ids):
        """ The kitchen has seen what was cancelled, reduced or changed. """
        screen = self._check_kitchen()
        lines = screen._lock_lines(line_ids)
        lines.filtered(lambda line: line.cancelled or line.highlight).write({'cancelled': 0, 'highlight': False})
        tickets = lines.ticket_id
        tickets._kitchen_changed()
        return self.get_tickets(tickets.ids)

    def _acknowledge_seen(self, seen, seen_highlights):
        """ :param seen: {dish: cancelled quantity the cook saw}. What was cancelled since then stays shown. """
        self.ensure_one()
        lines = self._lock_lines(seen)
        for line in lines:
            left = max(line.cancelled - seen[line.id], 0)
            line.write({
                'cancelled': left,
                'highlight': line.highlight and (bool(left) or line.id not in seen_highlights),
            })
        lines.ticket_id._kitchen_changed()
        return lines.ticket_id

    def send_tap(self, tap):
        """ One tap of a tablet, maybe made while it had no connection. The same tap can be sent again: it has an
        effect once, and gets the same answer.

        :param tap: `uuid`; `user_id`, who tapped: a tap is never received in the name of somebody else; `ago`, the
            seconds since the tap; `highlighted`, the dishes seen as new or changed; and either `moves`, like
            `move_lines`, or `seen`, a list of (dish, cancelled quantity seen).
        :return: the cards that changed, and in `skipped` why dishes were left alone, by dish
        """
        if tap.get('user_id', self.env.uid) != self.env.uid:
            return {'other_user': True}
        screen = self._check_kitchen()
        received = self.env['om.pos.kitchen.tap'].sudo()._receive(str(tap['uuid']))
        moves, seen = tap.get('moves') or [], tap.get('seen') or []
        if not received:
            known = received.search([('name', '=', str(tap['uuid']))])
            line_ids = [int(line_id) for line_id, *_values in moves + seen]
            lines = self.env['om.pos.kitchen.line'].sudo().search(
                [('screen_id', '=', screen.id), ('id', 'in', line_ids)])
            return {**self.get_tickets(lines.ticket_id.ids), 'skipped': known.skipped or {}}
        ago = min(max(float(tap.get('ago') or 0), 0), OLD_HOURS * 3600)
        highlighted = {int(line_id) for line_id in tap.get('highlighted') or []}
        skipped = {}
        if moves:
            tickets, skipped = screen._move_lines(
                moves, fields.Datetime.now() - timedelta(seconds=int(ago)), seen_highlights=highlighted)
        else:
            tickets = screen._acknowledge_seen(
                {int(line_id): float(cancelled) for line_id, cancelled in seen}, highlighted)
        if skipped:
            received.skipped = {str(line_id): reason for line_id, reason in skipped.items()}
        return {**self.get_tickets(tickets.ids), 'skipped': received.skipped or {}}

    def finish_old(self):
        """ Clear the cards that were forgotten, such as those of the day before. """
        screen = self._check_kitchen()
        tickets = self.env['om.pos.kitchen.ticket'].sudo().search(
            [('screen_id', '=', screen.id), ('is_open', '=', True)])._filtered_old()
        tickets._finish()
        return self.get_board()

    # ------------------------------------------------------------------
    # Screen: speed of a day
    # ------------------------------------------------------------------

    def get_statistics(self, day=False):
        """ How fast the kitchen was on a day, in the time zone of the user, and on the day before. """
        screen = self._check_kitchen()
        self.env['om.pos.kitchen.line'].flush_model()
        today = fields.Date.context_today(self)
        day = min(fields.Date.to_date(day) or today, today)
        start, end = screen._day_bounds(day)
        dishes = SQL(
            """ FROM om_pos_kitchen_line line
               WHERE line.screen_id = %(screen)s AND line.quantity > 0
                 AND line.ready_date >= %(start)s AND line.ready_date < %(end)s """,
            screen=screen.id, start=start, end=end)
        hour = SQL(
            "EXTRACT(HOUR FROM line.ready_date AT TIME ZONE 'UTC' AT TIME ZONE %s)::int", str(self.env.tz))
        measures = SQL(
            """ SUM(line.quantity) AS dishes, COALESCE(SUM(line.quantity) FILTER (WHERE line.is_late), 0) AS late,
                AVG(line.ready_minutes) FILTER (WHERE line.is_timed) AS average,
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY line.ready_minutes)
                    FILTER (WHERE line.is_timed) AS slowest """)
        stage_minutes = dict(self.env.execute_query(SQL(
            """ SELECT minutes.key::int, AVG(minutes.value::float)
                  FROM (SELECT line.stage_minutes %s AND line.is_timed) line,
                       jsonb_each_text(line.stage_minutes) minutes
              GROUP BY minutes.key """, dishes)))
        return {
            'day': fields.Date.to_string(day),
            'today': fields.Date.to_string(today),
            'totals': screen._speed_totals(day),
            'previous': screen._speed_totals(day - timedelta(days=1)),
            'hours': self.env.execute_query_dict(SQL(
                "SELECT %s AS hour, %s %s GROUP BY 1 ORDER BY 1", hour, measures, dishes)),
            'products': self.env.execute_query_dict(SQL(
                "SELECT line.product_id AS id, MAX(line.name) AS name, %s %s "
                "GROUP BY line.product_id, CASE WHEN line.product_id IS NULL THEN line.name END "
                "ORDER BY dishes DESC, name LIMIT %s", measures, dishes, PRODUCT_LIMIT)),
            'stages': [
                {'id': stage.id, 'name': stage.name, 'average': stage_minutes[stage.id]}
                for stage in screen.stage_ids if stage.id in stage_minutes
            ],
        }

    def _day_bounds(self, day):
        """ The start and the end of a day of the user, in UTC. """
        return tuple(
            datetime.combine(date, time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)
            for date in (day, day + timedelta(days=1)))

    def _speed_totals(self, day):
        """ A card is done with its last dish, and as slow as its slowest one. """
        self.ensure_one()
        start, end = self._day_bounds(day)
        [totals] = self.env.execute_query_dict(SQL(
            """ WITH cards AS (
                    SELECT MAX(line.ready_date) AS ready_date, BOOL_OR(line.is_late) AS late,
                           MAX(line.ready_minutes) FILTER (WHERE line.is_timed) AS minutes
                      FROM om_pos_kitchen_line line
                     WHERE line.quantity > 0 AND line.ticket_id IN (
                               SELECT ticket_id FROM om_pos_kitchen_line
                                WHERE screen_id = %(screen)s AND ready_date >= %(start)s AND ready_date < %(end)s)
                  GROUP BY line.ticket_id
                    HAVING BOOL_AND(line.ready_date IS NOT NULL OR COALESCE(line.done, FALSE))
                ), orders AS (
                    SELECT COUNT(*) AS orders, COUNT(*) FILTER (WHERE late) AS late_orders,
                           AVG(minutes) AS order_average,
                           PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY minutes) AS order_slowest
                      FROM cards
                     WHERE ready_date >= %(start)s AND ready_date < %(end)s
                ), dishes AS (
                    SELECT COALESCE(SUM(quantity), 0) AS dishes,
                           COALESCE(SUM(quantity) FILTER (WHERE is_late), 0) AS late_dishes,
                           AVG(ready_minutes) FILTER (WHERE is_timed) AS dish_average,
                           PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY ready_minutes)
                               FILTER (WHERE is_timed) AS dish_slowest
                      FROM om_pos_kitchen_line
                     WHERE screen_id = %(screen)s AND quantity > 0
                           AND ready_date >= %(start)s AND ready_date < %(end)s
                )
                SELECT * FROM orders, dishes """, screen=self.id, start=start, end=end))
        return totals

    def action_open_screen(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('om_pos_kitchen.action_om_pos_kitchen')
        action['context'] = {'om_pos_kitchen_screen_id': self.id}
        return action

    def action_finish_all(self):
        """ Clear the whole screen, before its stages are changed for example. """
        self.check_access('write')
        self.env['om.pos.kitchen.ticket'].sudo().search(
            [('screen_id', 'in', self.ids), ('is_open', '=', True)])._finish()


class OmPosKitchenStage(models.Model):
    _name = 'om.pos.kitchen.stage'
    _description = "Kitchen Stage"
    _order = 'sequence, id'

    screen_id = fields.Many2one('om.pos.kitchen.screen', required=True, index=True, ondelete='cascade')
    name = fields.Char(required=True, translate=True, copy=True)
    sequence = fields.Integer(default=10)
    is_ready = fields.Boolean(
        string="Ready", help="The Point of Sale is told when a dish arrives in this stage.")

    def _is_before(self, other):
        stages = other.screen_id.stage_ids.ids
        return self.id not in stages or stages.index(self.id) < stages.index(other.id)

    def _check_no_open_dish(self):
        """ The order of the stages says which dishes are done: it changes on an empty screen only. """
        if self.env['om.pos.kitchen.ticket'].sudo().search_count(
                Domain('screen_id', 'in', self.screen_id.ids) & Domain('is_open', '=', True), limit=1):
            raise UserError(self.env._("There are open orders on this kitchen screen. Finish them, or use Clear "
                                       "Screen, before adding, removing or reordering its stages."))

    @api.model_create_multi
    def create(self, vals_list):
        stages = super().create(vals_list)
        stages._check_no_open_dish()
        return stages

    def write(self, vals):
        if 'sequence' in vals and any(stage.sequence != vals['sequence'] for stage in self):
            self._check_no_open_dish()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_open_dish(self):
        self._check_no_open_dish()

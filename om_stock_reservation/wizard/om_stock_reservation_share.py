from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError


class OmStockReservationShare(models.TransientModel):
    """ Share the stock of a product again between the orders that are not picked yet. """
    _name = 'om.stock.reservation.share'
    _description = 'Share the Stock Again'

    product_id = fields.Many2one('product.product', required=True, readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', required=True, readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    method = fields.Selection([
        ('proportion', 'In Proportion to the Demand'),
        ('priority', 'By Priority Rules'),
        ('first', 'First Come, First Served'),
    ], default='proportion', required=True)
    line_ids = fields.One2many(
        'om.stock.reservation.share.line', 'share_id', compute='_compute_line_ids', store=True, readonly=False)
    quantity_available = fields.Float(
        'To Share', digits='Product Unit', compute='_compute_quantity_available',
        help="What is free, and what the chosen orders have reserved now.")
    reason = fields.Char(required=True)

    @api.depends('product_id', 'warehouse_id', 'method')
    def _compute_line_ids(self):
        for share in self:
            included = {line.move_id.id: line.is_included for line in share.line_ids}
            moves = share._get_moves()
            chosen = moves.filtered(lambda move: included.get(move.id, move._om_reservation_is_due()))
            shares = share._get_shares(chosen)
            share.line_ids = [Command.clear(), *(Command.create({
                'move_id': move.id,
                'is_included': move in chosen,
                'quantity_reserved': move._om_reservation_reserved(),
                'quantity_new': shares.get(move, move._om_reservation_reserved()),
            }) for move in moves)]

    @api.depends('line_ids.is_included')
    def _compute_quantity_available(self):
        for share in self:
            share.quantity_available = share._get_available(
                share.line_ids.filtered('is_included').move_id)

    @api.onchange('line_ids')
    def _onchange_line_ids(self):
        shares = self._get_shares(self.line_ids.filtered('is_included').move_id)
        for line in self.line_ids:
            line.quantity_new = shares.get(line.move_id._origin, line.quantity_reserved)

    def _get_moves(self):
        """ The orders that can take part, in the order of Odoo. """
        self.ensure_one()
        moves = self.env['stock.move'].search([
            ('product_id', '=', self.product_id.id),
            ('location_id', 'child_of', self.warehouse_id.lot_stock_id.ids),
            ('state', 'in', ['confirmed', 'partially_available', 'assigned']),
        ], order='priority desc, date asc, id asc')
        return moves.filtered(
            lambda move: move._om_reservation_takes_stock() and not move._om_reservation_untouchable())

    def _get_available(self, moves):
        self.ensure_one()
        Reservation = self.env['om.stock.reservation']
        holds, keeps = Reservation._load_claims(
            self.product_id, self.warehouse_id)[self.warehouse_id.id, self.product_id.id]
        free = Reservation._get_free(self.warehouse_id, self.product_id, expired=False) \
            - sum(holds.mapped('quantity_left')) - sum(keeps.mapped('quantity'))
        return max(free, 0.0) + sum(move._om_reservation_reserved() for move in moves)

    def _get_shares(self, moves):
        """ :return: dict move -> quantity """
        self.ensure_one()
        moves = moves._origin.sorted(
            lambda move: (-int(move.priority or 0), move.date, move.id))
        points = moves._om_reservation_points() if self.method != 'first' else {}
        moves = moves.sorted(lambda move: -points.get(move.id, 0))
        return self.env['om.stock.reservation']._split(
            [(move, move.product_qty, move._om_reservation_step()) for move in moves],
            self._get_available(moves), self.method)

    def action_confirm(self):
        self.ensure_one()
        Reservation = self.env['om.stock.reservation']
        if not Reservation._can_manage():
            raise AccessError(self.env._("You are not allowed to move reservations."))
        uom = self.product_id.uom_id
        Reservation._lock(self.product_id, self.warehouse_id)
        moves = self.line_ids.filtered('is_included').move_id
        if not moves:
            raise UserError(self.env._("Choose the orders that share the stock."))
        shares = self._get_shares(moves)
        shown = {line.move_id: line.quantity_new for line in self.line_ids}
        if moves - self._get_moves() or any(uom.compare(shares[move], shown[move]) for move in moves):
            raise UserError(self.env._("The stock or the orders changed in the meantime. Open this screen again."))
        before = {move: move._om_reservation_reserved() for move in moves}
        for move in moves:
            if uom.compare(before[move], shares[move]) > 0:
                move._om_reservation_lower(before[move] - shares[move])
        moves._om_reservation_grant({
            move: shares[move] - before[move] for move in moves if uom.compare(shares[move], before[move]) > 0})
        method = dict(self._fields['method']._description_selection(self.env))[self.method]
        for move in moves:
            difference = move._om_reservation_reserved() - before[move]
            if not uom.is_zero(difference):
                self.env['om.stock.reservation.log']._log(
                    'share', self.product_id, self.warehouse_id, difference, target=move,
                    reason=f"{self.reason} ({method})")
        return self.env['om.stock.reservation.screen']._open(self.product_id, self.warehouse_id)


class OmStockReservationShareLine(models.TransientModel):
    _name = 'om.stock.reservation.share.line'
    _description = 'Share of an Order'

    share_id = fields.Many2one('om.stock.reservation.share', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', 'Order', required=True, readonly=True, ondelete='cascade')
    document = fields.Char(compute='_compute_document')
    partner_id = fields.Many2one('res.partner', 'Customer', compute='_compute_document')
    date = fields.Datetime(related='move_id.date', string='Scheduled')
    is_included = fields.Boolean('Takes Part', default=True)
    quantity_demand = fields.Float('Demand', digits='Product Unit', related='move_id.product_qty')
    quantity_reserved = fields.Float('Reserved Now', digits='Product Unit', readonly=True)
    quantity_new = fields.Float('New Share', digits='Product Unit', readonly=True)

    @api.depends('move_id')
    def _compute_document(self):
        for line in self:
            line.document = line.move_id._om_reservation_label() if line.move_id else False
            line.partner_id = line.move_id._om_reservation_partner() if line.move_id else False

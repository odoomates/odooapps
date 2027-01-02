from collections import defaultdict

from odoo import SUPERUSER_ID, api, fields, models
from odoo.fields import Domain
from odoo.http import request
from odoo.tools import SQL, float_round


class ReservationPlan:
    """ What the reservation in progress may take. It travels in the context as a Python object, so a context
    sent by a browser can never stand for it.

    - `claims`: (warehouse id, product id) -> (holds, kept-back quantities) to respect;
    - `caps`: move id -> most it may take, on top of the claims (short stock shared in proportion);
    - `grants`: move id -> what it may take whatever the claims say: stock just taken from another order, or
      shares decided by somebody who has the right to;
    - `ignore_keeps`: the kept-back quantities may be used.
    """

    def __init__(self, grants=None, ignore_keeps=False):
        self.claims = {}
        self.caps = {}
        self.grants = dict(grants or {})
        self.ignore_keeps = ignore_keeps


class OmStockReservation(models.AbstractModel):
    """ Rules shared by the reservation engine, the screens and the holds.

    Only the stock of a warehouse (its stock location and the locations below) is concerned, and only when the
    warehouse uses one of the features: `om_reservation_used`. Quantities are in the unit of the product.
    """
    _name = 'om.stock.reservation'
    _description = 'Stock Reservation Rules'

    # ------------------------------------------------------------------
    # Stock
    # ------------------------------------------------------------------

    @api.model
    def _can_manage(self):
        """ The right of the user, also when the code runs with the rights of the system. """
        return self.env.uid == SUPERUSER_ID or self.env.user.has_group(
            'om_stock_reservation.group_reservation_manager')

    @api.model
    def _lock(self, products, warehouses, touch=False):
        """ Make the reservations of the same stock wait for each other.

        The engine skips a quant locked by another transaction and creates a second one, so two orders could
        reserve the same units. The one that waited here is run again on the new stock when the first one is
        committed. The rows are always locked in the same order.

        :param touch: what is about to change is not written on the quants (a hold), but whoever waits for them
            has to start again all the same.
        """
        if not products or not warehouses:
            return
        query = self.env['stock.quant'].sudo()._search([
            ('product_id', 'in', products.ids),
            ('location_id', 'child_of', warehouses.sudo().lot_stock_id.ids),
        ], order='id')
        rows = self.env.execute_query(SQL('%s FOR NO KEY UPDATE', query.select()))
        if touch and rows:
            self.env.cr.execute(SQL(
                'UPDATE stock_quant SET reserved_quantity = reserved_quantity WHERE id IN %s',
                tuple(row[0] for row in rows)))

    @api.model
    def _get_free(self, warehouse, product, expired=True):
        """ Stock of the warehouse that is not reserved, before the holds and the kept-back quantities. """
        Quant = self.env['stock.quant'].sudo().with_context(active_test=False)
        if not expired and 'use_expiration_date' in product._fields and product.use_expiration_date:
            Quant = Quant.with_context(with_expiration=fields.Datetime.now())
        return Quant._get_available_quantity(product, warehouse.sudo().lot_stock_id, allow_negative=True)

    @api.model
    def _load_claims(self, products, warehouses):
        """ :return: dict (warehouse id, product id) -> (holds, kept-back quantities) """
        domain = Domain([('warehouse_id', 'in', warehouses.ids), ('product_id', 'in', products.ids)])
        Hold = self.env['om.stock.reservation.hold'].sudo()
        Keep = self.env['om.stock.reservation.keep'].sudo()
        claims = defaultdict(lambda: (Hold, Keep))
        for warehouse, product, holds in Hold._read_group(
            domain & Domain(Hold._get_active_domain()), ['warehouse_id', 'product_id'], ['id:recordset'],
        ):
            claims[warehouse.id, product.id] = (holds, Keep)
        for warehouse, product, keeps in Keep._read_group(domain, ['warehouse_id', 'product_id'], ['id:recordset']):
            claims[warehouse.id, product.id] = (claims[warehouse.id, product.id][0], keeps)
        return claims

    @api.model
    def _get_claimed(self, move, claims, ignore_keeps=False):
        """ What the claims leave out of reach of a move, and the holds made for it.

        :return: tuple (kept back for others, held for others, own holds)
        """
        holds, keeps = claims
        own_holds = move._om_reservation_own_holds(holds)
        kept = 0.0 if ignore_keeps else sum((keeps - move._om_reservation_own_keeps(keeps)).mapped('quantity'))
        return kept, sum((holds - own_holds).mapped('quantity_left')), own_holds

    # ------------------------------------------------------------------
    # Reservation
    # ------------------------------------------------------------------

    @api.model
    def _prepare_plan(self, moves, **plan_values):
        """ :return: tuple (the moves in the order to reserve them, their plan) """
        plan = ReservationPlan(**plan_values)
        used = moves.location_id.sudo().warehouse_id.filtered('om_reservation_used')
        if not used:
            return moves, plan
        candidates = moves.filtered(
            lambda move: not move.picked and move.state in ('confirmed', 'waiting', 'partially_available')
            and move._om_reservation_warehouse())
        if not candidates:
            return moves, plan
        self._lock(candidates.product_id, used)
        plan.claims = self._load_claims(candidates.product_id, used)
        by_policy = candidates.grouped(lambda move: move._om_reservation_warehouse().om_reservation_sharing)
        ranked = moves.browse().union(*(group for policy, group in by_policy.items() if policy != 'first'))
        if not ranked or plan.grants:
            return moves, plan
        points = ranked._om_reservation_points()
        # Stable: the order of Odoo (star, date) decides between moves with the same points.
        moves = moves.sorted(lambda move: -points.get(move.id, 0))
        if 'proportion' in by_policy:
            moves = self._set_proportional_caps(plan, moves, by_policy['proportion'])
        return moves, plan

    @api.model
    def _set_proportional_caps(self, plan, moves, concerned):
        with_channel = set()
        for (product, location), group in (moves & concerned).grouped(
            lambda move: (move.product_id, move.location_id),
        ).items():
            if len(group) < 2:
                continue
            warehouse = group[0]._om_reservation_warehouse()
            holds, keeps = plan.claims[warehouse.id, product.id]
            demands, own_held = {}, {}
            for move in group:
                missing = move._om_reservation_missing()
                own_held[move] = min(missing, sum(move._om_reservation_own_holds(holds).mapped('quantity_left')))
                demands[move] = missing - own_held[move]
            # The goods a late delivery can still take are the ones all of them can take.
            latest = max(group, key=lambda move: move.date)
            free = latest._get_available_quantity(latest._om_reservation_scope())
            claimed = sum(holds.mapped('quantity_left')) + sum(keeps.mapped('quantity'))
            pool = max(min(free - claimed, latest._get_available_quantity(location)), 0.0)
            shares = self._split(
                [(move, demands[move], move._om_reservation_step()) for move in group], pool, 'proportion')
            for keep in keeps:
                eligible = group.filtered(lambda move, keep=keep: move._om_reservation_own_keeps(keep))
                with_channel.update(eligible.ids)
                for move, extra in self._split([
                    (move, demands[move] - shares[move], move._om_reservation_step()) for move in eligible
                ], keep.quantity, 'proportion').items():
                    shares[move] += extra
            for move in group:
                plan.caps[move.id] = shares[move] + own_held[move]
        # Those who may use a kept-back quantity come last: they can still take it once the rest is shared.
        return moves.sorted(lambda move: move.id in with_channel) if with_channel else moves

    @api.model
    def _split(self, demands, pool, method):
        """ Share a quantity.

        :param demands: list of (key, quantity asked, smallest quantity that can be given), in their order of
            priority
        :param method: 'proportion', or the first ones are served first
        :return: dict key -> quantity; the sum is never above `pool`
        """
        precision = self.env['decimal.precision'].precision_get('Product Unit')
        tiny = 10 ** -precision / 1000
        shares = dict.fromkeys((key for key, _quantity, _step in demands), 0.0)
        total = sum(max(quantity, 0.0) for _key, quantity, _step in demands)
        rest = pool
        if total <= 0 or pool <= 0:
            return shares

        def floor(quantity, step):
            return int((quantity + tiny) / step) * step

        if method == 'proportion' and total > pool:
            remainders = []
            for position, (key, quantity, step) in enumerate(demands):
                exact = pool * max(quantity, 0.0) / total
                shares[key] = floor(exact, step)
                rest -= shares[key]
                remainders.append(((shares[key] - exact) / step, position))
            for _remainder, position in sorted(remainders):
                key, quantity, step = demands[position]
                if step <= rest + tiny and shares[key] + step <= quantity + tiny:
                    shares[key] += step
                    rest -= step
        for key, quantity, step in demands:
            extra = floor(min(max(quantity - shares[key], 0.0), max(rest, 0.0)), step)
            shares[key] += extra
            rest -= extra
        return {key: float_round(quantity, precision_digits=precision) for key, quantity in shares.items()}

    @api.model
    def _get_allowed(self, plan, move, need):
        """ How much of `need` the move may reserve in the stock of its warehouse. """
        if move.id in plan.grants:
            return min(need, plan.grants[move.id])
        if move.id in plan.caps:
            need = min(need, plan.caps[move.id])
        warehouse = move._om_reservation_warehouse()
        kept, held, _own_holds = self._get_claimed(
            move, plan.claims[warehouse.id, move.product_id.id], plan.ignore_keeps)
        if kept or held:
            need = min(need, move._get_available_quantity(move._om_reservation_scope()) - kept - held)
        return need

    @api.model
    def _after_reserve(self, plan, move, taken):
        for quantities in (plan.caps, plan.grants):
            if move.id in quantities:
                quantities[move.id] -= taken
        warehouse = move._om_reservation_warehouse()
        holds = plan.claims[warehouse.id, move.product_id.id][0] if plan.claims else False
        if holds:
            move._om_reservation_own_holds(holds)._consume(taken, move)

    @api.model
    def _reserve_waiting(self, products, warehouses):
        """ Stock is free again: give it to the orders that wait for it, as Odoo does after a receipt. """
        if not products or not warehouses or self.env['ir.config_parameter'].sudo().get_bool(
            'stock.picking_no_auto_reserve',
        ):
            return
        self.env['stock.move'].sudo().search([
            ('product_id', 'in', products.ids),
            ('location_id', 'child_of', warehouses.sudo().lot_stock_id.ids),
            ('state', 'in', ['confirmed', 'partially_available']),
            ('procure_method', '=', 'make_to_stock'),
            '|',
                ('reservation_date', '<=', 'today'),
                ('picking_type_id.reservation_method', '=', 'at_confirm'),
        ], order='priority desc, date asc, id asc')._action_assign()

    # ------------------------------------------------------------------
    # Quantities entered by hand
    # ------------------------------------------------------------------

    @api.model
    def _note_by_hand(self, added):
        """ Quantities entered by hand are never refused when they are typed: what they take from a hold or from a
        kept-back quantity is noted on the line, and shown when the transfer is validated.

        :param added: dict move line -> quantity added
        """
        lines = self.env['stock.move.line'].union(*added).filtered(
            lambda line: line.state != 'done' and line.move_id._om_reservation_warehouse(line.location_id)
            and not line.move_id.move_orig_ids)
        if not lines:
            return
        warehouses = lines.location_id.sudo().warehouse_id
        all_claims = self._load_claims(lines.product_id, warehouses)
        for line in lines:
            move, product = line.move_id, line.product_id
            warehouse = line.location_id.sudo().warehouse_id
            claims = all_claims.get((warehouse.id, product.id))
            if not claims:
                continue
            quantity = added[line]
            kept, held, own_holds = self._get_claimed(move, claims)
            own_holds._consume(quantity, move)
            short = kept + held - max(self._get_free(warehouse, product), 0.0)
            over = max(min(line.om_reservation_over + quantity, short, line.quantity_product_uom), 0.0)
            if product.uom_id.compare(over, line.om_reservation_over):
                line.om_reservation_over = over

    @api.model
    def _can_ask(self):
        """ A scheduled action or a script has nobody to answer a dialog. """
        return bool(request) and self.env.user._is_internal()

    @api.model
    def _get_taken(self, lines):
        """ What these lines would take from the holds and the kept-back quantities.

        :return: list of dict `warehouse`, `product`, `lines`, `kept`, `held`, `holds`
        """
        result = []
        lines = lines.filtered(lambda line: line.state != 'done' and line.om_reservation_over > 0)
        for (warehouse, product), group in lines.grouped(
            lambda line: (line.location_id.sudo().warehouse_id, line.product_id),
        ).items():
            claims = self._load_claims(product, warehouse).get((warehouse.id, product.id))
            if not claims:
                continue
            kept, held, own_holds = self._get_claimed(group[0].move_id, claims)
            free = max(self._get_free(warehouse, product), 0.0)
            quantity = min(sum(group.mapped('om_reservation_over')), kept + held - free)
            if product.uom_id.compare(quantity, 0.0) <= 0:
                continue
            kept = min(kept, quantity)
            result.append({
                'warehouse': warehouse, 'product': product, 'lines': group,
                'kept': kept, 'held': quantity - kept, 'holds': claims[0] - own_holds,
            })
        return result

    # ------------------------------------------------------------------
    # Stock that left
    # ------------------------------------------------------------------

    @api.model
    def _after_done(self, lines):
        """ The stock left for good: log what was taken by hand, and do not promise what is gone. """
        lines = lines.filtered(lambda line: line.state == 'done' and line.product_id.is_storable)
        left = lines.filtered(
            lambda line: line.location_id.sudo().warehouse_id.om_reservation_used
            and line.location_id._child_of(line.location_id.sudo().warehouse_id.lot_stock_id)
            and not line.location_dest_id._child_of(line.location_id.sudo().warehouse_id.lot_stock_id))
        if not left:
            return
        for line in left.filtered(lambda line: line.om_reservation_over > 0):
            self.env['om.stock.reservation.log']._log(
                'by_hand', line.product_id, line.location_id.sudo().warehouse_id, line.om_reservation_over,
                source=line.move_id, reason=self.env.context.get('om_reservation_reason'))
        left.filtered('om_reservation_over').om_reservation_over = 0.0
        for warehouse, group in left.grouped(lambda line: line.location_id.sudo().warehouse_id).items():
            self._fit_holds(group.product_id, warehouse)

    @api.model
    def _fit_holds(self, products, warehouse):
        """ Lower the holds to the stock that is left, the newest first. """
        Hold = self.env['om.stock.reservation.hold'].sudo()
        for product, holds in Hold._read_group(Domain(Hold._get_active_domain()) & Domain([
            ('product_id', 'in', products.ids), ('warehouse_id', '=', warehouse.id),
        ]), ['product_id'], ['id:recordset']):
            short = sum(holds.mapped('quantity_left')) - max(self._get_free(warehouse, product), 0.0)
            if product.uom_id.compare(short, 0.0) <= 0:
                continue
            short -= self._get_not_gone(product, warehouse)
            for hold in holds.sorted('id', reverse=True):
                if product.uom_id.compare(short, 0.0) <= 0:
                    break
                lost = min(short, hold.quantity_left)
                hold._lower(lost, 'lost')
                short -= lost

    @api.model
    def _get_not_gone(self, product, warehouse):
        """ Reserved, but still there: by a transfer inside the stock, or by hand in a transfer still open. """
        stock = warehouse.sudo().lot_stock_id
        lines = self.env['stock.move.line'].sudo().search([
            ('product_id', '=', product.id), ('state', 'not in', ['draft', 'done', 'cancel']),
            ('location_id', 'child_of', stock.id), ('quantity_product_uom', '>', 0),
            '|', ('om_reservation_over', '>', 0), ('location_dest_id', 'child_of', stock.id),
        ])
        return sum(
            line.quantity_product_uom if line.location_dest_id._child_of(stock) else line.om_reservation_over
            for line in lines)

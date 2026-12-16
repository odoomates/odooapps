from collections import defaultdict

from odoo import models

from .om_stock_reservation import ReservationPlan


class StockMove(models.Model):
    _inherit = 'stock.move'

    # ------------------------------------------------------------------
    # What the move is
    # ------------------------------------------------------------------

    def _om_reservation_warehouse(self, location=None):
        """ The warehouse whose holds, kept-back quantities and rules apply to this move.

        None for what does not take stock out of a warehouse that uses them, and for the next steps of a chain:
        these goods were already picked for their order.
        """
        self.ensure_one()
        location = location or self.location_id
        warehouse = location.sudo().warehouse_id
        if not warehouse.om_reservation_used or not self.product_id.is_storable:
            return warehouse.browse()
        stock = warehouse.lot_stock_id
        if not location._child_of(stock) and not stock._child_of(location):
            return warehouse.browse()
        if self.location_dest_id._child_of(stock) or self._should_bypass_reservation(location):
            return warehouse.browse()
        return warehouse

    def _om_reservation_scope(self):
        """ The location where the stock has to cover the claims of the others. """
        stock = self.location_id.sudo().warehouse_id.lot_stock_id
        return stock if self.location_id._child_of(stock) else self.location_id

    def _om_reservation_partner(self):
        """ Who the goods are for. """
        self.ensure_one()
        return (self.partner_id or self.picking_id.partner_id).sudo()

    def _om_reservation_document(self):
        self.ensure_one()
        if 'raw_material_production_id' in self._fields and self.raw_material_production_id:
            return self.raw_material_production_id
        return self.picking_id

    def _om_reservation_label(self):
        self.ensure_one()
        name = self._om_reservation_document().display_name or self.reference or self.display_name
        return f"{name} ({self.origin})" if self.origin and self.origin != name else name

    def _om_reservation_own_holds(self, holds):
        self.ensure_one()
        return holds.filtered(lambda hold: hold._is_for(self))

    def _om_reservation_own_keeps(self, keeps):
        self.ensure_one()
        return keeps.filtered(lambda keep: keep._is_for(self))

    def _om_reservation_points(self):
        """ :return: dict move id -> points of the priority rules """
        rules = self.env['om.stock.reservation.rule'].sudo().search([('company_id', 'in', self.company_id.ids)])
        return rules._get_points(self) if rules else {}

    def _om_reservation_reserved(self):
        """ In the unit of the product. """
        self.ensure_one()
        return sum(self.move_line_ids.mapped('quantity_product_uom'))

    def _om_reservation_missing(self):
        self.ensure_one()
        return max(self.product_qty - self._om_reservation_reserved(), 0.0)

    def _om_reservation_step(self):
        """ The smallest share of a short stock: a whole unit of the order when it asks for whole units, the
        packaging when the category only reserves full ones.
        """
        self.ensure_one()
        uom = self.product_id.uom_id
        if self.packaging_uom_id and self.product_id.categ_id.packaging_reserve_method == 'full':
            return self.packaging_uom_id._compute_quantity(1, uom)
        precision = 10 ** -self.env['decimal.precision'].precision_get('Product Unit')
        if self.product_id.tracking == 'serial' or uom.is_zero(self.product_uom_qty % 1.0):
            return max(self.uom_id._compute_quantity(1, uom, rounding_method='HALF-UP'), precision)
        return precision

    def _om_reservation_untouchable(self):
        """ Why the reservation of this move cannot be changed, or False. """
        self.ensure_one()
        name = self._om_reservation_label()
        if self.state in ('done', 'cancel', 'draft'):
            return self.env._("%s is done, cancelled or not confirmed yet.", name)
        if self.picked or any(line.picked or line.result_package_id for line in self.move_line_ids):
            return self.env._("%s is already picked or packed.", name)
        if self.move_orig_ids or self.procure_method == 'make_to_order':
            return self.env._("%s takes goods that were bought, made or picked for it.", name)
        if not self._om_reservation_takes_stock():
            return self.env._("%s does not take goods out of the stock of a warehouse.", name)
        return False

    def _om_reservation_is_due(self):
        """ Whether Odoo would reserve this move now, or already did. """
        self.ensure_one()
        return self.state != 'confirmed' or self._should_assign_at_confirm()

    def _om_reservation_takes_stock(self):
        stock = self.location_id.sudo().warehouse_id.lot_stock_id
        return bool(stock) and self.product_id.is_storable and self.location_id._child_of(stock) \
            and not self.location_dest_id._child_of(stock)

    # ------------------------------------------------------------------
    # Reservation
    # ------------------------------------------------------------------

    def _action_assign(self, force_qty=False):
        moves = self
        if not isinstance(self.env.context.get('om_reservation_plan'), ReservationPlan):
            moves, plan = self.env['om.stock.reservation']._prepare_plan(self)
            moves = moves.with_context(om_reservation_plan=plan)
        return super(StockMove, moves)._action_assign(force_qty=force_qty)

    def _update_reserved_quantity_vals(
        self, need, location_id, lot_id=None, package_id=None, owner_id=None, strict=True,
    ):
        plan = self.env.context.get('om_reservation_plan')
        if strict or not isinstance(plan, ReservationPlan) or not (plan.claims or plan.caps or plan.grants) \
                or (self.id not in plan.grants and not self._om_reservation_warehouse()):
            return super()._update_reserved_quantity_vals(need, location_id, lot_id, package_id, owner_id, strict)
        Reservation = self.env['om.stock.reservation']
        need = Reservation._get_allowed(plan, self, need)
        if self.product_id.uom_id.compare(need, 0.0) <= 0:
            return [], 0.0
        vals_list, taken = super()._update_reserved_quantity_vals(
            need, location_id, lot_id, package_id, owner_id, strict)
        Reservation._after_reserve(plan, self, taken)
        return vals_list, taken

    def _om_reservation_lower(self, quantity):
        """ Take a quantity out of the reservation, the last lines first: what was reserved first by the removal
        strategy stays.
        """
        self.ensure_one()
        uom = self.product_id.uom_id
        to_unlink = self.env['stock.move.line']
        for line in self.move_line_ids.sorted('id', reverse=True):
            if uom.compare(quantity, 0.0) <= 0:
                break
            if uom.compare(line.quantity_product_uom, quantity) <= 0:
                quantity -= line.quantity_product_uom
                to_unlink += line
            else:
                line._om_reservation_set_quantity(line.quantity_product_uom - quantity)
                quantity = 0.0
        to_unlink.unlink()

    def _om_reservation_grant(self, quantities):
        """ Reserve a quantity somebody decided on.

        :param quantities: dict move -> quantity
        """
        moves = self.browse([move.id for move in quantities])
        Reservation = self.env['om.stock.reservation']
        _moves, plan = Reservation._prepare_plan(
            moves, grants={move.id: quantity for move, quantity in quantities.items()})
        moves.with_context(om_reservation_plan=plan)._action_assign()

    def _prepare_procurement_qty(self):
        """ The rule "take from stock, if unavailable trigger another rule" buys what is not free. What is held for
        the order is free for it, what is kept back for another channel is not.
        """
        concerned = self.filtered(lambda move: move.rule_id.procure_method == 'mts_else_mto')
        concerned = concerned.filtered(lambda move: move._om_reservation_warehouse())
        claims = concerned and self.env['om.stock.reservation']._load_claims(
            concerned.product_id, concerned.location_id.sudo().warehouse_id)
        if not claims:
            return super()._prepare_procurement_qty()
        consumed = self.env.context.get('consumed_from_stock_dict')
        if consumed is None:
            consumed = defaultdict(float)
        quantities = []
        for move in self.with_context(consumed_from_stock_dict=consumed):
            key = (move.location_id, move.product_id.id)
            stock = move.location_id.sudo().warehouse_id.lot_stock_id
            holds, keeps = claims.get((stock.warehouse_id.id, move.product_id.id), (None, None)) \
                if move in concerned and stock._child_of(move.location_id) else (None, None)
            if not holds and not keeps:
                quantities += super(StockMove, move)._prepare_procurement_qty()
                continue
            own = sum(move._om_reservation_own_holds(holds).mapped('quantity_left'))
            others = keeps.filtered('is_restricted') - move._om_reservation_own_keeps(keeps)
            before = consumed[key]
            consumed[key] = before - own + sum(others.mapped('quantity'))
            start = consumed[key]
            quantities += super(StockMove, move)._prepare_procurement_qty()
            consumed[key] = before + max(consumed[key] - start - own, 0.0)
        return quantities

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        self.env['om.stock.reservation']._after_done(moves.exists().move_line_ids)
        return moves

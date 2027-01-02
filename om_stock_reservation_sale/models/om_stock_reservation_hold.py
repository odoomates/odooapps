from collections import defaultdict

from odoo import fields, models
from odoo.tools import formatLang


class OmStockReservationHold(models.Model):
    _inherit = 'om.stock.reservation.hold'

    sale_order_id = fields.Many2one(
        'sale.order', 'Quotation', readonly=True, index='btree_not_null', ondelete='set null', check_company=False)
    sale_line_id = fields.Many2one(
        'sale.order.line', 'Quotation Line', readonly=True, index='btree_not_null', ondelete='set null')

    def _is_for(self, move):
        """ The stock held for a quotation is for its order only, not for another order of the same customer. """
        if self.sale_order_id:
            return self.sale_order_id in move._om_reservation_sale_orders()
        commercial_partners = move._om_reservation_sale_orders().partner_id.commercial_partner_id
        return super()._is_for(move) or self.partner_id.commercial_partner_id in commercial_partners

    def _get_own_keeps(self, keeps):
        team = self.sale_order_id.sudo().team_id
        return super()._get_own_keeps(keeps) | keeps.filtered(lambda keep: team and team in keep.team_ids)

    def _om_reservation_label(self):
        if self.sale_order_id:
            order = self.sale_order_id.sudo()
            return f"{order.name} ({order.partner_id.display_name})"
        return super()._om_reservation_label()

    def _lower(self, quantity, action, move=None):
        res = super()._lower(quantity, action, move)
        if action == 'lost' and self.sale_order_id:
            self.sale_order_id.sudo().message_post(body=self.env._(
                "%(quantity)s %(unit)s of %(product)s are no longer held for this quotation: the stock is gone.",
                quantity=formatLang(self.env, quantity, dp='Product Unit'), unit=self.uom_id.name,
                product=self.product_id.display_name))
        return res

    def _release(self, state='released', reason=None):
        holds = super()._release(state, reason)
        if state == 'expired':
            for order, group in holds.filtered('sale_order_id').grouped('sale_order_id').items():
                order.message_post(body=self.env._(
                    "The stock of this quotation is no longer held, the date is over: %s.",
                    ', '.join(group.product_id.mapped('display_name'))))
        return holds

    def _om_reservation_reserve_orders(self):
        """ Operation types that reserve by hand or later do not reserve when an order is confirmed: the held
        quantity is reserved all the same, or the customer would lose it.
        """
        moves = self.env['stock.move'].sudo().search([
            ('reference_ids', 'in', self.sale_order_id.stock_reference_ids.ids),
            ('product_id', 'in', self.product_id.ids),
            ('location_id', 'child_of', self.warehouse_id.lot_stock_id.ids),
            ('state', 'in', ['confirmed', 'partially_available']),
            ('procure_method', '=', 'make_to_stock'),
        ], order='date, id').filtered(
            lambda move: not move.move_orig_ids and not move.picked and move._om_reservation_warehouse())
        given, grants = defaultdict(float), {}
        for move in moves:
            holds = move._om_reservation_own_holds(self.filtered(
                lambda hold, move=move: hold.product_id == move.product_id
                and hold.warehouse_id == move._om_reservation_warehouse()))
            key = (move.product_id, holds)
            quantity = min(move._om_reservation_missing(), sum(holds.mapped('quantity_left')) - given[key])
            if move.product_id.uom_id.compare(quantity, 0.0) > 0:
                grants[move] = quantity
                given[key] += quantity
        if grants:
            moves._om_reservation_grant(grants)

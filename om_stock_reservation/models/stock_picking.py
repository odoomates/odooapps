from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import formatLang


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    om_reservation_info = fields.Text('Promised Stock', compute='_compute_om_reservation_info')
    om_reservation_kept = fields.Boolean(compute='_compute_om_reservation_info')

    @api.depends('move_ids.state', 'move_ids.quantity', 'move_ids.product_uom_qty', 'partner_id')
    def _compute_om_reservation_info(self):
        """ Why a transfer waits although the stock is there. """
        Reservation = self.env['om.stock.reservation']
        waiting = self.move_ids.filtered(
            lambda move: move.state in ('confirmed', 'partially_available') and not move.picked
            and not move.move_orig_ids and move._om_reservation_warehouse())
        claims = Reservation._load_claims(
            waiting.product_id, waiting.location_id.sudo().warehouse_id) if waiting else {}
        for picking in self:
            lines, kept_back = [], False
            for move in (picking.move_ids & waiting) if claims else ():
                product, warehouse = move.product_id, move._om_reservation_warehouse()
                if (warehouse.id, product.id) not in claims:
                    continue
                kept, held, _own_holds = Reservation._get_claimed(move, claims[warehouse.id, product.id])
                free = min(Reservation._get_free(warehouse, product), kept + held)
                if product.uom_id.compare(free, 0.0) <= 0:
                    continue
                held = min(held, free)
                kept = min(kept, free - held)
                kept_back = kept_back or kept > 0
                for quantity, text in (
                    (held, self.env._("%(quantity)s %(unit)s of %(product)s in stock are held for other orders.")),
                    (kept, self.env._("%(quantity)s %(unit)s of %(product)s in stock are kept back.")),
                ):
                    if product.uom_id.compare(quantity, 0.0) > 0:
                        lines.append(text % {
                            'quantity': formatLang(self.env, quantity, dp='Product Unit'),
                            'unit': product.uom_id.name, 'product': product.display_name,
                        })
            picking.om_reservation_info = '\n'.join(lines)
            picking.om_reservation_kept = kept_back

    def _pre_action_done_hook(self):
        Reservation = self.env['om.stock.reservation']
        taken = Reservation._get_taken(self._om_reservation_lines())
        if taken and Reservation._can_ask():
            allowed = Reservation._can_manage() or not any(
                data['kept'] or data['warehouse'].company_id.om_reservation_hold_policy == 'block' for data in taken)
            if not allowed or not self.env.context.get('om_reservation_confirmed'):
                return self.env['om.stock.reservation.check']._open(self, taken, allowed)
        return super()._pre_action_done_hook()

    def _om_reservation_lines(self):
        """ The move lines the validation of these transfers will process. """
        lines = self.env['stock.move.line']
        for picking in self:
            moves = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
            if any(move.picked for move in moves if move.location_dest_usage != 'inventory'):
                lines |= moves.filtered('picked').move_line_ids.filtered('picked')
            else:
                lines |= moves.move_line_ids
        return lines

    def action_om_reservation_use_kept(self):
        """ Open the dialog that asks why the kept-back quantities are used. """
        self.ensure_one()
        if not self.env['om.stock.reservation']._can_manage():
            raise UserError(self.env._("You are not allowed to use kept-back stock."))
        return {
            'name': self.env._("Use Kept-back Stock"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.kept',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def _om_reservation_use_kept(self, reason):
        self.ensure_one()
        Reservation = self.env['om.stock.reservation']
        if not Reservation._can_manage():
            raise UserError(self.env._("You are not allowed to use kept-back stock."))
        moves = self.move_ids.filtered(lambda move: move.state in ('confirmed', 'partially_available'))
        before = {move: move._om_reservation_reserved() for move in moves}
        moves, plan = Reservation._prepare_plan(moves, ignore_keeps=True)
        moves.with_context(om_reservation_plan=plan)._action_assign()
        used = False
        for move, quantity in before.items():
            added = move._om_reservation_reserved() - quantity
            if move.product_id.uom_id.compare(added, 0.0) > 0 and move._om_reservation_warehouse():
                used = True
                self.env['om.stock.reservation.log']._log(
                    'kept', move.product_id, move._om_reservation_warehouse(), added, target=move, reason=reason)
        if not used:
            raise UserError(self.env._("There is no kept-back stock to use for this transfer."))
        self.message_post(body=self.env._("Kept-back stock reserved: %s", reason))

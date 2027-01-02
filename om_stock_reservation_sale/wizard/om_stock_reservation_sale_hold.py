from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class OmStockReservationSaleHold(models.TransientModel):
    _name = 'om.stock.reservation.sale.hold'
    _description = 'Hold the Stock of a Quotation'

    order_id = fields.Many2one('sale.order', 'Quotation', required=True, readonly=True)
    date_expiry = fields.Datetime(
        'Hold Until', required=True, compute='_compute_date_expiry', store=True, readonly=False, precompute=True)
    is_held = fields.Boolean(compute='_compute_is_held')
    line_ids = fields.One2many(
        'om.stock.reservation.sale.hold.line', 'wizard_id', compute='_compute_lines', store=True, readonly=False)

    @api.depends('order_id')
    def _compute_date_expiry(self):
        for wizard in self:
            company = wizard.order_id.company_id or self.env.company
            wizard.date_expiry = wizard.order_id.om_reservation_hold_until \
                or fields.Datetime.now() + timedelta(days=company.om_reservation_hold_days)

    @api.depends('order_id')
    def _compute_is_held(self):
        for wizard in self:
            wizard.is_held = bool(wizard.order_id._om_reservation_active_holds())

    @api.depends('order_id')
    def _compute_lines(self):
        for wizard in self:
            order = wizard.order_id
            free = {}
            lines = []
            for line in order.order_line._om_reservation_holdable():
                key = (line.sudo().warehouse_id, line.product_id)
                if not key[0]:
                    continue
                held = sum(line._om_reservation_holds().mapped('quantity_left'))
                if key not in free:
                    free[key] = wizard._get_free(*key)
                quantity = max(min(line._om_reservation_needed(), held + free[key]), 0.0)
                lines.append(Command.create({
                    'sale_line_id': line.id,
                    'quantity_free': held + free[key],
                    'quantity': quantity,
                }))
                free[key] -= max(quantity - held, 0.0)
            wizard.line_ids = [Command.clear(), *lines]

    def _get_free(self, warehouse, product):
        """ What this quotation can still hold, on top of its own holds. """
        self.ensure_one()
        Reservation = self.env['om.stock.reservation']
        holds, keeps = Reservation._load_claims(product, warehouse)[warehouse.id, product.id]
        team = self.order_id.sudo().team_id
        others = keeps.filtered(lambda keep: not team or team not in keep.team_ids)
        free = Reservation._get_free(warehouse, product, expired=False)
        return max(free - sum(holds.mapped('quantity_left')) - sum(others.mapped('quantity')), 0.0)

    def action_confirm(self):
        """ The lines hold what is asked here, not more: a hold that exists is changed, never released and made
        again, or a waiting order would take the stock in between.
        """
        self.ensure_one()
        order = self.order_id
        order.check_access('write')
        if order.state not in ('draft', 'sent'):
            raise UserError(self.env._("Stock can only be held for a quotation."))
        Hold = self.env['om.stock.reservation.hold'].sudo()
        Hold._lock_stock(order.order_line.product_id, order.order_line.sudo().warehouse_id)
        self._om_reservation_expire(order)
        todo = self.line_ids.sudo().filtered(lambda line: line.sale_line_id.order_id == order)
        for line in todo:
            if line.uom_id.compare(line.quantity, line.quantity_needed) > 0:
                raise UserError(self.env._(
                    "You cannot hold more of %s than what is on the quotation.", line.product_id.display_name))
        # Lower first: what one line gives back can be held by the next one.
        for line in todo.sorted(lambda line: line.quantity - sum(
            line.sale_line_id._om_reservation_holds().mapped('quantity_left'),
        )):
            hold = line.sale_line_id._om_reservation_holds()[:1]
            if line.uom_id.compare(line.quantity, 0.0) <= 0:
                hold._release()
            elif hold:
                vals = {'quantity': hold.quantity + line.quantity - hold.quantity_left}
                if hold.date_expiry != self.date_expiry:
                    vals['date_expiry'] = self.date_expiry
                hold.write(vals)
            else:
                Hold.create({
                    'partner_id': order.partner_id.id,
                    'product_id': line.product_id.id,
                    'warehouse_id': line.warehouse_id.id,
                    'quantity': line.quantity,
                    'date_expiry': self.date_expiry,
                    'origin': order.name,
                    'sale_order_id': order.id,
                    'sale_line_id': line.sale_line_id.id,
                })
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_release(self):
        self.order_id.action_om_reservation_release()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model
    def _om_reservation_expire(self, order):
        order._om_reservation_active_holds().filtered(
            lambda hold: hold.date_expiry <= fields.Datetime.now())._release('expired')


class OmStockReservationSaleHoldLine(models.TransientModel):
    _name = 'om.stock.reservation.sale.hold.line'
    _description = 'Quotation Line to Hold'

    wizard_id = fields.Many2one('om.stock.reservation.sale.hold', required=True, ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', required=True, readonly=True, ondelete='cascade')
    product_id = fields.Many2one(related='sale_line_id.product_id')
    warehouse_id = fields.Many2one(related='sale_line_id.warehouse_id')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity_needed = fields.Float('Needed', digits='Product Unit', compute='_compute_quantity_needed')
    quantity_free = fields.Float('Free', digits='Product Unit', readonly=True)
    quantity = fields.Float('To Hold', digits='Product Unit')

    @api.depends('sale_line_id')
    def _compute_quantity_needed(self):
        for line in self:
            line.quantity_needed = line.sale_line_id._om_reservation_needed() if line.sale_line_id else 0.0

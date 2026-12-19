from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    om_reservation_hold_ids = fields.One2many('om.stock.reservation.hold', 'sale_order_id', 'Stock Holds', copy=False)
    om_reservation_hold_until = fields.Datetime('Stock Held Until', compute='_compute_om_reservation_hold')
    om_reservation_can_hold = fields.Boolean(compute='_compute_om_reservation_hold')

    @api.depends(
        'om_reservation_hold_ids.state', 'om_reservation_hold_ids.date_expiry', 'state', 'order_line.product_id')
    def _compute_om_reservation_hold(self):
        now = fields.Datetime.now()
        for order in self:
            holds = order.sudo().om_reservation_hold_ids.filtered(
                lambda hold: hold.state == 'active' and hold.date_expiry > now)
            order.om_reservation_hold_until = min(holds.mapped('date_expiry'), default=False)
            order.om_reservation_can_hold = order.state in ('draft', 'sent') and bool(
                order.order_line._om_reservation_holdable())

    def _om_reservation_active_holds(self):
        return self.sudo().om_reservation_hold_ids.filtered(lambda hold: hold.state == 'active')

    def action_om_reservation_hold(self):
        self.ensure_one()
        self.check_access('write')
        if not self.om_reservation_can_hold:
            raise UserError(self.env._("There is nothing to hold on this order."))
        return {
            'name': self.env._("Hold Stock"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.sale.hold',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    def action_om_reservation_release(self):
        self.check_access('write')
        self._om_reservation_active_holds()._release()

    def action_om_reservation_view_holds(self):
        self.ensure_one()
        return {
            'name': self.env._("Stock Holds"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.hold',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('sale_order_id', '=', self.id)],
            'context': {'create': False},
        }

    def write(self, vals):
        res = super().write(vals)
        if vals.keys() & {'warehouse_id', 'partner_id', 'partner_shipping_id'}:
            quotations = self.filtered(lambda order: order.state in ('draft', 'sent'))
            quotations.order_line._om_reservation_check_holds()
            for order in quotations if 'partner_id' in vals else ():
                order._om_reservation_active_holds().write({'partner_id': order.partner_id.id})
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_release_holds(self):
        self._om_reservation_active_holds()._release(reason=self.env._("Quotation deleted"))

    def _action_confirm(self):
        """ The stock held for the quotation goes to its order.

        The holds stay while the deliveries are created and reserved: they keep the others away, not the order
        itself, and give way to its reservation. What is left of them then is given back.
        """
        self._om_reservation_active_holds().filtered(
            lambda hold: hold.date_expiry <= fields.Datetime.now())._release('expired')
        res = super()._action_confirm()
        holds = self._om_reservation_active_holds()
        if holds:
            holds._om_reservation_reserve_orders()
            holds.filtered(lambda hold: hold.state == 'active')._release(reason=self.env._("Order confirmed"))
        return res

    def _action_cancel(self):
        self._om_reservation_active_holds()._release(reason=self.env._("Quotation cancelled"))
        return super()._action_cancel()

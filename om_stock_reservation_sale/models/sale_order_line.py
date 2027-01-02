from odoo import api, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _om_reservation_holdable(self):
        """ A kit has no stock of its own, and neither has what is not tracked in inventory. """
        return self.filtered(
            lambda line: not line.display_type and line.product_id.is_storable
            and not ('is_kits' in line.product_id._fields and line.product_id.with_company(line.company_id).is_kits))

    def _om_reservation_needed(self):
        """ In the unit of the product. """
        self.ensure_one()
        return self.product_uom_id._compute_quantity(
            self.product_uom_qty, self.product_id.uom_id, rounding_method='HALF-UP')

    def _om_reservation_holds(self):
        return self.sudo().order_id._om_reservation_active_holds().filtered(lambda hold: hold.sale_line_id in self)

    def _om_reservation_check_holds(self):
        """ The quotation changed: do not hold more, or something else, than what it asks for now. """
        for line in self:
            for hold in line._om_reservation_holds():
                if hold.product_id != line.product_id or hold.warehouse_id != line.sudo().warehouse_id \
                        or hold.uom_id.compare(line._om_reservation_needed(), 0.0) <= 0:
                    hold._release(reason=self.env._("Quotation changed"))
                elif hold.uom_id.compare(hold.quantity_left, line._om_reservation_needed()) > 0:
                    hold._lower(hold.quantity_left - line._om_reservation_needed(), 'released')
                    self.env['om.stock.reservation']._reserve_waiting(hold.product_id, hold.warehouse_id)

    def write(self, vals):
        res = super().write(vals)
        if vals.keys() & {'product_id', 'product_uom_qty', 'product_uom_id', 'route_ids'}:
            self.filtered(lambda line: line.state in ('draft', 'sent'))._om_reservation_check_holds()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_release_holds(self):
        self._om_reservation_holds()._release(reason=self.env._("Quotation line deleted"))

    @api.depends('order_id.om_reservation_hold_ids.quantity_left', 'order_id.team_id')
    def _compute_qty_at_date(self):
        """ What is held for the quotation is free for it, what is kept back for another team is not. """
        super()._compute_qty_at_date()
        lines = self.filtered(
            lambda line: line.state in ('draft', 'sent') and line.display_qty_widget
            and line.sudo().warehouse_id.om_reservation_used)
        if not lines:
            return
        claims = self.env['om.stock.reservation']._load_claims(lines.product_id, lines.sudo().warehouse_id)
        for line in lines:
            holds, keeps = claims[line.sudo().warehouse_id.id, line.product_id.id]
            order = line.order_id._origin.sudo()
            own = sum(holds.filtered(lambda hold, order=order: order and hold.sale_order_id == order).mapped(
                'quantity_left'))
            blocked = sum(keeps.filtered(
                lambda keep, line=line: keep.is_restricted and line.order_id.sudo().team_id not in keep.team_ids
            ).mapped('quantity'))
            if own or blocked:
                line.free_qty_today += line.product_id.uom_id._compute_quantity(own - blocked, line.product_uom_id)

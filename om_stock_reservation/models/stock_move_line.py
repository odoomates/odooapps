from odoo import api, fields, models

from .om_stock_reservation import ReservationPlan


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    om_reservation_over = fields.Float(
        'Taken From Promised Stock', digits='Product Unit', readonly=True, copy=False,
        help="Entered by hand although it was held or kept back for somebody else.")

    def _om_reservation_by_hand(self):
        """ Whether these changes come from a person and not from the reservation, in a warehouse concerned. """
        return not isinstance(self.env.context.get('om_reservation_plan'), ReservationPlan) \
            and any(self.location_id.sudo().warehouse_id.mapped('om_reservation_used'))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if lines._om_reservation_by_hand():
            Reservation = self.env['om.stock.reservation']
            Reservation._note_by_hand({line: line.quantity_product_uom for line in lines if line.state != 'done'})
            Reservation._after_done(lines)
        return lines

    def write(self, vals):
        moved = bool(vals.keys() & {'location_id', 'quant_id'})
        if not moved and (not vals.keys() & {'quantity', 'uom_id'} or not self._om_reservation_by_hand()):
            return super().write(vals)
        before = {line: (line.quantity_product_uom, line.location_id.sudo().warehouse_id) for line in self}
        res = super().write(vals)
        if not self._om_reservation_by_hand():
            return res
        added = {}
        for line, (quantity, warehouse) in before.items():
            if line.state == 'done':
                continue
            difference = line.quantity_product_uom
            if line.location_id.sudo().warehouse_id == warehouse:
                difference -= quantity
            if difference > 0 or line.om_reservation_over:
                added[line] = difference
        Reservation = self.env['om.stock.reservation']
        if added:
            Reservation._note_by_hand(added)
        Reservation._after_done(self)
        return res

    def _om_reservation_set_quantity(self, quantity):
        """ Set a quantity given in the unit of the product, in the unit of the line when it can be written so. """
        self.ensure_one()
        uom = self.product_id.uom_id
        line_quantity = uom._compute_quantity(quantity, self.uom_id, rounding_method='HALF-UP')
        if uom.compare(self.uom_id._compute_quantity(line_quantity, uom, rounding_method='HALF-UP'), quantity):
            self.write({'quantity': quantity, 'uom_id': uom.id})
        else:
            self.quantity = line_quantity

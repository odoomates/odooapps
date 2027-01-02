from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class OmStockReservationCheck(models.TransientModel):
    """ Shown before a transfer that takes promised stock is validated. """
    _name = 'om.stock.reservation.check'
    _description = 'Promised Stock'

    picking_ids = fields.Many2many('stock.picking', string='Transfers', readonly=True)
    line_ids = fields.One2many('om.stock.reservation.check.line', 'check_id', readonly=True)
    is_allowed = fields.Boolean(readonly=True)
    reason = fields.Char()

    @api.model
    def _open(self, pickings, taken, is_allowed):
        check = self.create({
            'picking_ids': [Command.set(pickings.ids)],
            'is_allowed': is_allowed,
            'line_ids': [Command.create({
                'product_id': data['product'].id,
                'quantity_held': data['held'],
                'quantity_kept': data['kept'],
                'promised_to': '\n'.join(
                    hold._om_reservation_describe() for hold in data['holds']) if data['held'] else False,
            }) for data in taken],
        })
        return {
            'name': self.env._("Promised Stock"),
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': check.id,
            'views': [(False, 'form')],
            'target': 'new',
            'context': dict(self.env.context),
        }

    def _get_pickings(self):
        self.ensure_one()
        return self.picking_ids.with_context(**self.env.context).filtered(
            lambda picking: picking.state not in ('done', 'cancel'))

    def action_continue(self):
        """ The right is checked again before the validation. """
        self.ensure_one()
        return self._get_pickings().with_context(
            om_reservation_confirmed=True, om_reservation_reason=(self.reason or '').strip()).button_validate()

    def action_leave_promised(self):
        """ Validate what is not promised; Odoo then proposes the backorder as usual. """
        self.ensure_one()
        pickings = self._get_pickings()
        for data in self.env['om.stock.reservation']._get_taken(pickings._om_reservation_lines()):
            quantity = data['held'] + data['kept']
            for line in data['lines'].sorted('id', reverse=True):
                lowered = min(quantity, line.om_reservation_over)
                quantity -= lowered
                if line.product_id.uom_id.compare(line.quantity_product_uom, lowered) <= 0:
                    line.unlink()
                else:
                    line._om_reservation_set_quantity(line.quantity_product_uom - lowered)
        to_do = pickings._om_reservation_lines().filtered(
            lambda line: not line.uom_id.is_zero(line.quantity)).picking_id
        if not to_do:
            raise UserError(self.env._("Nothing is left to validate: all of it is promised."))
        context = {'button_validate_picking_ids': to_do.ids}
        empty = pickings - to_do
        if empty.batch_id:
            context['pickings_to_detach'] = [*(self.env.context.get('pickings_to_detach') or []), *empty.ids]
        return to_do.with_context(**context).button_validate()


class OmStockReservationCheckLine(models.TransientModel):
    _name = 'om.stock.reservation.check.line'
    _description = 'Promised Product'

    check_id = fields.Many2one('om.stock.reservation.check', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True, readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity_held = fields.Float('Held', digits='Product Unit', readonly=True)
    quantity_kept = fields.Float('Kept Back', digits='Product Unit', readonly=True)
    promised_to = fields.Text('Held For', readonly=True)

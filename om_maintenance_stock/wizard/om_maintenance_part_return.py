from odoo import api, fields, models
from odoo.exceptions import UserError


class OmMaintenancePartReturn(models.TransientModel):
    _name = 'om.maintenance.part.return'
    _description = 'Return Maintenance Parts'

    request_id = fields.Many2one('maintenance.request', required=True, ondelete='cascade', readonly=True)
    line_ids = fields.One2many('om.maintenance.part.return.line', 'wizard_id', string="Parts")

    def action_return(self):
        self.ensure_one()
        request = self.request_id
        request._check_can_move_parts()
        lines = self.sudo().line_ids.filtered(lambda line: line.quantity > 0)
        if not lines:
            raise UserError(self.env._("Enter the quantity to return."))
        left = {(vals['move_id'], vals['lot_id']): vals['used_qty'] for vals in request.sudo()._returnable_parts()}
        Move = self.env['stock.move'].sudo().with_company(request.company_id)
        for line in lines:
            origin = line.move_id
            product_uom = origin.product_id.uom_id
            if origin.maintenance_request_id != request \
                    or product_uom.compare(line.quantity, left.get((origin.id, line.lot_id.id), 0.0)) > 0:
                raise UserError(self.env._(
                    "%s: more than what was used cannot be returned.", origin.product_id.display_name))
            move = Move.create({
                'product_id': origin.product_id.id,
                'product_uom_qty': line.quantity,
                'uom_id': product_uom.id,
                'location_id': origin.location_dest_id.id,
                'location_dest_id': origin.location_id.id,
                'company_id': origin.company_id.id,
                'origin': request.name,
                'reference': self.env._("Return: %s", request.name),
                'origin_returned_move_id': origin.id,
                'maintenance_request_id': request.id,
                'maintenance_part_id': origin.maintenance_part_id.id,
            })
            move._action_confirm(merge=False)
            move.move_line_ids.unlink()
            self.env['stock.move.line'].sudo().create({
                **move._prepare_move_line_vals(quantity=line.quantity),
                'quantity': line.quantity,
                'uom_id': product_uom.id,
                'lot_id': line.lot_id.id,
            })
            move.picked = True
            move._action_done()
            move.maintenance_unit_cost = origin.maintenance_unit_cost
        return {'type': 'ir.actions.act_window_close'}


class OmMaintenancePartReturnLine(models.TransientModel):
    _name = 'om.maintenance.part.return.line'
    _description = 'Return Maintenance Parts Line'

    wizard_id = fields.Many2one('om.maintenance.part.return', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', compute='_compute_move', compute_sudo=True)
    uom_id = fields.Many2one('uom.uom', string="Unit", compute='_compute_move', compute_sudo=True)
    lot_id = fields.Many2one('stock.lot', string="Lot/Serial Number", readonly=True)
    used_qty = fields.Float(string="Used", digits='Product Unit', readonly=True)
    quantity = fields.Float(string="Return", digits='Product Unit')

    _quantity_positive = models.Constraint('CHECK(quantity >= 0)', 'The quantity to return cannot be negative.')

    @api.depends('move_id')
    def _compute_move(self):
        for line in self:
            line.product_id = line.move_id.product_id
            line.uom_id = line.move_id.product_id.uom_id

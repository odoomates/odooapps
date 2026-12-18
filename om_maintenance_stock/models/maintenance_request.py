from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tools import float_compare

OPEN_MOVES = ('draft', 'waiting', 'confirmed', 'partially_available', 'assigned')


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    parts_location_id = fields.Many2one(
        'stock.location', string="Take Parts From", compute='_compute_parts_location_id', store=True, readonly=False,
        precompute=True, check_company=True, domain="[('usage', '=', 'internal')]")
    part_move_ids = fields.One2many('stock.move', 'maintenance_request_id', string="Stock Moves")
    has_stock_parts = fields.Boolean(compute='_compute_parts_status', compute_sudo=True)
    has_consumed_parts = fields.Boolean(compute='_compute_parts_status', compute_sudo=True)
    parts_status = fields.Selection([
        ('missing', "Not Available"),
        ('available', "Available"),
        ('reserved', "Reserved"),
        ('used', "Used"),
    ], string="Spare Parts Status", compute='_compute_parts_status', compute_sudo=True)
    parts_cost = fields.Monetary(compute='_compute_parts_cost', string="Cost of Parts", compute_sudo=True,
                                 groups="maintenance.group_equipment_manager")
    currency_id = fields.Many2one(related='company_id.currency_id')

    @api.depends('company_id')
    def _compute_parts_location_id(self):
        warehouses = self.env['stock.warehouse'].sudo()
        for request in self:
            location = request.parts_location_id
            if location and location.company_id in (request.company_id, self.env['res.company']):
                continue
            request.parts_location_id = warehouses.search(
                [('company_id', '=', request.company_id.id)], limit=1).lot_stock_id

    @api.depends('part_ids.product_id', 'part_ids.status', 'part_ids.consumed_qty')
    def _compute_parts_status(self):
        for request in self:
            parts = request.part_ids.filtered('product_id')
            request.has_stock_parts = bool(parts)
            request.has_consumed_parts = any(part.consumed_qty > 0 for part in parts)
            statuses = set(parts.mapped('status'))
            request.parts_status = next(
                (status for status in ('missing', 'available', 'reserved', 'used') if status in statuses), False)

    @api.depends('part_move_ids.state', 'part_move_ids.quantity')
    def _compute_parts_cost(self):
        for request in self:
            request.parts_cost = request.part_move_ids._maintenance_cost()

    def write(self, vals):
        closing = self.browse()
        if vals.get('state') in ('done', 'cancelled'):
            closing = self.filtered(lambda request: request.state not in ('done', 'cancelled'))
        if 'parts_location_id' in vals or 'company_id' in vals:
            self.part_ids._release()
        res = super().write(vals)
        if closing:
            if vals['state'] == 'done':
                used = closing.part_ids.filtered(lambda part: part.product_id and part.use_qty > 0)
                if used:
                    used.request_id._check_can_move_parts()
                    used._consume()
            closing.part_ids._release()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_parts_used(self):
        if any(move.state == 'done' for move in self.sudo().part_move_ids):
            raise UserError(self.env._("A request with parts taken out of stock cannot be deleted: cancel it instead."))
        self.part_ids._release()

    def _check_can_move_parts(self):
        """ Parts leave the stock: for inventory users and equipment managers, on requests they can change. """
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group('stock.group_stock_user') \
                and not self.env.user.has_group('maintenance.group_equipment_manager'):
            raise AccessError(self.env._(
                "Only an inventory user or an equipment manager can take spare parts out of stock."))

    def _check_open_for_parts(self):
        self.ensure_one()
        self._check_can_move_parts()
        if self.state in ('done', 'cancelled'):
            raise UserError(self.env._("%s is closed. Reopen it to use more parts.", self.name))

    def action_reserve_parts(self):
        self._check_open_for_parts()
        self.part_ids._reserve()

    def action_fill_planned_parts(self):
        """ Enter what is still planned as used. Nothing leaves the stock yet. """
        self._check_open_for_parts()
        for part in self.part_ids.filtered('product_id'):
            part.use_qty = part._remaining_qty()

    def action_consume_parts(self):
        self._check_open_for_parts()
        parts = self.part_ids.filtered(lambda part: part.product_id and part.use_qty > 0)
        if not parts:
            raise UserError(self.env._("Enter the quantity used of each part first."))
        parts._consume()

    def action_return_parts(self):
        self.ensure_one()
        self._check_can_move_parts()
        wizard = self.env['om.maintenance.part.return'].create({
            'request_id': self.id,
            'line_ids': [Command.create(vals) for vals in self.sudo()._returnable_parts()],
        })
        if not wizard.line_ids:
            raise UserError(self.env._("No part of this request is left to return."))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Return Parts"),
            'res_model': 'om.maintenance.part.return',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _returnable_parts(self):
        """ What was used and not returned, per stock move and lot, in the unit of the product. """
        self.ensure_one()
        result = []
        for move in self.part_move_ids.filtered(lambda m: m.state == 'done' and not m.origin_returned_move_id):
            returned = {}
            for line in move.returned_move_ids.filtered(lambda m: m.state == 'done').move_line_ids:
                returned[line.lot_id] = returned.get(line.lot_id, 0.0) + line.quantity_product_uom
            used = {}
            for line in move.move_line_ids:
                used[line.lot_id] = used.get(line.lot_id, 0.0) + line.quantity_product_uom
            for lot, quantity in used.items():
                left = quantity - returned.get(lot, 0.0)
                if move.product_id.uom_id.compare(left, 0) > 0:
                    result.append({'move_id': move.id, 'lot_id': lot.id, 'used_qty': left})
        return result

    def action_view_part_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Stock Moves"),
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'views': [(self.env.ref('om_maintenance_stock.stock_move_view_list_maintenance').id, 'list'),
                      (False, 'form')],
            'domain': [('maintenance_request_id', '=', self.id)],
            'context': {'create': False},
        }


class OmMaintenanceRequestPart(models.Model):
    _inherit = 'om.maintenance.request.part'

    name = fields.Char(compute='_compute_name', store=True, readonly=False, precompute=True)
    quantity = fields.Float(string="Planned", digits='Product Unit')
    product_id = fields.Many2one('product.product', domain="[('type', '=', 'consu')]",
                                 index='btree_not_null', ondelete='restrict')
    tracking = fields.Selection(related='product_id.tracking')
    uom_id = fields.Many2one('uom.uom', string="Product Unit", compute='_compute_uom_id', store=True, readonly=False,
                             precompute=True)
    lot_ids = fields.Many2many('stock.lot', string="Lots/Serial Numbers", domain="[('product_id', '=', product_id)]",
                               groups="stock.group_stock_user,maintenance.group_equipment_manager", copy=False,
                               help="Lots to use next. Empty: the reserved ones, or the first to leave the stock.")
    use_qty = fields.Float(string="Use Now", digits='Product Unit', copy=False, aggregator=None,
                           help="Quantity used. It leaves the stock with Consume Parts or when the request is done.")
    consumed_qty = fields.Float(string="Used", digits='Product Unit', compute='_compute_consumed_qty', store=True,
                                compute_sudo=True, aggregator=None, help="Taken out of stock, returns deducted.")
    reserved_qty = fields.Float(string="Reserved", digits='Product Unit', compute='_compute_status', compute_sudo=True)
    free_qty = fields.Float(string="Available", digits='Product Unit', compute='_compute_status', compute_sudo=True,
                            help="Quantity in stock that nobody reserved.")
    status = fields.Selection([
        ('missing', "Not Available"),
        ('available', "Available"),
        ('reserved', "Reserved"),
        ('used', "Used"),
    ], compute='_compute_status', compute_sudo=True)
    move_ids = fields.One2many('stock.move', 'maintenance_part_id', string="Stock Moves")

    _use_qty_positive = models.Constraint('CHECK(use_qty >= 0)', 'The quantity used cannot be negative.')

    @api.depends('product_id')
    def _compute_name(self):
        for part in self:
            part.name = part.product_id.display_name or part.name

    @api.depends('product_id')
    def _compute_uom_id(self):
        for part in self:
            part.uom_id = part.product_id.uom_id

    @api.depends('move_ids.state', 'move_ids.quantity', 'uom_id')
    def _compute_consumed_qty(self):
        for part in self:
            part.consumed_qty = sum(
                move.uom_id._compute_quantity(move.quantity, part.uom_id, round=False)
                * (-1 if move.origin_returned_move_id else 1)
                for move in part.move_ids if move.state == 'done')

    @api.depends('product_id', 'uom_id', 'quantity', 'consumed_qty', 'move_ids.state', 'move_ids.quantity',
                 'request_id.parts_location_id')
    def _compute_status(self):
        for part in self:
            part.reserved_qty = part.free_qty = 0.0
            part.status = False
            if not part.product_id:
                continue
            uom = part.uom_id or part.product_id.uom_id
            part.reserved_qty = sum(
                move.uom_id._compute_quantity(move.quantity, uom, round=False)
                for move in part.move_ids if move.state in OPEN_MOVES)
            product = part.product_id.with_company(part.request_id.company_id).with_context(
                location=part.request_id.parts_location_id.id)
            part.free_qty = product.uom_id._compute_quantity(product.free_qty, uom, round=False)
            remaining = part._remaining_qty()
            if uom.compare(remaining, 0) <= 0:
                part.status = 'used'
            elif uom.compare(part.reserved_qty, remaining) >= 0:
                part.status = 'reserved'
            elif not product.is_storable or uom.compare(part.reserved_qty + part.free_qty, remaining) >= 0:
                part.status = 'available'
            else:
                part.status = 'missing'

    @api.onchange('lot_ids')
    def _onchange_lot_ids(self):
        if self.tracking == 'serial':
            self.use_qty = len(self.lot_ids)

    def write(self, vals):
        if {'product_id', 'uom_id', 'quantity'} & set(vals):
            if {'product_id', 'uom_id'} & set(vals):
                used = self.filtered(lambda part: any(move.state == 'done' for move in part.sudo().move_ids))
                if any(part[name].id != vals[name]
                       for part in used for name in ('product_id', 'uom_id') if name in vals):
                    raise UserError(self.env._("A part already taken out of stock cannot be changed to another one."))
            self._release()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        if any(move.state == 'done' for move in self.sudo().move_ids):
            raise UserError(self.env._("A part already taken out of stock cannot be removed. Return it instead."))
        self._release()

    def _remaining_qty(self):
        self.ensure_one()
        return max(self.quantity - self.consumed_qty, 0.0)

    def _open_moves(self):
        return self.sudo().move_ids.filtered(lambda move: move.state in OPEN_MOVES)

    def _release(self):
        """ Cancel what is reserved and not used. """
        moves = self._open_moves()
        if moves:
            moves._action_cancel()

    def _move_values(self, quantity):
        self.ensure_one()
        request = self.request_id
        if not request.parts_location_id:
            raise UserError(self.env._("%s: choose the location the parts are taken from.", request.name))
        return {
            'product_id': self.product_id.id,
            'product_uom_qty': quantity,
            'uom_id': self.uom_id.id or self.product_id.uom_id.id,
            'location_id': request.parts_location_id.id,
            'location_dest_id': request.company_id._get_maintenance_location().id,
            'company_id': request.company_id.id,
            'origin': request.name,
            'maintenance_request_id': request.id,
            'maintenance_part_id': self.id,
        }

    def _reserve(self):
        for part in self.sudo().filtered('product_id'):
            part = part.with_company(part.request_id.company_id)
            remaining = part._remaining_qty()
            if part.uom_id.compare(remaining, 0) <= 0:
                continue
            move = part._open_moves()[:1]
            if not move:
                move = self.env['stock.move'].sudo().with_company(part.company_id).create(part._move_values(remaining))
                move._action_confirm(merge=False)
            move._action_assign()

    def _consume(self):
        """ Take the quantity entered out of stock with a normal stock move: the reserved one if there is one, the
        rest of it stays reserved. """
        for part in self.sudo():
            part = part.with_company(part.request_id.company_id)
            quantity = part.use_qty
            move = part._open_moves()[:1]
            if not move:
                move = self.env['stock.move'].sudo().with_company(part.company_id).create(part._move_values(quantity))
                move._action_confirm(merge=False)
            if part.lot_ids:
                part._set_lots(move, quantity)
            else:
                move.quantity = quantity
                if part.tracking and any(not line.lot_id for line in move.move_line_ids):
                    raise UserError(self.env._(
                        "Choose the lots or serial numbers of %s: there is not enough of it in stock to choose them "
                        "automatically.", part.product_id.display_name))
            move.picked = True
            move._action_done()
            if move.state != 'done':
                raise UserError(self.env._("%s could not be taken out of stock.", part.product_id.display_name))
            move.maintenance_unit_cost = part.product_id.standard_price
            part.write({'use_qty': 0, 'lot_ids': [Command.clear()]})
            part._open_moves()._action_assign()

    def _set_lots(self, move, quantity):
        """ Use the chosen lots: one per serial number, as much as there is of each lot and the rest of the last. """
        self.ensure_one()
        uom = move.uom_id
        product_uom = self.product_id.uom_id
        left = uom._compute_quantity(quantity, product_uom, round=False)
        lots = self.lot_ids
        if self.tracking == 'serial' and float_compare(left, len(lots), precision_digits=2):
            raise UserError(self.env._(
                "%(product)s: %(quantity)s used but %(count)s serial numbers chosen.",
                product=self.product_id.display_name, quantity=quantity, count=len(lots)))
        move.move_line_ids.unlink()
        vals_list = []
        for index, lot in enumerate(lots, start=1):
            if product_uom.compare(left, 0) <= 0:
                break
            if self.tracking == 'serial':
                take = 1.0
            elif index == len(lots):
                take = left
            else:
                available = self.env['stock.quant'].sudo()._get_available_quantity(
                    self.product_id, move.location_id, lot_id=lot, strict=False)
                take = min(left, max(available, 0.0))
            if product_uom.compare(take, 0) <= 0:
                continue
            left -= take
            quants = self.env['stock.quant'].sudo()._get_reserve_quantity(
                self.product_id, move.location_id, take, lot_id=lot)
            for quant, reserved in quants:
                vals_list.append(move._prepare_move_line_vals(quantity=reserved, reserved_quant=quant))
                take -= reserved
            if product_uom.compare(take, 0) > 0:
                vals_list.append({**move._prepare_move_line_vals(quantity=take), 'lot_id': lot.id,
                                  'quantity': take, 'uom_id': product_uom.id})
        self.env['stock.move.line'].sudo().create(vals_list)

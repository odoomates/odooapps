from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import formatLang


class OmStockReservationMove(models.TransientModel):
    _name = 'om.stock.reservation.move'
    _description = 'Move Reservation'

    source_move_id = fields.Many2one('stock.move', 'From', readonly=True)
    source_hold_id = fields.Many2one('om.stock.reservation.hold', 'From Hold', readonly=True)
    source_name = fields.Char('Take From', compute='_compute_source')
    product_id = fields.Many2one('product.product', compute='_compute_source')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    available_target_ids = fields.Many2many('om.stock.reservation.report', compute='_compute_source')
    target_id = fields.Many2one(
        'om.stock.reservation.report', 'Give To', required=True, domain="[('id', 'in', available_target_ids)]")
    quantity_source = fields.Float('Reserved There', digits='Product Unit', compute='_compute_source')
    quantity_missing = fields.Float('Missing Here', digits='Product Unit', related='target_id.missing')
    quantity = fields.Float(
        digits='Product Unit', compute='_compute_quantity', store=True, readonly=False, required=True)
    reason = fields.Char(required=True)
    back_to_screen = fields.Boolean()

    @api.depends('source_move_id', 'source_hold_id')
    def _compute_source(self):
        for wizard in self:
            source = wizard.source_move_id or wizard.source_hold_id
            wizard.source_name = source._om_reservation_label() if source else False
            wizard.product_id = source.product_id
            wizard.quantity_source = wizard._get_source_quantity()
            wizard.available_target_ids = self.env['om.stock.reservation.report'].search([
                ('kind', '=', 'move'), ('product_id', '=', source.product_id.id), ('missing', '>', 0),
                ('warehouse_id', '=', wizard._get_warehouse().id), ('picked', '=', False),
                ('move_id', '!=', wizard.source_move_id.id),
            ]) if source else False

    @api.depends('target_id')
    def _compute_quantity(self):
        for wizard in self:
            wizard.quantity = min(wizard.quantity_source, wizard.target_id.missing)

    def _get_source_quantity(self):
        self.ensure_one()
        if self.source_hold_id:
            return self.source_hold_id.quantity_left
        return self.source_move_id._om_reservation_reserved() if self.source_move_id else 0.0

    def _get_warehouse(self):
        self.ensure_one()
        return self.source_hold_id.warehouse_id or self.source_move_id.location_id.sudo().warehouse_id

    def action_confirm(self):
        self.ensure_one()
        source = self.source_move_id or self.source_hold_id
        if not source:
            raise UserError(self.env._("Choose the reservation to move."))
        warehouse, product = self._get_warehouse(), source.product_id
        self._move(source, self.target_id.move_id, self.quantity, self.reason)
        if self.back_to_screen:
            return self.env['om.stock.reservation.screen']._open(product, warehouse)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model
    def _move(self, source, target, quantity, reason):
        """ Give a reserved quantity to another order, all of it or nothing.

        :param source: the move or the hold that has the stock
        :param target: the move that gets it
        :param quantity: in the unit of the product
        """
        if not self.env['om.stock.reservation']._can_manage():
            raise AccessError(self.env._("You are not allowed to move reservations."))
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._("Write why the reservation is moved."))
        from_hold = source._name == 'om.stock.reservation.hold'
        product = source.product_id
        warehouse = source.warehouse_id if from_hold else source.location_id.sudo().warehouse_id
        self.env['om.stock.reservation']._lock(product, warehouse)
        moves = target if from_hold else source | target
        moves.check_access('write')
        moves.picking_id.check_access('write')
        source.check_access('write')
        for move in moves:
            if problem := move._om_reservation_untouchable():
                raise UserError(problem)
        if source == target or target.product_id != product or target.company_id != source.company_id \
                or target.location_id.sudo().warehouse_id != warehouse:
            raise UserError(self.env._(
                "A reservation can only go to another order for the same product, in the same warehouse."))
        uom = product.uom_id
        reserved = source.quantity_left if from_hold else source._om_reservation_reserved()
        if from_hold and source.state != 'active':
            raise UserError(self.env._("This hold is closed."))
        if uom.compare(quantity, 0.0) <= 0 or uom.compare(quantity, reserved) > 0 \
                or uom.compare(quantity, target._om_reservation_missing()) > 0:
            raise UserError(self.env._(
                "The quantity must be above zero, at most what is reserved there and at most what is missing here."))
        before = target._om_reservation_reserved()
        if from_hold:
            source._lower(quantity, 'released', target)
        else:
            source._om_reservation_lower(quantity)
        target._om_reservation_grant({target: quantity})
        if uom.compare(target._om_reservation_reserved() - before, quantity):
            raise UserError(self.env._(
                "%(target)s cannot take exactly %(quantity)s %(unit)s of this stock: check its unit of measure, its "
                "packaging and the location it takes the goods from.",
                target=target._om_reservation_label(), unit=uom.name,
                quantity=formatLang(self.env, quantity, dp='Product Unit')))
        self.env['om.stock.reservation.log']._log(
            'move', product, warehouse, quantity, source=source, target=target, reason=reason)
        body = self.env._(
            "Reservation moved: %(quantity)s %(unit)s of %(product)s, from %(giver)s to %(receiver)s. "
            "Reason: %(reason)s",
            quantity=formatLang(self.env, quantity, dp='Product Unit'), unit=uom.name, product=product.display_name,
            giver=source._om_reservation_label(), receiver=target._om_reservation_label(), reason=reason)
        for move in moves:
            document = move._om_reservation_document()
            if document:
                document.message_post(body=body)

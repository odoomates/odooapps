from odoo import api, fields, models


class OmStockReservationScreen(models.TransientModel):
    """ Everything that wants the stock of one product in one warehouse. """
    _name = 'om.stock.reservation.screen'
    _description = 'Reservations of a Product'

    product_id = fields.Many2one('product.product', required=True, domain="[('is_storable', '=', True)]")
    warehouse_id = fields.Many2one('stock.warehouse', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity_on_hand = fields.Float('On Hand', digits='Product Unit', compute='_compute_quantities')
    quantity_reserved = fields.Float('Reserved', digits='Product Unit', compute='_compute_quantities')
    quantity_held = fields.Float('Held', digits='Product Unit', compute='_compute_quantities')
    quantity_kept = fields.Float('Kept Back', digits='Product Unit', compute='_compute_quantities')
    quantity_free = fields.Float('Free', digits='Product Unit', compute='_compute_quantities')
    quantity_missing = fields.Float('Missing', digits='Product Unit', compute='_compute_quantities')
    line_ids = fields.Many2many('om.stock.reservation.report', compute='_compute_quantities')

    @api.depends('product_id', 'warehouse_id')
    def _compute_display_name(self):
        for screen in self:
            screen.display_name = self.env._("Reservations: %s", screen.product_id.display_name or '')

    @api.depends('product_id', 'warehouse_id')
    def _compute_quantities(self):
        Report = self.env['om.stock.reservation.report']
        for screen in self:
            lines = Report.search([
                ('product_id', '=', screen.product_id.id), ('warehouse_id', '=', screen.warehouse_id.id)])
            quants = self.env['stock.quant'].search([
                ('product_id', '=', screen.product_id.id),
                ('location_id', 'child_of', screen.warehouse_id.lot_stock_id.ids),
            ])
            by_kind = lines.grouped('kind')
            on_hand, reserved = sum(quants.mapped('quantity')), sum(quants.mapped('reserved_quantity'))
            held = sum(by_kind.get('hold', Report).mapped('reserved'))
            kept = sum(by_kind.get('keep', Report).mapped('reserved'))
            screen.line_ids = lines
            screen.quantity_on_hand = on_hand
            screen.quantity_reserved = reserved
            screen.quantity_held = held
            screen.quantity_kept = kept
            screen.quantity_free = max(on_hand - reserved - held - kept, 0.0)
            screen.quantity_missing = sum(lines.mapped('missing'))

    @api.model
    def _open(self, product, warehouse=None):
        warehouse = warehouse or self.env.user._get_default_warehouse_id() or self.env['stock.warehouse'].search(
            [('company_id', 'in', self.env.companies.ids)], limit=1)
        screen = self.create({'product_id': product.id, 'warehouse_id': warehouse.id})
        return screen._get_action()

    def _get_action(self):
        self.ensure_one()
        return {
            'name': self.env._("Reservations"),
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_refresh(self):
        return self._get_action()

    def action_hold(self):
        self.ensure_one()
        return {
            'name': self.env._("Hold Stock"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.hold',
            'views': [(self.env.ref('om_stock_reservation.view_om_stock_reservation_hold_form_dialog').id, 'form')],
            'target': 'new',
            'context': {'default_product_id': self.product_id.id, 'default_warehouse_id': self.warehouse_id.id},
        }

    def action_share(self):
        self.ensure_one()
        return {
            'name': self.env._("Share the Stock Again"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.share',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_product_id': self.product_id.id, 'default_warehouse_id': self.warehouse_id.id},
        }

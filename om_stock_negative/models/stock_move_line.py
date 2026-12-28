from odoo import api, models


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # A line added to a finished operation moves the stock at once.
        done = lines.filtered(lambda line: line.state == 'done')
        if done:
            self.env['om.stock.negative']._enforce(done)
        return lines

    def write(self, vals):
        done = self.browse()
        if vals.keys() & {'quantity', 'product_uom_id', 'location_id', 'lot_id', 'package_id', 'owner_id', 'quant_id'}:
            done = self.filtered(lambda line: line.state == 'done')
        if not done:
            return super().write(vals)
        previous = self.env['om.stock.negative']._get_taken_quantities(done)
        res = super().write(vals)
        self.env['om.stock.negative']._enforce(done, previous=previous)
        return res

    def _action_done(self):
        self.env['om.stock.negative']._lock_quants(self)
        res = super()._action_done()
        self.env['om.stock.negative']._enforce(self.exists())
        return res

    def _om_negative_get_policy(self, company):
        """ See `om.stock.negative._get_policy`. """
        self.ensure_one()
        return self.env['om.stock.negative']._get_policy(self.product_id, self.location_id, company)

    def _om_negative_must_go_on(self):
        """ Whether a block policy must not stop this line: the shortage is only logged.

        Point of Sale moves the stock of orders already paid, when the order is sent or when the session is
        closed. The components used by a subcontractor are consumed by the receipt of the finished product.
        """
        self.ensure_one()
        return self._om_negative_is_pos() or self._om_negative_is_subcontracted()

    def _om_negative_is_pos(self):
        picking = self.picking_id
        if 'pos_session_id' in picking._fields and picking.sudo().pos_session_id:
            return True
        picking_type = picking.picking_type_id
        warehouse = picking_type.warehouse_id.sudo()
        return 'pos_type_id' in warehouse._fields and bool(picking_type) and warehouse.pos_type_id == picking_type

    def _om_negative_is_subcontracted(self):
        location = self.location_id.sudo()
        if 'is_subcontracting_location' not in location._fields:
            return False
        subcontracting = location.company_id.subcontracting_location_id
        return location.is_subcontracting_location or bool(subcontracting and location._child_of(subcontracting))

    def _om_negative_document(self):
        """ The document shown in the log. """
        self.ensure_one()
        if self.picking_id:
            return self.picking_id
        for name in ('scrap_id', 'raw_material_production_id', 'production_id', 'unbuild_id', 'repair_id'):
            if name in self.move_id._fields and self.move_id[name]:
                return self.move_id[name]
        return self.move_id

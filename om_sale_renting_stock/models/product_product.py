from odoo import models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _rental_get_capacity(self, company=None, warehouse=None):
        """With tracked stock: the units in the warehouse plus the units out on rental."""
        self.ensure_one()
        if not self.is_storable or not warehouse:
            return super()._rental_get_capacity(company=company, warehouse=warehouse)
        locations = warehouse.lot_stock_id | warehouse.rental_location_id
        return self.with_context(location=locations.ids).qty_available

    def _rental_get_booked_lines(self, start, stop, exclude_line=None, company=None, warehouse=None):
        """With tracked stock: only the rentals of the warehouse use its units."""
        lines = super()._rental_get_booked_lines(
            start, stop, exclude_line=exclude_line, company=company, warehouse=warehouse)
        if self.is_storable and warehouse:
            lines = lines.filtered(lambda line: line.order_id.warehouse_id == warehouse)
        return lines

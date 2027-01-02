from odoo import models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _get_free_qty(self, *, warehouse_id=None, om_website=None, **kwargs):
        """ Without what is kept back for others. What is kept back for nobody is already out of the free quantity.

        The quantity kept in a warehouse is never taken off the stock of another one. """
        free = super()._get_free_qty(warehouse_id=warehouse_id, **kwargs)
        website = (self.env.website if om_website is None else om_website).sudo()
        if free <= 0 or not website.om_reservation_hide_kept:
            return free
        domain = [('product_id', '=', self.id), ('is_restricted', '=', True)]
        if warehouse_id:
            domain.append(('warehouse_id', '=', warehouse_id))
        else:
            domain.append(('company_id', 'in', self.env.companies.ids))
        keeps = self.env['om.stock.reservation.keep'].sudo().search(domain)
        hidden = 0.0
        for warehouse, warehouse_keeps in keeps.grouped('warehouse_id').items():
            kept = sum(keep.quantity for keep in warehouse_keeps if not keep._is_for_website(website))
            if kept:
                stock = free if warehouse_id else super()._get_free_qty(warehouse_id=warehouse.id, **kwargs)
                hidden += min(kept, max(stock, 0.0))
        return max(free - hidden, 0.0)

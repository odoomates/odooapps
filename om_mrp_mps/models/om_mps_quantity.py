from odoo import api, fields, models


class OmMpsQuantity(models.Model):
    """ A quantity to order typed by the planner in place of the suggestion. It is not an order. """
    _name = 'om.mps.quantity'
    _description = 'Planned Quantity'
    _order = 'date, id'
    _rec_name = 'product_id'

    product_id = fields.Many2one('product.product', required=True, index=True, ondelete='cascade')
    warehouse_id = fields.Many2one('stock.warehouse', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True, index=True)
    date = fields.Date(required=True)
    quantity = fields.Float(digits='Product Unit', required=True)

    _quantity_positive = models.Constraint('CHECK(quantity >= 0)', 'A quantity to order cannot be negative.')

    @api.model
    def _set_quantity(self, product, warehouse, date_from, date_to, quantity):
        """ :param quantity: None to come back to the suggestion """
        warehouse._om_mps_lock()
        self.search([
            ('product_id', '=', product.id), ('warehouse_id', '=', warehouse.id),
            '|', ('date', '<', self._get_oldest_date()),
            '&', ('date', '>=', date_from), ('date', '<=', date_to),
        ]).unlink()
        if quantity is not None:
            self.create({
                'product_id': product.id, 'warehouse_id': warehouse.id, 'date': date_from, 'quantity': quantity})

    @api.model
    def _get_oldest_date(self):
        """ Quantities typed for longer ago belong to no period any more. """
        return fields.Date.subtract(fields.Date.today(), months=2)

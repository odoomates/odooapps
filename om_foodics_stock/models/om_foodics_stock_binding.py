from odoo import fields, models

TRANSACTION_KINDS = [
    ('1', 'Purchasing'),
    ('2', 'Transfer Sending'),
    ('3', 'Quantity Adjustment'),
    ('4', 'Return to Supplier'),
    ('5', 'Production'),
    ('6', 'Transfer Receiving'),
    ('7', 'Consumption from Production'),
    ('8', 'Consumption from Order'),
    ('9', 'Return from Order'),
    ('10', 'Waste from Order'),
    ('11', 'Return from Transfer'),
    ('12', 'Waste from Production'),
    ('count', 'Inventory Count'),
    ('levels', 'Stock Levels'),
]


class OmFoodicsInventoryCategory(models.Model):
    _name = 'om.foodics.inventory.category'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Inventory Category'

    record_id = fields.Many2one('product.category', string='Product Category', ondelete='cascade', index=True)
    reference = fields.Char(readonly=True)


class OmFoodicsInventoryItem(models.Model):
    """ A Foodics inventory item (an ingredient, a packaging, a produced item) and its Odoo product. """
    _name = 'om.foodics.inventory.item'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Inventory Item'

    record_id = fields.Many2one('product.product', string='Product', ondelete='cascade', index=True)
    sku = fields.Char(string='SKU', readonly=True)
    storage_unit = fields.Char(readonly=True, help="The unit the item is stored and counted in, in Foodics.")
    storage_uom_id = fields.Many2one('uom.uom', string='Storage Unit in Odoo', readonly=True,
                                     help="The Odoo unit of the Foodics storage unit: the quantities of Foodics are "
                                          "converted from it to the unit of the product. Empty: taken as they are.")
    ingredient_unit = fields.Char(readonly=True, help="The unit of the recipes, in Foodics.")
    factor = fields.Float(string='Storage to Ingredient Factor', readonly=True, digits=(16, 6),
                          help="How many ingredient units make one storage unit.")
    owned = fields.Boolean(string='Made by the Import', readonly=True,
                           help="The product was made by the import, and follows Foodics. A product of Odoo linked "
                                "by its SKU or barcode is not changed.")

    def _fdk_quantity(self, quantity, product=None):
        """ ``quantity`` in the storage unit of Foodics, in the unit of the product. """
        self.ensure_one()
        product = product or self.record_id
        uom = self.storage_uom_id
        if uom and product.uom_id and uom != product.uom_id and uom.category_id == product.uom_id.category_id:
            return uom._compute_quantity(quantity, product.uom_id, round=False)
        return quantity

    def _fdk_price(self, price, product=None):
        """ A price per storage unit of Foodics, per unit of the product. """
        self.ensure_one()
        quantity = self._fdk_quantity(1.0, product)
        return price / quantity if quantity else price


class OmFoodicsWarehouse(models.Model):
    """ A Foodics warehouse (a central kitchen, a store) and its Odoo warehouse. """
    _name = 'om.foodics.warehouse'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Warehouse'

    record_id = fields.Many2one('stock.warehouse', string='Warehouse', ondelete='set null', index='btree_not_null',
                                check_company=True)
    reference = fields.Char(readonly=True)
    deleted = fields.Boolean(readonly=True, help="Deleted in Foodics.")


class OmFoodicsStockTransaction(models.Model):
    """ A Foodics inventory transaction, a count, or the stock levels set at the cutover, and the Odoo
    stock moves made for it. """
    _name = 'om.foodics.stock.transaction'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Stock Transaction'
    _connector_record_field = 'move_ids'
    _order = 'business_date desc, id desc'

    move_ids = fields.Many2many('stock.move', string='Stock Moves', readonly=True)
    kind = fields.Selection(TRANSACTION_KINDS, required=True, readonly=True, index=True)
    business_date = fields.Date(readonly=True, index=True)
    location_name = fields.Char(string='Branch or Warehouse', readonly=True)
    state = fields.Selection([('done', 'Imported'), ('skipped', 'Not Imported')], default='done', required=True,
                             readonly=True, index=True)
    note = fields.Char(readonly=True, help="Why it was not imported.")
    move_count = fields.Integer(compute='_compute_move_count')

    def _compute_move_count(self):
        for transaction in self:
            transaction.move_count = len(transaction.move_ids)

    def action_open_moves(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'stock.move', 'name': self.name,
                'view_mode': 'list,form', 'domain': [('id', 'in', self.move_ids.ids)]}

    def action_import_again(self):
        """ Read the transactions not imported again (e.g. once their branch has a point of sale). """
        for transaction in self.filtered(lambda t: t.state == 'skipped' and t.kind not in ('count', 'levels')):
            backend = transaction.backend_id
            backend._fdk_check_active()
            external_id = transaction.external_id
            data = backend._fdk_client().get(f'inventory_transactions/{external_id}',
                                             {'include': backend._fdk_stock_includes()})
            transaction.unlink()
            if data:
                backend._fdk_stock_transaction(data)
        return True

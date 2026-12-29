from odoo import api, fields, models


class OmMpsItem(models.Model):
    _name = 'om.mps.item'
    _description = 'Planned Product'
    _order = 'sequence, id'
    _rec_name = 'product_id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', required=True, index=True, ondelete='cascade', check_company=True,
        domain="[('type', '=', 'consu'), '|', ('is_storable', '=', True), ('is_kits', '=', True)]")
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.user._get_default_warehouse_id())
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True, index=True)
    uom_id = fields.Many2one(related='product_id.uom_id')
    safety_stock = fields.Float(
        digits='Product Unit',
        help="Stock to keep at the end of each period. Empty: the minimum of the reordering rule, if there is one.")
    min_qty = fields.Float('Minimum Order', digits='Product Unit', help="No suggestion is smaller than this quantity.")
    multiple_qty = fields.Float(
        'Order Multiple', digits='Product Unit',
        help="Suggestions are rounded up to a multiple of this quantity. Empty: whole units of the bill of "
             "materials or of the vendor, as the reordering rules do.")
    loss_percent = fields.Float(
        'Production Loss (%)', digits=(5, 2),
        help="Share of a production that is usually lost: more is planned, and what is in production counts for "
             "less. Only for manufactured products.")

    _product_warehouse_unique = models.Constraint(
        'UNIQUE(product_id, warehouse_id)', 'This product is already planned in this warehouse.')
    _quantities_positive = models.Constraint(
        'CHECK(safety_stock >= 0 AND min_qty >= 0 AND multiple_qty >= 0)',
        'The quantities of a planned product cannot be negative.')
    _loss_range = models.Constraint(
        'CHECK(loss_percent >= 0 AND loss_percent < 100)', 'The production loss is between 0 and 100%.')

    @api.depends('product_id', 'warehouse_id')
    def _compute_display_name(self):
        for item in self:
            item.display_name = f'{item.product_id.display_name} ({item.warehouse_id.code})'

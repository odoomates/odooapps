from odoo import fields, models

from .om_stock_negative import POLICIES


class OmStockNegativeLog(models.Model):
    _name = 'om.stock.negative.log'
    _description = 'Negative Stock Log'
    _order = 'date desc, id desc'
    _rec_name = 'document_name'

    date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True, index=True)
    user_id = fields.Many2one('res.users', readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    document_model = fields.Char(readonly=True)
    document_id = fields.Many2oneReference('Document ID', model_field='document_model', readonly=True)
    document_name = fields.Char('Document', readonly=True)
    product_id = fields.Many2one('product.product', required=True, readonly=True, index=True,
                                 ondelete='cascade')
    product_category_id = fields.Many2one(related='product_id.categ_id', string='Product Category', store=True)
    location_id = fields.Many2one('stock.location', readonly=True, ondelete='cascade')
    warehouse_id = fields.Many2one(related='location_id.warehouse_id', string='Warehouse', store=True)
    lot_id = fields.Many2one('stock.lot', 'Lot/Serial Number', readonly=True, ondelete='set null')
    package_id = fields.Many2one('stock.quant.package', readonly=True, ondelete='set null')
    owner_id = fields.Many2one('res.partner', readonly=True, ondelete='set null')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity_needed = fields.Float('Needed', digits='Product Unit of Measure', readonly=True)
    quantity_on_hand = fields.Float('On Hand', digits='Product Unit of Measure', readonly=True, aggregator=None)
    quantity_missing = fields.Float('Missing', digits='Product Unit of Measure', readonly=True)
    policy = fields.Selection(POLICIES, readonly=True)
    policy_source = fields.Char('Policy From', readonly=True)
    result = fields.Selection([
        ('warned', 'Continued After Warning'),
        ('overridden', 'Block Overridden'),
        ('exception', 'Exception'),
        ('not_enforced', 'Never Blocked'),
    ], readonly=True)
    reason = fields.Char(readonly=True)

    def action_open_document(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.document_model,
            'res_id': self.document_id,
            'views': [(False, 'form')],
        }

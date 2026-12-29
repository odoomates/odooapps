from odoo import fields, models


class OmMpsOrder(models.Model):
    _inherit = 'om.mps.order'

    kind = fields.Selection(selection_add=[
        ('buy', 'Buy'),
        ('subcontract', 'Subcontract'),
    ], ondelete={'buy': 'set null', 'subcontract': 'set null'})
    purchase_line_ids = fields.One2many('purchase.order.line', 'om_mps_order_id', 'Purchase Order Lines', readonly=True)

    def _get_documents(self):
        return [*self.purchase_line_ids.order_id, *super()._get_documents()]

    def _prepare_procurement_values(self, plan, node, planned):
        values = super()._prepare_procurement_values(plan, node, planned)
        if node.orderpoint and node.orderpoint.supplier_id:
            values['supplierinfo_id'] = node.orderpoint.supplier_id
        elif node.seller:
            # the vendor of the plan, with the price for the quantity
            values['procurement_partner'] = node.seller['partner_id']
        return values

from odoo import api, fields, models


class OmCostSheetLine(models.Model):
    _inherit = 'om.cost.sheet.line'

    offer_id = fields.Many2one(
        'purchase.order.line', string="Supplier Price", compute='_compute_offer_id', store=True, copy=False,
        index='btree_not_null', ondelete='set null', groups='purchase.group_purchase_user',
        help="The line of the request for quotation the unit cost comes from.")

    @api.depends('product_id')
    def _compute_offer_id(self):
        for line in self:
            if line.offer_id.product_id != line.product_id:
                line.offer_id = False

    def _get_current_cost(self):
        offer = self.sudo().offer_id
        if offer and offer.product_id == self.product_id and offer.state != 'cancel':
            return offer._get_om_cost(self)
        return super()._get_current_cost()

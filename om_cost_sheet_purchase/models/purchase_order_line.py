from odoo import fields, models
from odoo.exceptions import UserError


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    om_cost_sheet_line_id = fields.Many2one(
        'om.cost.sheet.line', string="Cost Sheet Line", readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups='om_cost_sheet.group_cost_sheet_user')
    om_cost = fields.Float(
        string="Cost", compute='_compute_om_cost', digits='Product Price',
        groups='om_cost_sheet.group_cost_sheet_user',
        help="Without taxes, with the discount, in the unit and the currency of the cost sheet.")
    om_cost_used = fields.Boolean(
        string="Used", compute='_compute_om_cost', groups='om_cost_sheet.group_cost_sheet_user')

    def _compute_om_cost(self):
        for offer in self:
            line = offer.om_cost_sheet_line_id
            offer.om_cost = offer._get_om_cost(line) if line else 0.0
            offer.om_cost_used = bool(line) and line.sudo().offer_id == offer

    def _get_om_cost(self, line):
        """ :return: the price of the supplier for one unit of the cost sheet line `line` """
        self.ensure_one()
        if not self.product_qty:
            return 0.0
        price = self.uom_id._compute_price(self.price_subtotal / self.product_qty, line.product_uom_id)
        return self.currency_id._convert(
            price, line.currency_id, line.company_id, self.order_id.date_order or fields.Date.context_today(self),
            round=False)

    def action_om_use_cost(self):
        """ Take the price of the supplier in the cost sheet """
        self.ensure_one()
        line = self.om_cost_sheet_line_id
        if not line:
            raise UserError(self.env._("This price is not one of a cost sheet."))
        if self.product_id != line.product_id:
            raise UserError(self.env._("The product is not the one of the cost sheet any more."))
        cost = self._get_om_cost(line)
        if not cost:
            raise UserError(self.env._("Enter the price of the supplier first."))
        line.write({'offer_id': self.id, 'cost_unit': cost})
        return True

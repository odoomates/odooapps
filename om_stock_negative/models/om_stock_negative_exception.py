from odoo import fields, models


class OmStockNegativeException(models.Model):
    _name = 'om.stock.negative.exception'
    _description = 'Negative Stock Exception'
    _order = 'date_end desc, id desc'
    _check_company_auto = True

    name = fields.Char('Reason', required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    product_id = fields.Many2one(
        'product.product', check_company=True, ondelete='cascade',
        domain="[('is_storable', '=', True)]", help="Empty: all the products.")
    location_id = fields.Many2one(
        'stock.location', check_company=True, ondelete='cascade',
        domain="[('usage', 'in', ('view', 'internal', 'transit'))]",
        help="The location and the locations inside it. Empty: all the locations.")
    date_end = fields.Date(
        'Allowed Until', required=True, index=True,
        help="Negative stock is allowed up to and including this day.")

    def _matches(self, product, location):
        self.ensure_one()
        return (not self.product_id or self.product_id == product) \
            and (not self.location_id or location.sudo()._child_of(self.location_id))

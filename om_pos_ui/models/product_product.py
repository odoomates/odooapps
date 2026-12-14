from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    om_has_image = fields.Boolean(
        compute='_compute_om_has_image',
        help='The POS loads the products without their image: this tells whether there is one.')

    @api.depends('image_128')
    def _compute_om_has_image(self):
        for product, light in zip(self, self.with_context(bin_size=True)):
            product.om_has_image = bool(light.image_128)

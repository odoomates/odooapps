from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    mag_binding_ids = fields.One2many('om.magento.product.template', 'product_tmpl_id', string='Magento Products')

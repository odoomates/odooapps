from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    om_cis_labour = fields.Boolean(
        string="CIS Labour",
        help="Construction labour under the Construction Industry Scheme: on the vendor bills of a CIS subcontractor "
             "with the net or unmatched status, the CIS deduction is added to this product. The other products of "
             "the bill are materials, reported apart on the CIS return.")

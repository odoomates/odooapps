from odoo import models

from .mrp_bom import OWN_EDIT


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _update_uom(self, to_uom_id):
        # the unit of the product gets another name everywhere, also in the earlier revisions
        return super(ProductProduct, self.with_context(om_plm_own_edit=OWN_EDIT))._update_uom(to_uom_id)

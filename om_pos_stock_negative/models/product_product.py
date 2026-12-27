from odoo import models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _om_negative_get_components(self, company):
        """ What the kits among the products take from the stock.

        :return: dict {kit: {component: quantity for one kit, in the unit of the component}}
        """
        if not self or 'mrp.bom' not in self.env:
            return {}
        kits = {}
        boms = self.env['mrp.bom'].sudo()._bom_find(self, company_id=company.id, bom_type='phantom')
        for kit in self:
            bom = boms.get(kit)
            if not bom:
                continue
            factor = kit.uom_id._compute_quantity(1, bom.product_uom_id, round=False) / bom.product_qty
            kits[kit] = components = {}
            for bom_line, data in bom.explode(kit, factor)[1]:
                component = bom_line.product_id
                components[component] = components.get(component, 0.0) + bom_line.product_uom_id._compute_quantity(
                    data['qty'], component.uom_id, round=False)
        return kits

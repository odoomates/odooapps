from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _compute_kit_quantities(self, product_id, kit_qty, kit_bom, filters):
        """ What was moved with an earlier revision of a kit is counted with that revision. """
        boms = self.bom_line_id.bom_id
        earlier = boms.filtered(lambda bom: bom.om_revision_state == 'old')
        if not earlier:
            return super()._compute_kit_quantities(product_id, kit_qty, kit_bom, filters)
        root = kit_bom[:1]._om_plm_root()
        revisions = boms.filtered(lambda bom: bom._om_plm_root() == root)
        if len(revisions) > 1:
            others = self.filtered(lambda move: move.bom_line_id.bom_id not in revisions)
            return sum(
                (others | self.filtered(lambda move: move.bom_line_id.bom_id == revision))._compute_kit_quantities(
                    product_id, kit_qty, revision, filters)
                for revision in revisions)
        kits = {bom._om_plm_root().id: bom.id for bom in earlier}
        return super()._compute_kit_quantities(
            product_id, kit_qty, (revisions or kit_bom).with_context(om_plm_kits=kits), filters)

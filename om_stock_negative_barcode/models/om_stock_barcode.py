from odoo import api, models


class OmStockBarcode(models.AbstractModel):
    _inherit = 'om.stock.barcode'

    @api.model
    def picking_validate(self, picking_id, state=None):
        return super(OmStockBarcode, self.with_context(om_negative_dialog=True)).picking_validate(picking_id, state)

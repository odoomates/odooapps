from odoo import api, models
from odoo.exceptions import UserError


class OmStockBarcode(models.AbstractModel):
    _inherit = 'om.stock.barcode'

    # ------------------------------------------------------------------
    # Labels
    # ------------------------------------------------------------------

    @api.model
    def get_label_action(self, kind, res_id, print_format='pdf'):
        """The label wizard, or the label report, of Inventory for a product, a lot, a location, a package or a
        transfer. ``print_format``: pdf or zpl, where Inventory prints without a wizard."""
        self.env['stock.quant'].check_access('write')
        zpl = print_format == 'zpl'
        if kind == 'product':
            return self._label_record('product.product', res_id).action_open_label_layout()
        if kind == 'picking':
            return self._label_record('stock.picking', res_id).action_open_label_type()
        if kind == 'lot':
            lot = self._label_record('stock.lot', res_id)
            return self.env['lot.label.layout']._process_lot_labels(lot, 'zpl' if zpl else '4x12')
        if kind == 'location':
            location = self._label_record('stock.location', res_id)
            return self.env['stock.location.label.layout']._process_location_labels(location, 'zpl' if zpl else '4x7')
        if kind == 'package':
            package = self._label_record('stock.package', res_id)
            return self.env['stock.package.label.layout']._process_package_labels(package, 'zpl' if zpl else 'pdf')
        raise UserError(self.env._("There is no label for this."))

    @api.model
    def _label_record(self, model, res_id):
        record = self.env[model].browse(res_id).exists()
        if not record:
            raise UserError(self.env._("This record does not exist anymore."))
        record.check_access('read')
        return record

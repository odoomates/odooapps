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
        transfer. ``print_format``: pdf or zpl, where Inventory prints without a wizard; locations
        have a PDF label only."""
        self.env['stock.quant'].check_access('write')
        zpl = print_format == 'zpl'
        if kind == 'product':
            return self._label_record('product.product', res_id).action_open_label_layout()
        if kind == 'picking':
            return self._label_record('stock.picking', res_id).action_open_label_type()
        if kind == 'lot':
            lot = self._label_record('stock.lot', res_id)
            return self._label_report('stock.label_lot_template' if zpl else 'stock.action_report_lot_label', lot)
        if kind == 'location':
            location = self._label_record('stock.location', res_id)
            return self._label_report('stock.action_report_location_barcode', location)
        if kind == 'package':
            package = self._label_record('stock.quant.package', res_id)
            return self._label_report(
                'stock.label_package_template' if zpl else 'stock.action_report_quant_package_barcode_small', package)
        raise UserError(self.env._("There is no label for this."))

    @api.model
    def _label_report(self, xml_id, records):
        action = self.env.ref(xml_id).report_action(records.ids, config=False)
        action['close_on_report_download'] = True
        return action

    @api.model
    def _label_record(self, model, res_id):
        record = self.env[model].browse(res_id).exists()
        if not record:
            raise UserError(self.env._("This record does not exist anymore."))
        record.check_access('read')
        return record

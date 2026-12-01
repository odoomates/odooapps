from odoo.tests import tagged

from .common import item, mock_magento, order
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestStockAndShipments(MagentoOrderCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['stock.quant']._update_available_quantity(cls.mug, cls.store.warehouse_id.lot_stock_id, 5)

    def test_export_stock_items(self):
        self.mug_binding.stock_item_id = False
        job = self.store._connector_enqueue('_connector_job_mag_export_stock', {'full': True})
        with mock_magento({'GET stockItems/MUG-1': {'item_id': 77, 'qty': 1},
                           'PUT products/MUG-1/stockItems/77': 77}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('PUT products/MUG-1/stockItems/77'),
                         [{'stockItem': {'qty': 5, 'is_in_stock': True}}])
        self.assertEqual(self.mug_binding.stock_item_id, '77', "kept for the next time")

    def test_export_source_items(self):
        self.store.write({'stock_api': 'msi', 'msi_source_code': 'eu-west'})
        job = self.store._connector_enqueue('_connector_job_mag_export_stock', {'full': True})
        with mock_magento({'POST inventory/source-items': []}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('POST inventory/source-items'), [{'sourceItems': [
            {'sku': 'MUG-1', 'source_code': 'eu-west', 'quantity': 5, 'status': 1}]}])

    def test_shipment_with_tracking(self):
        carrier = self.env['delivery.carrier'].create({
            'name': 'UPS Ground', 'product_id': self.env['product.product'].create({'name': 'UPS', 'type': 'service'}).id})
        sale = self._sync(order(items=[item(1, 10, 'MUG-1', 2, 10.0)], total=20, shipping=5.0, total_paid=25,
                                grand_total=25))
        method = self.store.shipping_ids
        method.write({'carrier_id': carrier.id, 'carrier_code': 'ups'})
        picking = sale.picking_ids
        picking.write({'carrier_id': carrier.id, 'carrier_tracking_ref': '1Z999'})
        picking.move_ids.quantity = 1
        picking.move_ids.picked = True
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=picking.ids).button_validate()
        job = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_ship')])
        self.assertEqual(len(job), 1)
        with mock_magento({'POST order/5/ship': 901}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('POST order/5/ship'), [{
            'items': [{'order_item_id': 1, 'qty': 1.0}], 'notify': True,
            'tracks': [{'track_number': '1Z999', 'title': carrier.name, 'carrier_code': 'ups'}]}],
            "a partial shipment of what was delivered")
        self.assertEqual(picking.mag_shipment_id, '901')

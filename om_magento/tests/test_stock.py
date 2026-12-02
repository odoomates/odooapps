import unittest
from datetime import timedelta

from odoo import fields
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


@tagged('post_install', '-at_install')
class TestStockOfKits(MagentoOrderCase):
    """ With Manufacturing, the store may send the stock of its kits: the number of kits their
    components make, sent again when a component moves. Without the option, as before. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'mrp.bom' not in cls.env:
            raise unittest.SkipTest("Manufacturing is not installed")
        stock = cls.store.warehouse_id.lot_stock_id
        cls.env['stock.quant']._update_available_quantity(cls.mug, stock, 9)
        cls.lid = cls.env['product.product'].create({'name': 'Lid', 'default_code': 'LID-1', 'is_storable': True})
        cls.env['stock.quant']._update_available_quantity(cls.lid, stock, 3)
        cls.kit = cls.env['product.product'].create({'name': 'Mug Set', 'default_code': 'SET-1', 'type': 'consu'})
        cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.kit.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [fields.Command.create({'product_id': cls.mug.id, 'product_qty': 2}),
                             fields.Command.create({'product_id': cls.lid.id, 'product_qty': 1})]})
        template = cls.env['om.magento.product.template'].create({
            'store_id': cls.store.id, 'external_id': '30', 'product_tmpl_id': cls.kit.product_tmpl_id.id,
            'name': 'Mug Set', 'sku': 'SET-1', 'mag_type': 'simple'})
        cls.env['om.magento.product'].create({
            'store_id': cls.store.id, 'external_id': '30', 'product_id': cls.kit.id, 'sku': 'SET-1',
            'template_binding_id': template.id, 'stock_item_id': '1030'})
        cls.routes = {'PUT products/MUG-1/stockItems/1010': 1010, 'PUT products/SET-1/stockItems/1030': 1030}

    def _export(self, full=True):
        job = self.store._connector_enqueue('_connector_job_mag_export_stock', {'full': True} if full else None)
        with mock_magento(self.routes) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        return {path.split()[1].split('/')[1]: fake.bodies(path)[0]['stockItem']['qty'] for path in fake.paths()}

    def test_kits_sent_when_asked(self):
        self.assertEqual(self._export(), {'MUG-1': 9}, "without the option, the kit is not sent")
        self.store.stock_include_kits = True
        self.assertEqual(self._export(), {'MUG-1': 9, 'SET-1': 3}, "3 lids: 3 sets")

    def test_kit_sent_again_when_a_component_moves(self):
        self.store.stock_include_kits = True
        self.store.stock_last_sync = fields.Datetime.now() + timedelta(hours=1)
        self.assertEqual(self._export(full=False), {}, "nothing moved since")
        self.store.stock_last_sync = fields.Datetime.now() - timedelta(hours=1)
        self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.lid.id, 'location_id': self.store.warehouse_id.lot_stock_id.id,
            'inventory_quantity': 5}).action_apply_inventory()
        self.assertEqual(self._export(full=False), {'SET-1': 4}, "the lid moved: the set is sent, not the mug")

    def test_kit_in_product_export(self):
        Template = self.env['om.magento.product.template']
        self.assertNotIn('stock_item', Template._mag_product_values(self.store, self.kit, 'simple', 'Set', 4)[
            'extension_attributes'])
        self.store.stock_include_kits = True
        self.assertEqual(Template._mag_product_values(self.store, self.kit, 'simple', 'Set', 4)[
            'extension_attributes']['stock_item'], {'qty': 3, 'is_in_stock': True, 'manage_stock': True})

    def test_complete_order_with_a_kit_is_delivered(self):
        """ An order already shipped in Magento is delivered in Odoo, its kits too: their components
        leave the stock and the kit line is delivered. """
        self.env['om.magento.product'].search([('product_id', '=', self.kit.id)]).external_id = '30'
        sale = self._sync(order(status='complete', state='complete', items=[item(1, 30, 'SET-1', 1, 25.0)],
                                total=25.0))
        line = sale.order_line.filtered(lambda l: l.product_id == self.kit)
        self.assertEqual(sale.picking_ids.move_ids.product_id, self.mug | self.lid)
        self.assertEqual(set(sale.picking_ids.mapped('state')), {'done'})
        self.assertEqual(line.qty_delivered, 1.0)
        self.assertEqual(self.lid.with_context(warehouse_id=self.store.warehouse_id.id).qty_available, 2.0)

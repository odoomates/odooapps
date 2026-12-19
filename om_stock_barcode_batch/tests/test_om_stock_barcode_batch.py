from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestOmStockBarcodeBatch(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').implied_ids += (
            cls.env.ref('stock.group_stock_multi_locations') + cls.env.ref('stock.group_stock_picking_batch')
            + cls.env.ref('stock.group_production_lot') + cls.env.ref('stock.group_tracking_lot'))
        cls.user = new_test_user(cls.env, 'om_batch_picker', groups='stock.group_stock_user')
        cls.warehouse = cls.env['stock.warehouse'].create({'name': 'Batch', 'code': 'OMB'})
        cls.stock = cls.warehouse.lot_stock_id
        cls.type_out = cls.warehouse.out_type_id
        cls.type_out.write({'auto_batch': False, 'create_backorder': 'ask'})
        cls.shelf_a, cls.shelf_b = cls.env['stock.location'].create([
            {'name': name, 'barcode': f'OMB-{name}', 'location_id': cls.stock.id} for name in ('A', 'B')])
        cls.bolt, cls.nut = cls.env['product.product'].create([
            {'name': f'OMB {name}', 'barcode': f'OMB{name}', 'is_storable': True} for name in ('Bolt', 'Nut')])
        cls.drill = cls.env['product.product'].create(
            {'name': 'OMB Drill', 'barcode': 'OMBDrill', 'is_storable': True, 'tracking': 'serial'})
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.bolt, cls.shelf_b, 50)
        Quant._update_available_quantity(cls.nut, cls.shelf_a, 50)
        cls.serials = cls.env['stock.lot'].create([
            {'name': f'OMB-SN{index}', 'product_id': cls.drill.id} for index in range(3)])
        for serial in cls.serials:
            Quant._update_available_quantity(cls.drill, cls.shelf_a, 1, lot_id=serial)

    def setUp(self):
        super().setUp()
        self.App = self.env['om.stock.barcode'].with_user(self.user)
        self.state = {}

    def _order(self, *lines):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.type_out.id,
            'location_id': self.stock.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': qty, 'location_id': self.stock.id,
                'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            }) for product, qty in lines],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    def _batch(self, *pickings):
        batch = self.env['stock.picking.batch'].create({
            'picking_type_id': self.type_out.id,
            'picking_ids': [Command.link(picking.id) for picking in pickings],
        })
        batch.action_confirm()
        return batch

    def _scan(self, batch, *codes):
        for code in codes:
            answer = self.App.batch_scan(batch.id, code, self.state)
            self.state = answer['state']
        return answer

    def _done(self, picking, product):
        return sum(picking.move_line_ids.filtered(lambda ml: ml.product_id == product).mapped('om_barcode_qty'))

    def test_one_walk_by_location(self):
        first, second = self._order((self.bolt, 2), (self.nut, 1)), self._order((self.nut, 3))
        batch = self._batch(first, second)
        self.assertEqual(self.App.home_scan(batch.name), {'open': 'batch', 'id': batch.id})
        data = self.App.get_batch(batch.id)
        self.assertEqual(
            [(line['group']['id'], line['order']) for line in data['lines']],
            [(self.shelf_a.id, first.id), (self.shelf_a.id, second.id), (self.shelf_b.id, first.id)])
        self._scan(batch, 'OMBNut', 'OMBNut')
        self.assertEqual((self._done(first, self.nut), self._done(second, self.nut)), (1, 1))

    def test_quantity_shared_by_the_orders(self):
        first, second = self._order((self.nut, 4)), self._order((self.nut, 2))
        batch = self._batch(first, second)
        self.env['product.uom'].create({
            'product_id': self.nut.id, 'barcode': 'OMBNut6', 'uom_id': self.env['uom.uom'].create({
                'name': 'OMB 6', 'relative_factor': 6, 'relative_uom_id': self.env.ref('uom.product_uom_unit').id}).id})
        self.assertEqual(self._scan(batch, 'OMBNut6')['type'], 'success')
        self.assertEqual((self._done(first, self.nut), self._done(second, self.nut)), (4, 2))
        answer = self._scan(batch, 'OMBNut')
        self.assertEqual(answer['type'], 'error')
        self.assertEqual((self._done(first, self.nut), self._done(second, self.nut)), (4, 2))

    def test_too_many_registers_nothing(self):
        first = self._order((self.nut, 4))
        batch = self._batch(first)
        answer = self.App._try(lambda: self.App._batch_scan_product(batch, self.nut, 5, {}))
        self.assertEqual(answer['type'], 'error')
        self.assertFalse(self._done(first, self.nut))

    def test_order_not_fully_reserved(self):
        rope = self.env['product.product'].create({'name': 'OMB Rope', 'barcode': 'OMBRope', 'is_storable': True})
        self.env['stock.quant']._update_available_quantity(rope, self.shelf_a, 1)
        first = self._order((rope, 3))
        batch = self._batch(first)
        self.env['stock.quant']._update_available_quantity(rope, self.shelf_a, 9)
        self.assertEqual(self._scan(batch, *['OMBRope'] * 3)['type'], 'success')
        self.assertEqual([(line['done'], line['demand']) for line in self.App.get_batch(batch.id)['lines']], [(3, 3)])
        self.assertFalse(self.App.get_batch(batch.id)['missing'])
        self.assertEqual(self._scan(batch, 'OMBRope')['type'], 'error')
        self.assertEqual(self._done(first, rope), 3)

    def test_serial_number_once_in_the_batch(self):
        first, second = self._order((self.drill, 1)), self._order((self.drill, 1))
        batch = self._batch(first, second)
        self.assertEqual(self._scan(batch, 'OMBDrill', 'OMB-SN1')['type'], 'success')
        self.assertEqual(self._scan(batch, 'OMBDrill', 'OMB-SN1')['type'], 'error')
        self.assertEqual(self._scan(batch, 'OMB-SN2')['type'], 'success')
        scanned = (first + second).move_line_ids.filtered('om_barcode_qty').lot_id
        self.assertEqual(scanned, self.serials[1:])

    def test_cluster_box_per_order(self):
        self.type_out.om_barcode_cluster = True
        first, second = self._order((self.nut, 2)), self._order((self.nut, 1))
        batch = self._batch(first, second)
        answer = self._scan(batch, 'OMBNut')
        self.assertEqual(answer['state']['pending_box']['order_id'], first.id)
        self.assertFalse(self._done(first, self.nut), "Nothing is registered before the box.")
        self._scan(batch, 'OMB-BOX1')
        self.assertEqual(self._done(first, self.nut), 1)
        self.assertEqual(first.om_barcode_box_id.name, 'OMB-BOX1')
        self.assertEqual(self._scan(batch, 'OMBNut', 'OMB-BOX9')['type'], 'error')
        self.env['stock.package'].create({'name': 'OMB-EMPTY'})
        self.assertEqual(self._scan(batch, 'OMB-EMPTY')['type'], 'error', "Another box, also an empty one.")
        self.assertEqual(self._done(first, self.nut), 1)
        self.assertEqual(self._scan(batch, 'OMB-BOX1')['type'], 'success')
        answer = self._scan(batch, 'OMBNut', 'OMB-BOX1')
        self.assertEqual(answer['type'], 'error', "The box of the first order is not for the second one.")
        self._scan(batch, 'OMB-BOX2')
        self.assertEqual(second.move_line_ids.result_package_id.name, 'OMB-BOX2')
        result = self.App.batch_validate(batch.id, self.state)
        self.assertTrue(result['done'])
        self.assertEqual(
            (first + second).move_line_ids.mapped('result_package_id.name'), ['OMB-BOX1', 'OMB-BOX2'])

    def test_cluster_second_box_when_full(self):
        self.type_out.om_barcode_cluster = True
        first = self._order((self.nut, 3))
        batch = self._batch(first)
        self._scan(batch, 'OMBNut', 'OMBNut', 'OMB-BOX1')
        self.state = self.App.batch_new_box(batch.id, first.id, self.state)['state']
        self._scan(batch, 'OMBNut', 'OMB-BOX2')
        self.assertTrue(self.App.batch_validate(batch.id, self.state)['done'])
        self.assertEqual(
            {line.result_package_id.name: line.quantity for line in first.move_line_ids},
            {'OMB-BOX1': 2, 'OMB-BOX2': 1})

    def test_backorder_per_order(self):
        first, second, third = self._order((self.nut, 2)), self._order((self.nut, 3)), self._order((self.bolt, 1))
        batch = self._batch(first, second, third)
        self._scan(batch, 'OMBNut')
        self.state = self.App.batch_set_qty(
            batch.id, second.move_line_ids.id, 1, self.state, seen=0)['state']
        question = self.App.batch_validate(batch.id, self.state)['question']
        self.assertEqual([(order['id'], order['ask']) for order in question],
                         [(first.id, True), (second.id, True), (third.id, False)])
        self.assertEqual(first.state, 'assigned')
        result = self.App.batch_validate(batch.id, self.state, True, [second.id])
        self.assertTrue(result['done'])
        for picking in (first.backorder_ids, third):
            self.assertIn(picking.name, result['message'])
        self.assertIn('2 order', result['message'])
        self.assertEqual((first.state, second.state, third.state), ('done', 'done', 'assigned'))
        self.assertEqual(first.backorder_ids.move_ids.product_uom_qty, 1)
        self.assertFalse(second.backorder_ids)
        self.assertFalse(third.batch_id)

    def test_nothing_scanned_is_not_validated(self):
        first = self._order((self.nut, 2))
        batch = self._batch(first)
        self.assertEqual(self.App.batch_validate(batch.id, {}, True)['type'], 'error')
        self.assertEqual(first.state, 'assigned')

    def test_typed_quantity_does_not_overwrite(self):
        first = self._order((self.nut, 5))
        batch = self._batch(first)
        line = first.move_line_ids
        self._scan(batch, 'OMBNut', 'OMBNut')
        self.assertEqual(self.App.batch_set_qty(batch.id, line.id, 4, {}, seen=0)['type'], 'error')
        self.assertEqual(line.om_barcode_qty, 2)
        self.App.batch_set_qty(batch.id, line.id, 0, {}, delta=1)
        self.assertEqual(line.om_barcode_qty, 3)
        self.assertEqual(self.App.batch_set_qty(batch.id, line.id, 6, {}, seen=3)['type'], 'error')

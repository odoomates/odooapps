from odoo.tests import tagged

from .common import ShopFloorCase


@tagged('post_install', '-at_install')
class TestLots(ShopFloorCase):

    def setUp(self):
        super().setUp()
        self.bom = self._bom(
            self.shelf_serial, [(self.wood, 1, 0), (self.lacquer, 5, 0), (self.motor, 1, 0)], [('Assemble', self.saw)])
        self.production = self._order(self.bom, 2)
        self.workorder = self.production.workorder_ids
        self.lacquer_move = self.production.move_raw_ids.filtered(lambda m: m.product_id == self.lacquer)
        self.motor_move = self.production.move_raw_ids.filtered(lambda m: m.product_id == self.motor)

    def _taken(self, move):
        return sorted((line.lot_id.name, line.quantity) for line in move.move_line_ids if line.picked)

    def test_component_lots(self):
        self._ok('start', self.workorder)
        self.assertEqual(sum(self.lacquer_move.move_line_ids.mapped('quantity')), 10)
        self._ok('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-A')
        # the lot has 8 of the 10
        self.assertEqual(self._taken(self.lacquer_move), [('LACQ-A', 8)])
        self.assertIn('used up', self._error('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-A'))
        self._ok('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-B')
        self.assertEqual(self._taken(self.lacquer_move), [('LACQ-A', 8), ('LACQ-B', 2)])
        self.assertEqual(self.lacquer_move.quantity, 10)
        self.assertIn(
            'not in stock', self._error('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-EMPTY'))
        self.assertIn('NOPE', self._error('add_component_lot', self.workorder, self.lacquer_move.id, 'NOPE'))
        line = self.lacquer_move.move_line_ids.filtered(lambda ml: ml.lot_id == self.lot_b)
        self._ok('set_lot_qty', self.workorder, False, line.id, 4)
        self.assertEqual(self.lacquer_move.quantity, 12)
        line = self.lacquer_move.move_line_ids.filtered(lambda ml: ml.lot_id == self.lot_a)
        self.assertIn('in stock', self._error('set_lot_qty', self.workorder, False, line.id, 9))

    def test_new_component_lots(self):
        self.production.picking_type_id.use_create_components_lots = True
        self._ok('start', self.workorder)
        result = self._call('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-NEW')
        self.assertEqual(result['type'], 'warning', "a typing error must be seen")
        self.assertEqual(self._taken(self.lacquer_move), [('LACQ-NEW', 10)])

    def test_component_serials(self):
        self._ok('start', self.workorder)
        self._ok('add_component_lot', self.workorder, self.motor_move.id, 'MOT-4')
        self.assertIn('already', self._error('add_component_lot', self.workorder, self.motor_move.id, 'MOT-4'))
        result = self._floor().scan('MOT-3', 'wo', self.workorder.id)
        self.assertEqual(result['type'], 'success')
        self.assertEqual(self._taken(self.motor_move), [('MOT-3', 1), ('MOT-4', 1)])
        self.assertEqual(self.motor_move.quantity, 2)

    def test_finish_needs_lots(self):
        self._ok('start', self.workorder)
        self.assertIn('serial numbers of', self._error('finish', self.workorder, False))
        self._ok('add_finished_lot', self.workorder, 'SH-1')
        self.assertEqual(self.production.qty_producing, 1)
        self._ok('add_finished_lot', self.workorder, 'SH-2')
        self.assertIn('all its', self._error('add_finished_lot', self.workorder, 'SH-3'))
        self.lacquer_move.move_line_ids.unlink()
        self.assertIn('0 of 10', self._error('finish', self.workorder, False))
        self._ok('add_component_lot', self.workorder, self.lacquer_move.id, 'LACQ-B')
        self._ok('finish', self.workorder, False)
        self.assertEqual(self.production.state, 'done')
        self.assertEqual(self.production.lot_producing_ids.mapped('name'), ['SH-1', 'SH-2'])
        self.assertEqual(self.lot_b.product_qty, 40)
        self.assertEqual(self.production.move_finished_ids.move_line_ids.lot_id.mapped('name'), ['SH-1', 'SH-2'])

    def test_unconfirmed_lots_are_not_hidden(self):
        """ One serial number of two taken: the order must not be closed as if both were used. """
        self._ok('start', self.workorder)
        self._ok('generate_finished_lots', self.workorder)
        self.assertEqual(len(self.production.lot_producing_ids), 2)
        self._ok('add_component_lot', self.workorder, self.motor_move.id, 'MOT-1')
        result = self._call('finish', self.workorder, False)
        self.assertEqual(
            [(line['product'], line['used'], line['planned']) for line in result['ask']['lines']], [('Motor', 1, 2)])
        self._ok('finish', self.workorder, False, True, ['keep'])
        self.assertEqual(self.motor.qty_available, 3)

    def test_partial_serials(self):
        self._ok('start', self.workorder)
        self._ok('add_finished_lot', self.workorder, 'SH-1')
        self.assertIn('follows', self._error('set_qty', self.workorder, False, 2))
        self._ok('finish', self.workorder, False, True, ['backorder'])
        self.assertEqual(self.production.qty_produced, 1)
        backorder = self.production.production_group_id.production_ids - self.production
        self.assertEqual((backorder.product_qty, backorder.workorder_ids.state), (1, 'ready'))
        self._ok('start', backorder.workorder_ids)
        self.assertIn('already produced', self._error('add_finished_lot', backorder.workorder_ids, 'SH-1'))

    def test_remove_finished_serial(self):
        self._ok('start', self.workorder)
        self._ok('add_finished_lot', self.workorder, 'SH-1')
        self._ok('remove_finished_lot', self.workorder, self.production.lot_producing_ids.id)
        self.assertFalse(self.production.lot_producing_ids)
        self.assertEqual(self.production.qty_producing, 2)

    def test_scrap_lot(self):
        self.assertIn('Which lot', self._error('scrap', self.workorder, self.lacquer_move.id, 1))
        self._ok('scrap', self.workorder, self.lacquer_move.id, 1, [], 'LACQ-B')
        self.assertEqual(self.lot_b.product_qty, 49)

    def test_scan(self):
        floor = self._floor()
        self.assertEqual(floor.scan(self.workorder.barcode)['open'], {'kind': 'wo', 'id': self.workorder.id})
        self.assertEqual(floor.scan(self.production.name)['open'], {'kind': 'wo', 'id': self.workorder.id})
        self.assertEqual(floor.scan('WC-SAW')['workcenter_id'], self.saw.id)
        self.assertEqual(floor.scan('???')['type'], 'error')
        job = ('wo', self.workorder.id)
        self.assertIn('Start', floor.scan(self.wood.barcode, *job)['message'])
        self._ok('start', self.workorder)
        self.assertEqual(floor.scan(self.wood.barcode, *job)['type'], 'success')
        wood_move = self.production.move_raw_ids.filtered(lambda m: m.product_id == self.wood)
        self.assertEqual((wood_move.picked, wood_move.quantity), (True, 2))
        self.assertEqual(floor.scan(self.wood.barcode, *job)['type'], 'info')
        self.assertEqual(wood_move.quantity, 2)
        self.assertEqual(floor.scan('LACQ', *job)['target'], self.lacquer_move.id)
        self.assertEqual(floor.scan('LACQ-B', *job, self.lacquer_move.id)['type'], 'success')
        self.assertEqual(floor.scan(self.shelf_serial.barcode, *job)['target'], 'finished')
        self.assertEqual(floor.scan('SH-9', *job, 'finished')['type'], 'success')
        self.assertIn('not on this order', floor.scan('SOMETHING', *job)['message'])

    def test_whole_order_components(self):
        """ Components without operation are asked for on the last operation only. """
        bom = self._bom(self.shelf, [(self.lacquer, 1, None)], [('Cut', self.saw), ('Varnish', self.paint)])
        production = self._order(bom, 1)
        cut, varnish = production.workorder_ids.sorted('sequence')
        production.move_raw_ids.move_line_ids.unlink()
        self._ok('start', cut)
        production.move_raw_ids.move_line_ids.unlink()
        self._ok('finish', cut, False)
        self._ok('start', varnish)
        self.assertIn('Lacquer', self._error('finish', varnish, False))
        self._ok('add_component_lot', varnish, production.move_raw_ids.id, 'LACQ-A')
        self._ok('finish', varnish, False)
        self.assertEqual(self.lot_a.product_qty, 7)

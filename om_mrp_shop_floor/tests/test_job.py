from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import ShopFloorCase


@tagged('post_install', '-at_install')
class TestJob(ShopFloorCase):

    def setUp(self):
        super().setUp()
        self.bom = self._bom(
            self.shelf, [(self.wood, 2, 0)], [('Cut', self.saw), ('Varnish', self.paint)])
        self.production = self._order(self.bom, 10)
        self.cut, self.varnish = self.production.workorder_ids.sorted('sequence')

    def _backdate(self, workorder, minutes):
        """ Let the running timers have started `minutes` ago. """
        timers = workorder.time_ids.filtered(lambda t: not t.date_end)
        timers.date_start = fields.Datetime.now() - timedelta(minutes=minutes)

    def test_full_order(self):
        board = self._floor().get_board(self.saw.id)
        self.assertEqual([(job['id'], job['status']) for job in board['jobs']], [(self.cut.id, 'ready')])
        self.assertEqual(self._floor().get_board(self.paint.id)['jobs'][0]['status'], 'waiting')
        self.assertIn('Cut', self._error('start', self.varnish))

        self.assertEqual(self._ok('start', self.cut)['job']['qty_producing'], 10)
        self._backdate(self.cut, 6)
        self._ok('pause', self.cut)
        self.assertAlmostEqual(self.cut.duration, 6, delta=0.1)
        self._ok('start', self.cut)
        self.assertTrue(self._ok('finish', self.cut, False)['closed'])
        self.assertEqual(self.cut.state, 'done')
        self.assertFalse(self.cut.time_ids.filtered(lambda t: not t.date_end))

        self._ok('start', self.varnish)
        result = self._ok('finish', self.varnish, False)
        self.assertEqual(result['done']['id'], self.production.id)
        self.assertEqual(self.production.state, 'done')
        self.assertEqual(self.production.qty_produced, 10)
        self.assertEqual(self.production.move_raw_ids.quantity, 20)
        self.assertEqual(self.shelf.qty_available, 10)
        self.assertEqual(self.wood.qty_available, 80)

    def test_partial_backorder(self):
        self._ok('start', self.cut)
        self._ok('set_qty', self.cut, False, 4)
        self._ok('finish', self.cut, False)
        self._ok('start', self.varnish)
        result = self._call('finish', self.varnish, False)
        self.assertEqual(result['ask'], {'question': 'backorder', 'made': 4, 'left': 6, 'uom': self.shelf.uom_id.name})
        self.assertEqual(self.varnish.state, 'progress', "nothing is finished before the operator answers")
        result = self._ok('finish', self.varnish, False, True, ['backorder'])
        self.assertEqual(self.production.state, 'done')
        backorder = self.production.production_group_id.production_ids - self.production
        self.assertEqual(backorder.product_qty, 6)
        self.assertIn(backorder.name, result['message'])
        self.assertEqual(backorder.workorder_ids.mapped('qty_remaining'), [6, 6])
        self.assertEqual(self.wood.qty_available, 92)

    def test_no_backorder(self):
        self._ok('start', self.cut)
        self._ok('set_qty', self.cut, False, 4)
        self._ok('finish', self.cut, False)
        self._ok('start', self.varnish)
        # without the rest, the components are compared with the whole order
        result = self._call('finish', self.varnish, False, True, ['close'])
        self.assertEqual(result['ask']['question'], 'consumption')
        self._ok('finish', self.varnish, False, True, ['close', 'keep'])
        self.assertEqual(self.production.production_group_id.production_ids, self.production)
        self.assertEqual(self.production.qty_produced, 4)
        self.assertEqual(self.wood.qty_available, 92)

    def test_consumption(self):
        self._ok('start', self.cut)
        move = self.cut.move_raw_ids
        result = self._ok('set_component', self.cut, False, move.id, 23)
        self.assertEqual(result['job']['components'][0]['recorded'], 23)
        self._ok('finish', self.cut, False)
        self._ok('start', self.varnish)
        ask = self._call('finish', self.varnish, False)['ask']
        self.assertEqual([(line['used'], line['planned']) for line in ask['lines']], [(23, 20)])
        self._ok('finish', self.varnish, False, True, ['keep'])
        self.assertEqual(self.wood.qty_available, 77)

    def test_consumption_none_used(self):
        self._ok('start', self.cut)
        self._ok('set_component', self.cut, False, self.cut.move_raw_ids.id, 0)
        self._ok('finish', self.cut, False)
        self._ok('start', self.varnish)
        ask = self._call('finish', self.varnish, False)['ask']
        self.assertEqual([(line['used'], line['planned']) for line in ask['lines']], [(0, 20)])
        self._ok('finish', self.varnish, False, True, ['keep'])
        self.assertEqual(self.wood.qty_available, 100)

    def test_changed_on_another_tablet(self):
        seen = self._ok('start', self.cut)['job']['token']
        self._ok('set_qty', self.cut, seen, 5, user=self.operator_2)
        result = self._call('set_qty', self.cut, seen, 9)
        self.assertEqual(result['type'], 'warning')
        self.assertEqual(self.production.qty_producing, 5)
        self.assertEqual(result['job']['qty_producing'], 5)
        self._ok('set_qty', self.cut, result['job']['token'], 9)
        self.assertEqual(self.production.qty_producing, 9)

    def test_finished_on_another_tablet(self):
        token = self._ok('start', self.cut)['job']['token']
        self._ok('finish', self.cut, token, user=self.operator_2)
        result = self._call('finish', self.cut, token)
        self.assertEqual((result['type'], result['closed']), ('error', True))
        self.assertEqual(self.cut.qty_produced, 10)

    def test_two_operators(self):
        self._ok('start', self.cut)
        self._ok('start', self.cut)
        self.assertEqual(len(self.cut.time_ids), 1, "a second tap does not start a second timer")
        self._ok('start', self.cut, user=self.operator_2)
        self._backdate(self.cut, 5)
        self._ok('pause', self.cut)
        job = self._call('get_job', self.cut)
        self.assertEqual((job['status'], job['mine'], job['working']), ('running', False, [self.operator_2.name]))
        self._ok('pause', self.cut, True)
        self.assertEqual(self._call('get_job', self.cut)['status'], 'paused')
        self.assertAlmostEqual(self.cut.duration, 5, delta=0.1)
        self.assertAlmostEqual(self.cut.cost, 5, delta=0.2)

    def test_close_later(self):
        self._ok('start', self.cut)
        self._ok('finish', self.cut, False)
        self._ok('start', self.varnish)
        self._ok('finish', self.varnish, False, False)
        self.assertEqual(self.production.state, 'to_close')
        self.assertFalse(self._floor().get_board(self.saw.id)['jobs'])
        jobs = self._floor().get_board(self.paint.id)['jobs']
        self.assertEqual(
            [(job['kind'], job['id'], job['status']) for job in jobs], [('mo', self.production.id, 'to_close')])
        self._ok('finish', self.production, False)
        self.assertEqual(self.production.state, 'done')

    def test_without_work_orders(self):
        production = self._order(self._bom(self.shelf, [(self.wood, 1, None)]), 5)
        jobs = self._floor().get_board(False)['jobs']
        self.assertIn(('mo', production.id, 'ready'), [(job['kind'], job['id'], job['status']) for job in jobs])
        self.assertIn('Start', self._error('finish', production, False))
        self._ok('start', production)
        self._ok('set_qty', production, False, 3)
        self._ok('finish', production, False, True, ['backorder'])
        self.assertEqual((production.state, production.qty_produced), ('done', 3))
        self.assertEqual(self.wood.qty_available, 97)

    def test_quantity_limits(self):
        self.assertIn('Start', self._error('set_qty', self.cut, False, 5))
        self._ok('start', self.cut)
        self._error('set_qty', self.cut, False, 0)
        self.assertEqual(self._call('set_qty', self.cut, False, 12)['type'], 'warning')

    def test_continuous(self):
        bom = self._bom(self.shelf, [(self.wood, 1, 0)], [('Cut', self.saw), ('Varnish', self.paint)], continuous=True)
        production = self._order(bom, 10)
        cut, varnish = production.workorder_ids.sorted('sequence')
        self._ok('start', cut)
        self._ok('set_qty', cut, False, 3)
        self.assertEqual((cut.qty_produced, varnish.state), (3, 'ready'))
        self._ok('set_qty', cut, False, 4)
        self.assertEqual(cut.qty_produced, 7)
        self._ok('finish', cut, False)
        self.assertEqual(cut.move_raw_ids.quantity, 7)
        self._ok('start', varnish)
        self._ok('set_qty', varnish, False, 7)
        self._ok('finish', varnish, False, True, ['backorder'])
        self.assertEqual((production.state, production.qty_produced), ('done', 7))
        self.assertEqual((production.production_group_id.production_ids - production).product_qty, 3)
        self.assertEqual(self.wood.qty_available, 93)

    def test_scrap(self):
        reason = self.env['stock.scrap.reason.tag'].create({'name': 'Broken'})
        move = self.cut.move_raw_ids
        self._ok('scrap', self.cut, move.id, 3, reason.ids)
        self.assertEqual(self.wood.qty_available, 97)
        scrap = self.env['stock.move'].search([
            ('raw_material_production_id', '=', self.production.id), ('is_scrap', '=', True)])
        self.assertEqual((scrap.quantity, scrap.state, scrap.scrap_reason_tag_ids), (3, 'done', reason))
        self.assertIn('less than', self._error('scrap', self.cut, move.id, 500))
        self.assertEqual(self.wood.qty_available, 97)
        self.assertFalse(self.env['stock.move'].search([('product_id', '=', self.wood.id), ('quantity', '=', 500)]))

from odoo import Command
from odoo.tests import tagged

from odoo.addons.om_mrp_shop_floor.tests.common import ShopFloorCase


@tagged('post_install', '-at_install')
class TestShopFloorQuality(ShopFloorCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['om.quality.point'].search([]).active = False
        cls.bom = cls._bom(cls.shelf_serial, [(cls.wood, 1, 0)], [('Cut', cls.saw), ('Varnish', cls.paint)])
        cls.cut_point, cls.lot_point = cls.env['om.quality.point'].create([{
            'name': 'Straight edges', 'point_type': 'workorder', 'test_type': 'passfail', 'is_blocking': True,
            'operation_ids': [Command.link(cls.bom.operation_ids[0].id)],
        }, {
            'name': 'Final look', 'point_type': 'production', 'test_type': 'passfail', 'is_blocking': True,
            'frequency': 'lot', 'product_ids': [Command.link(cls.shelf_serial.id)],
        }])

    def test_checks_hold_the_job(self):
        production = self._order(self.bom, 1)
        cut, varnish = production.workorder_ids.sorted('sequence')
        check = production._om_quality_checks()
        self.assertEqual(check.workorder_id, cut)
        step = self._ok('start', cut)['job']['steps'][0]
        self.assertEqual((step['key'], step['name'], step['done']), (f'check-{check.id}', 'Straight edges', False))
        result = self._call('finish', cut, False)
        self.assertEqual((result['type'], result['action']['tag']), ('error', 'om_quality_check_dialog'))
        self.assertEqual(cut.state, 'progress')
        self.assertEqual(self._call('open_step', cut, step['key'])['tag'], 'om_quality_check_dialog')
        check.with_user(self.operator).action_pass()
        self.assertTrue(self._call('get_job', cut)['steps'][0]['done'])
        self._ok('finish', cut, False)

        self.assertFalse(self._ok('start', varnish)['job']['steps'], "the check of another operation is not shown")
        self._ok('add_finished_lot', varnish, 'Q-1')
        result = self._call('finish', varnish, False)
        self.assertIn('Final look', result['message'])
        lot_check = production._om_quality_checks() - check
        self.assertEqual((lot_check.lot_id.name, lot_check.state), ('Q-1', 'todo'))
        self._call('finish', varnish, False)
        self.assertEqual(len(production._om_quality_checks()), 2, "asked twice, created once")
        self.assertEqual(result['job']['steps'][0]['key'], f'check-{lot_check.id}')
        lot_check.with_user(self.operator).action_pass()
        self._ok('finish', varnish, False)
        self.assertEqual(production.state, 'done')

from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.om_mrp_shop_floor.tests.common import ShopFloorCase


@tagged('post_install', '-at_install')
class TestOperators(ShopFloorCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.anna, cls.bob, cls.carl = cls.env['hr.employee'].create([
            {'name': 'Anna', 'pin': '1234', 'barcode': 'BADGE-ANNA'},
            {'name': 'Bob', 'pin': '9876', 'barcode': 'BADGE-BOB'},
            {'name': 'Carl'},
        ])
        cls.production = cls._order(cls._bom(cls.shelf, [(cls.wood, 1, 0)], [('Cut', cls.saw)]), 5)
        cls.cut = cls.production.workorder_ids

    def _floor(self, user=None, operator=''):
        return super()._floor(user).with_context(om_shop_floor_operator=operator)

    def _badge(self, employee, user=None):
        return self._floor(user).scan(employee.barcode)['operator']['pass']

    def _work(self, method, operator, *args, user=None):
        return getattr(self._floor(user, operator), method)('wo', self.cut.id, *args)

    def _open(self):
        return self.cut.time_ids.filtered(lambda timer: not timer.date_end)

    def test_pin(self):
        floor = self._floor()
        listed = floor.get_operators()
        self.assertIn({'id': self.anna.id, 'name': 'Anna'}, listed)
        self.assertNotIn(self.carl.id, [employee['id'] for employee in listed])
        self.assertNotIn('1234', str(listed))
        self.assertEqual(floor.sign_in(self.carl.id, '')['type'], 'error')
        self.assertEqual(floor.sign_in(self.carl.id, False)['type'], 'error')
        self.assertEqual(floor.sign_in(self.anna.id, '9876')['type'], 'error')
        result = floor.sign_in(self.anna.id, '1234')
        self.assertEqual(result['operator']['name'], 'Anna')
        self.assertNotIn('1234', result['operator']['pass'])
        self.assertEqual(self.anna.om_pin_failures, 0)

    def test_pin_cannot_be_guessed(self):
        floor = self._floor()
        for _attempt in range(5):
            self.assertEqual(floor.sign_in(self.anna.id, '0000')['type'], 'error')
        self.assertEqual(floor.sign_in(self.anna.id, '1234')['type'], 'error', "the right PIN rests too")
        self.assertIn('operator', floor.sign_in(self.bob.id, '9876'))
        self.anna.om_pin_locked_until = fields.Datetime.now() - timedelta(seconds=1)
        self.assertIn('operator', floor.sign_in(self.anna.id, '1234'))

    def test_pass(self):
        token = self._badge(self.anna)
        self.assertEqual(self._floor(operator=token)._operator(), self.anna)
        employee_id, expiry, signature = token.split('-')
        for forged in (f'{self.bob.id}-{expiry}-{signature}', f'{employee_id}-{int(expiry) + 9}-{signature}',
                       f'{employee_id}-{expiry}-', 'x', f'{self.bob.id}'):
            self.assertFalse(self._floor(operator=forged)._operator(), forged)
        self.assertFalse(self._floor(self.operator_2, token)._operator(), "the pass belongs to the user of the tablet")
        with patch('odoo.addons.om_mrp_shop_floor_hr.models.om_mrp_shop_floor.time.time', return_value=int(expiry) + 1):
            self.assertFalse(self._floor(operator=token)._operator())
        self.anna.pin = '4321'
        result = self._work('start', token)
        self.assertEqual((result['type'], result['sign_out']), ('error', True))
        self.assertFalse(self.cut.time_ids)

    def test_two_operators_on_one_tablet(self):
        anna, bob = self._badge(self.anna), self._badge(self.bob)
        self.assertTrue(self._work('start', anna)['job']['mine'])
        self.assertFalse(self._work('get_job', bob)['mine'])
        self.assertEqual(self._work('start', bob)['job']['working'], ['Anna', 'Bob'])
        self._work('start', bob)
        self.assertEqual(self._open().employee_id, self.anna + self.bob)
        self.assertEqual(len(self._open()), 2)
        self._open().date_start = fields.Datetime.now() - timedelta(minutes=10)
        self._work('pause', anna)
        self.assertEqual(self._open().employee_id, self.bob)
        self._work('pause', bob)
        self.assertFalse(self._open())
        for employee in self.anna + self.bob:
            timers = self.cut.time_ids.filtered(lambda timer: timer.employee_id == employee)
            self.assertAlmostEqual(sum(timers.mapped('duration')), 10, delta=0.1)
        # the work centre worked ten minutes: the second operator does not double its cost
        self.assertAlmostEqual(self.cut.duration, 10, delta=0.1)
        self.assertAlmostEqual(self.cut.cost, 10, delta=0.2)

    def test_pause_from_another_tablet(self):
        self._work('start', self._badge(self.anna))
        result = self._work('pause', self._badge(self.anna, self.operator_2), user=self.operator_2)
        self.assertEqual(result['type'], 'success')
        self.assertFalse(self._open())

    def test_same_employee_twice(self):
        self._work('start', self._badge(self.anna))
        with self.assertRaises(ValidationError):
            self._open().copy({'date_end': False, 'user_id': self.operator_2.id})

    def test_office_is_unchanged(self):
        workorder = self.cut.with_user(self.operator)
        workorder.button_start()
        workorder.button_start()
        self.assertEqual((len(self._open()), self._open().employee_id), (1, self.env['hr.employee']))
        with self.assertRaises(ValidationError):
            self._open().copy({'date_end': False})
        workorder.button_pending()
        self.assertFalse(self._open())

    def test_sign_in_required(self):
        self.assertEqual(self._work('start', '')['type'], 'success', "not asked for by default")
        self._work('pause', '')
        self.saw.om_operator_required = True
        result = self._work('start', '')
        self.assertTrue(result['sign_in'])
        self.assertFalse(self._open())
        self.assertEqual(self._work('start', self._badge(self.anna))['type'], 'success')

    def test_badge_is_never_a_lot(self):
        production = self._order(self._bom(self.shelf_serial, [(self.wood, 1, 0)], [('Cut', self.saw)]), 1)
        self._ok('start', production.workorder_ids)
        result = self._floor().scan('BADGE-ANNA', 'wo', production.workorder_ids.id, 'finished')
        self.assertEqual(result['operator']['id'], self.anna.id)
        self.assertFalse(production.lot_producing_ids)

    def test_block_and_step_author(self):
        reason = self.env.ref('mrp.block_reason1')
        self._floor(operator=self._badge(self.bob)).block(self.saw.id, reason.id)
        self.assertEqual(self.saw.time_ids.filtered(lambda timer: not timer.date_end).employee_id, self.bob)
        self.assertEqual(self._floor().unblock(self.saw.id)['type'], 'success')
        self.cut.om_step_ids = [fields.Command.create({'name': 'Clean', 'kind': 'tick'})]
        token = self._badge(self.anna)
        self._work('start', token)
        self._work('set_step', token, self.cut.om_step_ids.id, True)
        self.assertEqual(self.cut.om_step_ids.done_employee_id, self.anna)

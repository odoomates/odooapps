from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import ShopFloorCase


@tagged('post_install', '-at_install')
class TestStepsWorkcenter(ShopFloorCase):

    def setUp(self):
        super().setUp()
        self.bom = self._bom(self.shelf, [(self.wood, 1, 0)], [('Cut', self.saw)])
        self.operation = self.bom.operation_ids
        self.operation.write({
            'om_instructions': '<p>Wear gloves</p>',
            'om_step_ids': [
                Command.create({'name': 'Read', 'kind': 'info', 'sequence': 1}),
                Command.create({'name': 'Clean', 'kind': 'tick', 'sequence': 2}),
                Command.create({'name': 'Length', 'kind': 'number', 'unit': 'mm', 'sequence': 3}),
                Command.create({'name': 'Remark', 'kind': 'text', 'is_required': False, 'sequence': 4}),
            ],
        })

    def test_steps(self):
        production = self._order(self.bom, 1)
        workorder = production.workorder_ids
        self.assertEqual(workorder.om_step_ids.mapped('name'), ['Read', 'Clean', 'Length', 'Remark'])
        self.operation.om_step_ids[1].name = 'Changed later'
        self.assertEqual(workorder.om_step_ids[1].name, 'Clean')
        _read, clean, length, remark = workorder.om_step_ids
        self.assertIn('Start', self._error('set_step', workorder, clean.id, True))
        self._ok('start', workorder)
        message = self._error('finish', workorder, False)
        self.assertIn('Clean, Length', message)
        self.assertEqual(workorder.state, 'progress')
        with self.assertRaises(UserError):
            production.button_mark_done()
        self._ok('set_step', workorder, clean.id, True)
        self.assertIn('number', self._error('set_step', workorder, length.id, 'abc'))
        self._ok('set_step', workorder, length.id, '0')
        self.assertTrue(length.is_done, "zero is a value")
        self._ok('set_step', workorder, remark.id, 'fine')
        self.assertEqual((clean.done_uid, remark.value_text), (self.operator, 'fine'))
        self._ok('finish', workorder, False)
        self.assertEqual(production.state, 'done')

    def test_steps_defined_after_confirmation(self):
        self.operation.om_step_ids.unlink()
        workorder = self._order(self.bom, 1).workorder_ids
        self.assertFalse(workorder.om_step_ids)
        self.operation.om_step_ids = [Command.create({'name': 'New', 'kind': 'tick'})]
        self._ok('start', workorder)
        self.assertEqual(workorder.om_step_ids.mapped('name'), ['New'])

    def test_steps_of_backorder_and_bom_copy(self):
        production = self._order(self.bom, 2)
        workorder = production.workorder_ids
        self._ok('start', workorder)
        self._ok('set_qty', workorder, False, 1)
        self._ok('set_step', workorder, workorder.om_step_ids[1].id, True)
        self._ok('set_step', workorder, workorder.om_step_ids[2].id, '3,5')
        self.assertEqual(workorder.om_step_ids[2].value_number, 3.5)
        self._ok('finish', workorder, False, True, ['backorder'])
        backorder = production.production_group_id.production_ids - production
        self.assertEqual(len(backorder.workorder_ids.om_step_ids), 4)
        self.assertFalse(any(backorder.workorder_ids.om_step_ids.mapped('is_done')))
        self.assertEqual(len(self.bom.copy().operation_ids.om_step_ids), 4)

    def test_block(self):
        self.operation.om_step_ids.unlink()
        workorder = self._order(self.bom, 1).workorder_ids
        self._ok('start', workorder)
        self._ok('start', workorder, user=self.operator_2)
        reason = self.env.ref('mrp.block_reason1')
        floor = self._floor()
        self.assertEqual(floor.block(self.saw.id, False)['type'], 'error')
        floor.block(self.saw.id, reason.id, 'The blade broke')
        self.assertEqual(self.saw.working_state, 'blocked')
        self.assertFalse(workorder.time_ids.filtered(lambda t: not t.date_end), "the timers stop")
        data = floor.get_board(self.saw.id)['workcenter']
        self.assertEqual((data['block']['reason'], data['block']['description']), (reason.name, 'The blade broke'))
        self.assertEqual(floor.block(self.saw.id, reason.id)['type'], 'info')
        self.assertEqual(len(self.saw.time_ids.filtered(lambda t: not t.date_end)), 1)
        self.assertIn('blocked', self._error('start', workorder))
        self.assertEqual(floor.unblock(self.saw.id)['type'], 'success')
        self.assertEqual(floor.unblock(self.saw.id)['type'], 'info')
        self._ok('start', workorder)

    def test_notification(self):
        workorder = self._order(self.bom, 1).workorder_ids
        self.env.cr.precommit.run()
        self.env['bus.bus'].sudo().search([]).unlink()
        self._ok('start', workorder)
        self.env.cr.precommit.run()
        messages = self.env['bus.bus'].sudo().search([('message', 'like', 'om_mrp_shop_floor')])
        self.assertEqual(len(messages), 1, "one message for the whole action")
        self.assertIn(str(self.saw.id), messages.message)

    def test_rights(self):
        stranger = new_test_user(self.env, 'sf_stranger', 'base.group_user')
        workorder = self._order(self.bom, 1).workorder_ids
        for method, args in (('get_home', []), ('get_board', [self.saw.id]), ('get_job', ['wo', workorder.id]),
                             ('start', ['wo', workorder.id]), ('unblock', [self.saw.id]), ('scan', ['WC-SAW'])):
            with self.subTest(method), self.assertRaises(AccessError):
                getattr(self._floor(stranger), method)(*args)

    def test_other_company(self):
        company = self.env['res.company'].create({'name': 'Other plant'})
        workorder = self._order(self.bom, 1).workorder_ids
        self.operator.write({'company_ids': [Command.set(company.ids)], 'company_id': company.id})
        self.assertFalse(self._floor().get_board(self.saw.id)['jobs'])
        with self.assertRaises(AccessError):
            self._call('start', workorder)

    def test_print(self):
        workorder = self._order(self.bom, 1).workorder_ids
        self.assertEqual(self._call('print_report', workorder, 'workorder')['type'], 'ir.actions.report')
        self.assertEqual(self._call('print_report', workorder, 'order')['type'], 'ir.actions.report')
        with self.assertRaises(UserError):
            self._call('print_report', workorder, 'labels')
        self._ok('start', workorder)
        for step in workorder.om_step_ids[1:3]:
            self._ok('set_step', workorder, step.id, '1')
        self._ok('finish', workorder, False)
        self.assertEqual(self._call('print_report', workorder, 'labels')['type'], 'ir.actions.report')

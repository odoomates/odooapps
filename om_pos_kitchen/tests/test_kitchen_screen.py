from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged

from .common import KitchenCommon


@tagged('post_install', '-at_install')
class TestKitchenScreen(KitchenCommon):
    """ The screen itself: taps, rights and settings. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cook = new_test_user(
            cls.env, login='om_cook', groups='om_pos_kitchen.group_om_pos_kitchen_user',
            company_id=cls.config.company_id.id, company_ids=[Command.set(cls.config.company_id.ids)])

    def test_double_tap(self):
        """ Two tablets tap the same dish: it goes one stage further, not two. """
        self.new_order((self.burger, 1))
        line = self.line_of(self.burger)
        tap = [[line.id, self.todo.id, self.preparing.id]]
        self.assertEqual(self.kitchen.move_lines(tap)['skipped'], 0)
        self.assertEqual(self.kitchen.move_lines(tap)['skipped'], 1)
        self.assertEqual(line.stage_id, self.preparing)
        other = self.create_screen("Other")
        self.assertEqual(self.kitchen.move_lines([[line.id, self.preparing.id, other.stage_ids[0].id]])['skipped'], 1)
        self.assertFalse(other.move_lines([[line.id, self.preparing.id, other.stage_ids[0].id]])['tickets'])
        self.assertEqual(line.stage_id, self.preparing)

    def test_served_and_back(self):
        self.new_order((self.burger, 1))
        line = self.line_of(self.burger)
        self.assertEqual(self.move(line, self.served)['tickets'], [])
        self.assertEqual([ticket['id'] for ticket in self.kitchen.get_recent()], line.ticket_id.ids)
        self.move(line, self.ready)
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "Ready")])
        self.assertFalse(self.kitchen.get_recent())

    def notified(self, channel_type):
        self.env.cr.precommit.run()
        self.env.cr.execute("SELECT message::json FROM bus_bus ORDER BY id")
        return [row[0]['payload'] for row in self.env.cr.fetchall() if row[0]['type'].endswith(channel_type)]

    def test_ready_message(self):
        order = self.new_order((self.burger, 2), floating_order_name="Anna")
        line = self.line_of(self.burger)
        self.env.cr.postcommit.clear()
        self.move(line, self.ready)
        self.assertEqual(order._om_kitchen_states()[order.id], {'open': 2, 'ready': 2})
        message = self.notified('OM_KITCHEN_STATE')[-1]
        self.assertEqual(message['messages'], [{'label': "Anna", 'screen': "Kitchen", 'dishes': [[2, "Burger"]]}])
        self.move(line, self.served)
        self.move(line, self.ready)
        self.assertEqual(self.notified('OM_KITCHEN_STATE')[-1]['messages'], [], "Brought back: no second message")

    def test_cook_rights(self):
        order = self.new_order((self.burger, 1))
        line = self.line_of(self.burger)
        kitchen = self.kitchen.with_user(self.cook)
        self.assertEqual([screen['id'] for screen in kitchen.get_screens()], self.kitchen.ids)
        self.assertEqual(len(kitchen.get_board()['tickets']), 1)
        kitchen.move_lines([[line.id, self.todo.id, self.preparing.id]])
        kitchen.acknowledge(line.ids)
        kitchen.get_recent()
        kitchen.finish_old()
        self.assertEqual(line.stage_id, self.preparing)
        for model, method, record in (
            ('pos.order', 'read', order), ('pos.config', 'read', self.config),
            ('product.product', 'write', self.burger),
            ('om.pos.kitchen.line', 'write', line), ('om.pos.kitchen.line', 'create', line),
            ('om.pos.kitchen.ticket', 'unlink', line.ticket_id), ('om.pos.kitchen.screen', 'write', self.kitchen),
            ('om.pos.kitchen.stage', 'write', self.todo),
        ):
            with self.subTest(model=model, method=method), self.assertRaises(AccessError):
                self.env[model].with_user(self.cook).browse(record.id).check_access(method)
        with self.assertRaises(AccessError):
            kitchen.action_finish_all()
        with self.assertRaises(AccessError):
            kitchen.read(['access_token'])

    def test_cashier_has_no_kitchen_rights_and_still_sells(self):
        cashier = new_test_user(self.env, login='om_cashier', groups='point_of_sale.group_pos_user',
                                company_id=self.config.company_id.id,
                                company_ids=[Command.set(self.config.company_id.ids)])
        with self.assertRaises(AccessError):
            self.kitchen.with_user(cashier).get_board()
        self.env = self.env(user=cashier)
        order = self.new_order((self.burger, 1))
        self.env = self.env(user=self.env.ref('base.user_admin'))
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "To Do")])
        self.assertTrue(self.config.with_user(cashier).om_kitchen_order_states()[order.id])
        self.env['pos.config'].with_user(cashier)._load_pos_data_read(
            self.config.with_user(cashier), self.config.with_user(cashier))

    def test_other_company(self):
        company = self.env['res.company'].create({'name': "Other restaurant"})
        stranger = new_test_user(self.env, login='om_stranger', groups='om_pos_kitchen.group_om_pos_kitchen_user',
                                 company_id=company.id, company_ids=[Command.set(company.ids)])
        self.new_order((self.burger, 1))
        self.assertFalse(self.env['om.pos.kitchen.screen'].with_user(stranger).get_screens())
        self.assertFalse(self.env['om.pos.kitchen.line'].with_user(stranger).search([]))
        self.assertFalse(self.env['om.pos.kitchen.ticket'].with_user(stranger).search([]))
        for method, args in (('get_board', []), ('get_tickets', [[]]), ('move_lines', [[]]), ('acknowledge', [[]]),
                             ('get_recent', []), ('finish_old', [])):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(self.kitchen.with_user(stranger), method)(*args)
        with self.assertRaises(ValidationError):
            self.env['om.pos.kitchen.screen'].create(
                {'name': "Wrong", 'company_id': company.id, 'config_ids': [Command.set(self.config.ids)]})

    def test_stages(self):
        with self.assertRaises(ValidationError):
            self.kitchen.stage_ids[1:].unlink()
            self.kitchen._check_stage_ids()
        self.new_order((self.burger, 1))
        self.todo.name = "Waiting"
        for change in (
            lambda: self.env['om.pos.kitchen.stage'].create({'screen_id': self.kitchen.id, 'name': "Packed"}),
            self.served.unlink,
            lambda: self.todo.write({'sequence': 99}),
        ):
            with self.assertRaises(UserError):
                change()
        self.kitchen.action_finish_all()
        self.todo.sequence = 99
        self.assertFalse(self.dishes())

    def test_old_cards(self):
        self.new_order((self.burger, 1))
        self.new_order((self.pizza, 1))
        old = self.line_of(self.burger)
        self.env.cr.execute(
            "UPDATE om_pos_kitchen_line SET sent_date = sent_date - interval '20 hour' WHERE id = %s", old.ids)
        self.env.cr.execute(
            "UPDATE om_pos_kitchen_ticket SET create_date = create_date - interval '20 hour' WHERE id = %s",
            old.ticket_id.ids)
        self.env.invalidate_all()
        self.assertEqual(self.kitchen.get_board()['old_tickets'], 1)
        self.kitchen.finish_old()
        self.assertEqual(self.dishes(), [("Pizza", 1, 0, "To Do")])

    def test_copy(self):
        copy = self.kitchen.copy()
        self.assertEqual(copy.stage_ids.mapped('name'), self.kitchen.stage_ids.mapped('name'))
        self.assertNotEqual(copy.access_token, self.kitchen.access_token)

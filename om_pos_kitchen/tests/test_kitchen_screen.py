from datetime import datetime, timedelta

from odoo import fields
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
                             ('get_recent', []), ('finish_old', []), ('get_statistics', []),
                             ('send_tap', [{'uuid': 'x'}])):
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

    def test_tap_sent_again(self):
        """ The answer of a tap was lost with the connection: the tablet sends it again, it counts once. """
        self.new_order((self.burger, 1), (self.pizza, 1))
        burger, pizza = self.line_of(self.burger), self.line_of(self.pizza)
        self.move(pizza, self.ready)
        tap = {'uuid': "lost", 'ago': 5, 'moves': [
            [burger.id, self.todo.id, self.preparing.id], [pizza.id, self.todo.id, self.preparing.id]]}
        kitchen = self.kitchen.with_user(self.cook)
        self.assertEqual(kitchen.send_tap({**tap, 'user_id': self.env.uid}), {'other_user': True})
        self.assertEqual(burger.stage_id, self.todo, "The tap of somebody else waits for him.")
        skipped = kitchen.send_tap(tap)['skipped']
        self.assertEqual(skipped, {str(pizza.id): 'changed'})
        self.assertEqual((burger.stage_id, pizza.stage_id), (self.preparing, self.ready))
        self.move(burger, self.todo)
        self.assertEqual(kitchen.send_tap(tap)['skipped'], skipped, "The cook is told again what was not done.")
        self.assertEqual(burger.stage_id, self.todo, "Another tablet took it back since: it stays there.")

    def test_tap_on_what_changed_meanwhile(self):
        order = self.new_order((self.burger, 3), (self.pizza, 1))
        burger, pizza = self.line_of(self.burger), self.line_of(self.pizza)
        order.lines[0].qty = 2
        self.send(order)
        seen = {'uuid': "seen", 'seen': [[burger.id, 1]], 'highlighted': []}
        for line in order.lines:
            line.qty = 0
        order.lines[0].customer_note = "Nuts"
        self.send(order)
        self.kitchen.send_tap(seen)
        self.assertEqual((burger.cancelled, burger.highlight), (2, True), "Only what the cook saw is acknowledged.")
        moved = self.kitchen.send_tap({'uuid': "moved", 'moves': [[pizza.id, self.todo.id, self.preparing.id]]})
        self.assertEqual(moved['skipped'], {str(pizza.id): 'cancelled'})
        self.assertEqual(pizza.stage_id, self.todo)

    def test_statistics(self):
        """ A quarter past midnight in Brussels is still the day before in UTC. """
        self.env.user.tz = 'Europe/Brussels'
        kitchen = self.kitchen.with_context(tz='Europe/Brussels')
        today = fields.Date.context_today(kitchen)
        yesterday = today - timedelta(days=1)
        midnight = kitchen._day_bounds(today)[0]
        orders = [self.new_order((self.burger, 2), (self.pizza, 1)) for _index in range(3)]
        pizza = self.line_of(self.pizza, orders[0]).sudo()
        served, cancelled, early = (self.line_of(self.burger, order).sudo() for order in orders)
        lines = self.env['om.pos.kitchen.line'].sudo().search([('screen_id', '=', self.kitchen.id)])
        lines.write({'sent_date': midnight - timedelta(minutes=5), 'stage_date': midnight - timedelta(minutes=5)})
        for line, minutes in ((served, 15), (cancelled, 15), (early, 1), (pizza, -3)):
            line.on_hold = line == early
            line._set_stage(self.preparing, midnight - timedelta(minutes=4))
            line._set_stage(self.ready, midnight + timedelta(minutes=minutes))
        cancelled.quantity = 0
        data = kitchen.get_statistics(fields.Date.to_string(today))
        totals = data['totals']
        self.assertEqual((totals['orders'], totals['late_orders'], totals['dishes']), (1, 1, 4))
        self.assertAlmostEqual(totals['dish_average'], 20, msg="Not the one made before its course was fired.")
        self.assertEqual([(row['hour'], row['dishes'], row['late']) for row in data['hours']], [(0, 4, 2)])
        self.assertEqual({row['name']: round(row['average']) for row in data['stages']}, {"To Do": 1, "Preparing": 19})
        self.assertEqual(data['previous']['dishes'], 1)
        self.assertAlmostEqual(kitchen.get_statistics(fields.Date.to_string(yesterday))['totals']['dish_average'], 2)
        report = self.env['om.pos.kitchen.report'].with_context(tz='Europe/Brussels')
        rows = report._read_group([('screen_id', '=', self.kitchen.id)], ['ready_date:day', 'hour'], ['quantity:sum'])
        self.assertEqual(rows, [
            (datetime.combine(yesterday, datetime.min.time()), 23, 1),
            (datetime.combine(today, datetime.min.time()), 0, 4),
        ])

    def test_time_to_ready(self):
        self.new_order((self.burger, 1))
        line = self.line_of(self.burger)
        self.move(line, self.ready)
        self.assertTrue(line.ready_date and line.is_timed)
        ready_date = line.ready_date - timedelta(minutes=2)
        line.sudo().ready_date = ready_date
        self.move(line, self.served)
        self.move(line, self.ready)
        self.assertEqual(line.ready_date, ready_date)
        self.move(line, self.preparing)
        self.assertFalse(line.ready_date, "A mistake, or made again: the time goes on.")
        self.env.user.tz = False
        self.assertEqual(self.kitchen.with_context(tz=False).get_statistics()['totals']['dishes'], 0)
        self.kitchen.action_finish_all()
        self.assertFalse(line.ready_date, "Cleared, not made: no time is invented.")

    def test_keys(self):
        self.kitchen.key_next_stage = '+'
        self.assertEqual(self.kitchen.get_board()['screen']['keys']['next_stage'], '+')
        with self.assertRaises(ValidationError):
            self.kitchen.key_undo = 'ArrowLeft'

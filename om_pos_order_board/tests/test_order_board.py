import json
from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.om_pos_kitchen.tests.common import KitchenCommon


@tagged('post_install', '-at_install')
class TestOrderBoard(HttpCase, KitchenCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.board = cls.env['om.pos.order.board'].create({
            'name': "Pick-up", 'company_id': cls.config.company_id.id, 'config_ids': [Command.set(cls.config.ids)]})

    def numbers(self):
        data = self.board._board_data()
        return [[order['number'] for order in data[state]] for state in ('preparing', 'ready')]

    def record(self, order):
        return self.env['om.pos.board.order'].sudo().search([('order_id', '=', order.id)])

    def test_order_follows_the_kitchen(self):
        order = self.new_order((self.burger,))
        self.pay(order)
        number = order.tracking_number
        self.assertEqual(self.numbers(), [[number], []])
        self.move(self.line_of(self.burger), self.preparing)
        self.assertEqual(self.numbers(), [[number], []])
        self.move(self.line_of(self.burger), self.ready)
        self.assertEqual(self.numbers(), [[], [number]])
        self.assertEqual(self.record(order).calls, 1)
        self.move(self.line_of(self.burger), self.served)
        self.assertEqual(self.numbers(), [[], []])

    def test_ready_when_every_screen_is(self):
        bar = self.create_screen("Bar", category_ids=self.drinks)
        order = self.new_order((self.burger,), (self.cola,))
        self.move(self.line_of(self.burger), self.ready)
        self.assertEqual(self.numbers(), [[order.tracking_number], []])
        self.move(self.line_of(self.cola, screen=bar), bar.stage_ids[2], screen=bar)
        self.assertEqual(self.numbers(), [[], [order.tracking_number]])

    def test_screen_without_ready_stage(self):
        self.ready.is_ready = False
        order = self.new_order((self.burger,))
        self.move(self.line_of(self.burger), self.served)
        self.assertEqual(self.numbers(), [[], [order.tracking_number]], "The counter hands it out.")
        self.board.collect_order(self.record(order).id)
        self.pay(order)
        self.assertEqual(self.numbers(), [[], []], "A payment does not bring it back.")

    def test_collect_and_restore(self):
        order = self.new_order((self.burger,))
        record = self.record(order)
        self.board.collect_order(record.id)
        self.assertEqual(record.state, 'preparing', "Only a ready order is handed out.")
        self.move(self.line_of(self.burger), self.ready)
        self.assertEqual(self.board.get_counter()['ready'][0]['id'], record.id)
        data = self.board.collect_order(record.id)
        self.end_request()
        self.assertFalse(data['ready'])
        self.assertEqual(data['collected'][0]['id'], record.id)
        self.assertFalse(self.dishes(), "It leaves the kitchen screen too.")
        self.board.restore_order(record.id)
        self.end_request()
        self.assertEqual(self.numbers(), [[], [order.tracking_number]])
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "Ready")])
        self.assertEqual(record.calls, 1, "It is not called again.")
        self.board.call_order(record.id)
        self.assertEqual(record.calls, 2)

    def test_forgotten_order_leaves_the_customer_screen(self):
        order = self.new_order((self.burger,))
        self.move(self.line_of(self.burger), self.ready)
        self.record(order).ready_date = fields.Datetime.now() - timedelta(minutes=11)
        self.assertEqual(self.numbers(), [[], []])
        self.assertEqual(len(self.board.get_counter()['ready']), 1, "The counter still has it.")
        self.board.ready_minutes = 0
        self.assertEqual(self.numbers(), [[], [order.tracking_number]])

    def test_cancelled_order_and_later_order(self):
        order = self.new_order((self.burger,))
        order.write({'state': 'cancel'})
        self.end_request()
        self.assertEqual(self.numbers(), [[], []])
        later = self.new_order((self.burger,), preset_time=fields.Datetime.now() + timedelta(hours=5))
        self.assertEqual(self.numbers(), [[], []], "It is for this evening.")
        self.record(later).preset_time = fields.Datetime.now() + timedelta(minutes=30)
        self.assertEqual(self.numbers(), [[later.tracking_number], []])

    def test_kitchen_user_and_other_board(self):
        user = new_test_user(self.env, 'counter', groups='om_pos_kitchen.group_om_pos_kitchen_user',
                             company_id=self.config.company_id.id,
                             company_ids=[Command.set(self.config.company_id.ids)])
        order = self.new_order((self.burger,))
        self.move(self.line_of(self.burger), self.ready)
        other = self.env['om.pos.order.board'].create({'name': "Other", 'company_id': self.config.company_id.id})
        other.with_user(user).collect_order(self.record(order).id)
        self.assertEqual(self.record(order).state, 'ready', "The order is not on that board.")
        self.board.with_user(user).collect_order(self.record(order).id)
        self.assertEqual(self.record(order).state, 'collected')

    def test_public_screen(self):
        partner = self.env['res.partner'].create({'name': "Jane Private"})
        order = self.new_order((self.burger,), partner_id=partner.id, floating_order_name="Jane Private")
        self.move(self.line_of(self.burger), self.ready)
        url = f"/order-board/{self.board.id}/{self.board.access_token}"
        self.assertEqual(self.url_open(url).status_code, 200)
        headers = {'Content-Type': 'application/json'}
        response = self.url_open(f"{url}/data", data=json.dumps({'params': {}}), headers=headers)
        self.assertEqual(response.json()['result']['ready'][0]['number'], order.tracking_number)
        for private in ("Jane", "Burger"):
            self.assertNotIn(private, response.text)
        self.assertEqual(self.url_open(f"/order-board/{self.board.id}/wrong").status_code, 404)
        self.board.action_new_link()
        self.assertEqual(self.url_open(url).status_code, 404)

from unittest.mock import patch
from uuid import uuid4

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import KitchenCommon


@tagged('post_install', '-at_install')
class TestKitchenOrders(KitchenCommon):
    """ What the Point of Sale does to an order, and what the kitchen sees of it: never a lost dish, never two. """

    def test_nothing_without_screen(self):
        self.kitchen.active = False
        data = self.env['pos.config']._load_pos_data_read(self.config, self.config)
        self.assertEqual(data[0]['_om_kitchen_category_ids'], [])
        with patch.object(self.registry['om.pos.kitchen.ticket'], 'create', side_effect=AssertionError):
            self.pay(self.new_order((self.burger, 2)))

    def test_sent_once(self):
        order = self.new_order((self.burger, 2), (self.cola, 1), (self.bag, 1))
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])
        self.sync(order)
        self.sync(order)
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])

    def test_not_sent_not_shown(self):
        order = self.new_order((self.burger, 2), send=False)
        self.assertFalse(self.dishes())
        self.send(order)
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])

    def test_more_then_less(self):
        order = self.new_order((self.burger, 2))
        self.move(self.line_of(self.burger), self.preparing)
        order.lines.qty = 5
        self.send(order)
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "Preparing"), ("Burger", 3, 0, "To Do")])
        self.assertTrue(self.line_of(self.burger)[1].highlight)
        self.assertEqual(len(self.line_of(self.burger).ticket_id), 1)
        order.lines.qty = 1
        self.send(order)
        self.assertEqual(self.dishes(), [("Burger", 1, 1, "Preparing"), ("Burger", 0, 3, "To Do")])
        self.kitchen.acknowledge(self.line_of(self.burger).ids)
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "Preparing")])
        self.sync(order)
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "Preparing")])

    def test_same_dish_twice(self):
        order = self.new_order((self.burger, 1), (self.burger, 1))
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "To Do")] * 2)
        order.lines[0].unlink()
        self.sync(order)
        orphan = order.prep_order_ids.prep_line_ids.filtered(lambda line: not line.pos_order_line_id)
        orphan.cancelled = orphan.quantity
        self.sync(order)
        self.assertCountEqual(self.dishes(), [("Burger", 0, 1, "To Do"), ("Burger", 1, 0, "To Do")])

    def test_after_served_new_card(self):
        order = self.new_order((self.burger, 1))
        self.move(self.line_of(self.burger), self.served)
        self.assertFalse(self.dishes())
        order.lines.qty = 2
        self.send(order)
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "To Do")])
        self.assertEqual(len(self.line_of(self.burger).ticket_id), 2)

    def test_paid_without_sending(self):
        """ A shop has no Order button: the payment sends the order. """
        order = self.pay(self.new_order((self.burger, 2), (self.bag, 1), send=False))
        self.assertEqual(order.state, 'paid')
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])
        order._om_kitchen_touch()
        self.end_request()
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])

    def test_paid_prep_line_comes_later(self):
        order = self.pay(self.new_order((self.burger, 2), send=False))
        self.move(self.line_of(self.burger), self.preparing)
        self.env['pos.prep.order'].create({'pos_order_id': order.id, 'prep_line_ids': [Command.create({
            'product_id': self.burger.id, 'quantity': 2, 'pos_order_line_id': order.lines.id})]})
        order._om_kitchen_touch()
        self.end_request()
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "Preparing")])

    def test_paid_before_ready(self):
        order = self.new_order((self.burger, 2))
        self.move(self.line_of(self.burger), self.preparing)
        order.lines.write({'qty': 3, 'price_subtotal': 30, 'price_subtotal_incl': 30})
        self.pay(order)
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "Preparing"), ("Burger", 1, 0, "To Do")])

    def test_paid_with_less_than_sent(self):
        order = self.new_order((self.burger, 3))
        order.lines.write({'qty': 1, 'price_subtotal': 10, 'price_subtotal_incl': 10})
        self.pay(order)
        self.assertEqual(self.dishes(), [("Burger", 1, 2, "To Do")])

    def test_paid_in_one_request(self):
        """ Paid without connection: everything comes at once when it is back. """
        line = self.line_vals(self.burger, 2)
        line['prep_line_ids'] = []
        prep_uuid = str(uuid4())
        self.sync(
            state='paid', amount_total=20, amount_paid=20, lines=[Command.create(line)],
            payment_ids=[Command.create({'uuid': str(uuid4()), 'amount': 20, 'name': '2026-01-01 10:00:00',
                                         'payment_method_id': self.bank_payment_method.id})],
            prep_order_ids=[Command.create({'uuid': str(uuid4()), 'prep_line_ids': [Command.create(
                {'uuid': prep_uuid, 'product_id': self.burger.id, 'quantity': 2})]})],
            relations_uuid_mapping={'pos.prep.line': {prep_uuid: {'pos_order_line_id': line['uuid']}}})
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "To Do")])

    def test_cancelled_order(self):
        order = self.new_order((self.burger, 2), (self.pizza, 1))
        self.move(self.line_of(self.pizza), self.served)
        order.cancel_order_from_pos()
        self.end_request()
        self.assertEqual(self.dishes(), [("Burger", 0, 2, "To Do"), ("Pizza", 1, 0, "Served")])
        self.kitchen.acknowledge(self.line_of(self.burger).ids)
        self.assertFalse(self.dishes())

    def test_deleted_order(self):
        order = self.new_order((self.burger, 2))
        order.unlink()
        self.end_request()
        self.assertFalse(order.exists())
        self.assertEqual(self.dishes(), [("Burger", 0, 2, "To Do")])

    def test_refund_before_ready(self):
        order = self.pay(self.new_order((self.burger, 3)))
        self.refund(order, order.lines, 2)
        self.assertEqual(self.dishes(), [("Burger", 1, 2, "To Do")])

    def test_refund_after_served(self):
        order = self.new_order((self.burger, 1))
        self.move(self.line_of(self.burger), self.served)
        order.lines.write({'qty': 2, 'price_subtotal': 20, 'price_subtotal_incl': 20})
        self.pay(self.send(order))
        self.refund(order, order.lines, 1)
        # the one that is not made yet is taken away
        self.assertEqual(self.dishes(), [("Burger", 0, 1, "To Do")])

    def test_refund_everything_after_served(self):
        order = self.pay(self.new_order((self.burger, 1)))
        self.move(self.line_of(self.burger), self.served)
        self.refund(order, order.lines, 1)
        self.assertFalse(self.dishes())

    def test_self_order(self):
        order = self.new_order((self.burger, 1), (self.cola, 2), send=False)
        self.env['pos.prep.order'].update_last_order_change(order)
        self.end_request()
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "To Do")])

    def test_categories(self):
        bar = self.create_screen("Bar", category_ids=self.drinks)
        everything = self.create_screen("All")
        order = self.new_order((self.pizza, 1), (self.cola, 2), (self.bag, 1))
        self.assertEqual(self.dishes(), [("Pizza", 1, 0, "To Do")])
        self.assertEqual(self.dishes(bar), [("Cola", 2, 0, "To Do")])
        self.assertCountEqual(self.dishes(everything), [("Pizza", 1, 0, "To Do"), ("Cola", 2, 0, "To Do")])
        self.move(self.line_of(self.cola, screen=bar), bar.stage_ids[1], screen=bar)
        self.assertIn(("Cola", 2, 0, "To Do"), self.dishes(everything))
        self.assertEqual(order._om_kitchen_states()[order.id], {'open': 6, 'ready': 0})

    def test_combo(self):
        menu = self.env['product.product'].create({
            'name': "Menu", 'available_in_pos': True, 'taxes_id': False, 'pos_categ_ids': [Command.set(self.food.ids)]})
        parent = self.line_vals(menu)
        order = self.sync(amount_total=10, lines=[Command.create(parent)])
        order.lines.combo_line_ids = [
            Command.create({**self.line_vals(product), 'order_id': order.id}) for product in (self.burger, self.cola)]
        self.send(order)
        self.assertEqual(self.dishes(), [("Burger", 1, 0, "To Do")])
        self.assertEqual(self.line_of(self.burger).combo, "Menu")

    def test_screen_added_later(self):
        order = self.new_order((self.burger, 1))
        self.env.cr.execute("UPDATE pos_prep_line SET create_date = create_date - interval '1 hour'")
        self.env.invalidate_all()
        late = self.create_screen("Late")
        order.lines.qty = 2
        self.send(order)
        self.assertEqual(self.dishes(late), [("Burger", 1, 0, "To Do")])

    def test_notes_and_header(self):
        order = self.new_order((self.burger, 1))
        order.lines.write({
            'note': '[{"text": "Rare", "colorIndex": 0}, {"text": "No onion"}]', 'customer_note': "Nuts",
        })
        self.sync(order, floating_order_name="Anna", general_customer_note="Birthday")
        ticket = self.kitchen.get_board()['tickets'][0]
        self.assertEqual((ticket['label'], ticket['customer_note']), ("Anna", "Birthday"))
        line = ticket['lines'][0]
        self.assertEqual((line['note'], line['customer_note'], line['highlight']), ("Rare, No onion", "Nuts", True))

    def test_kitchen_error_does_not_stop_the_order(self):
        order = self.new_order((self.burger, 1), send=False)
        with (
            patch.object(self.registry['pos.order'], '_om_kitchen_ticket_vals', side_effect=ValueError("broken")),
            mute_logger('odoo.addons.om_pos_kitchen.models.pos_order'),
        ):
            order = self.pay(order)
        self.assertEqual(order.state, 'paid')
        self.assertFalse(self.dishes())

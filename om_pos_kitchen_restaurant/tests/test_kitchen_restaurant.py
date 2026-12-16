from uuid import uuid4

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.om_pos_kitchen.tests.common import KitchenCommon


@tagged('post_install', '-at_install')
class TestKitchenRestaurant(KitchenCommon):
    """ Tables, split bills and courses: the dishes follow, and nothing starts again. """

    @classmethod
    def set_up_config(cls):
        result = super().set_up_config()
        cls.config.module_pos_restaurant = True
        floor = cls.env['restaurant.floor'].create({'name': "Terrace", 'pos_config_ids': [Command.set(cls.config.ids)]})
        cls.table_5, cls.table_7 = cls.env['restaurant.table'].create([
            {'table_number': number, 'floor_id': floor.id, 'seats': 4} for number in (5, 7)])
        return result

    def labels(self):
        return [ticket['label'] for ticket in self.kitchen.get_board()['tickets']]

    def prep(self, line):
        return line.prep_line_ids[-1:]

    def test_table_moved(self):
        order = self.new_order((self.burger, 2), table_id=self.table_5.id, customer_count=3)
        ticket = self.kitchen.get_board()['tickets'][0]
        self.assertEqual((ticket['label'], ticket['guests'], ticket['floor']), ("Table 5", 3, "Terrace"))
        self.move(self.line_of(self.burger), self.preparing)
        self.sync(order, table_id=self.table_7.id)
        self.assertEqual(self.labels(), ["Table 7"])
        self.assertEqual(self.dishes(), [("Burger", 2, 0, "Preparing")])

    def merge(self, source, target):
        """ What the Point of Sale sends: the lines are made again in the target order, the preparation lines move. """
        new_lines, prep_orders = [], []
        mapping = {}
        for line in source.lines:
            vals = self.line_vals(line.product_id, line.qty)
            new_lines.append(Command.create(vals))
            for prep_line in line.prep_line_ids:
                mapping[prep_line.uuid] = {'pos_order_line_id': vals['uuid']}
        for prep_order in source.prep_order_ids:
            prep_orders.append(Command.update(prep_order.id, {'pos_order_id': target.id}))
        self.sync(target, lines=new_lines, prep_order_ids=prep_orders, table_id=target.table_id.id,
                  relations_uuid_mapping={'pos.prep.line': mapping})

    def test_orders_merged(self):
        source = self.new_order((self.burger, 2), (self.pizza, 1), table_id=self.table_5.id)
        target = self.new_order((self.burger, 1), table_id=self.table_7.id)
        self.move(self.line_of(self.pizza), self.ready)
        self.merge(source, target)
        source.cancel_order_from_pos()
        self.end_request()
        self.assertEqual(self.labels(), ["Table 7"])
        self.assertCountEqual(self.dishes(), [
            ("Burger", 1, 0, "To Do"), ("Burger", 2, 0, "To Do"), ("Pizza", 1, 0, "Ready")])

    def test_orders_merged_source_cancelled_first(self):
        source = self.new_order((self.burger, 2), table_id=self.table_5.id)
        target = self.new_order((self.pizza, 1), table_id=self.table_7.id)
        self.move(self.line_of(self.burger), self.preparing)
        source.cancel_order_from_pos()
        self.end_request()
        self.assertIn(("Burger", 0, 2, "Preparing"), self.dishes())
        self.merge(source, target)
        self.assertCountEqual(self.dishes(), [("Pizza", 1, 0, "To Do"), ("Burger", 2, 0, "Preparing")])
        self.assertEqual(self.labels(), ["Table 7"])

    def split(self, order, quantities, pairs=True):
        """ The split sends the old order first, then the new one. """
        new_lines, prep_lines, prep_pairs, mapping = [], [], [], {}
        for line, qty in quantities.items():
            vals = self.line_vals(line.product_id, qty)
            new_lines.append(Command.create(vals))
            prep_line, uuid = self.prep(line), str(uuid4())
            prep_lines.append(Command.create({'uuid': uuid, 'product_id': line.product_id.id, 'quantity': qty}))
            mapping[uuid] = {'pos_order_line_id': vals['uuid']}
            prep_pairs.append([prep_line.uuid, uuid])
            prep_line.quantity -= qty
            left = line.qty - qty
            if left:
                line.write({'qty': left, 'price_subtotal': 10 * left, 'price_subtotal_incl': 10 * left})
            else:
                line.unlink()
        if pairs:
            self.env = self.env(context={**self.env.context, 'om_kitchen_prep_pairs': prep_pairs})
        self.sync(order)
        between = self.dishes()
        new = self.sync(
            lines=new_lines, amount_total=sum(line[2]['price_subtotal_incl'] for line in new_lines),
            floating_order_name=f"{order.table_id.table_number}B",
            prep_order_ids=[Command.create({'uuid': str(uuid4()), 'prep_line_ids': prep_lines})],
            relations_uuid_mapping={'pos.prep.line': mapping})
        self.env = self.env(context={k: v for k, v in self.env.context.items() if k != 'om_kitchen_prep_pairs'})
        return new, between

    def test_order_split(self):
        order = self.new_order((self.burger, 3), (self.pizza, 1), table_id=self.table_5.id)
        burger, pizza = order.lines
        self.move(self.line_of(self.burger), self.preparing)
        self.move(self.line_of(self.pizza), self.served)
        new, between = self.split(order, {burger: 2, pizza: 1})
        self.assertEqual(between, [("Burger", 1, 0, "Preparing")], "Nothing was cancelled")
        self.assertEqual(self.dishes(order=order), [("Burger", 1, 0, "Preparing")])
        self.assertCountEqual(self.dishes(order=new), [("Burger", 2, 0, "Preparing"), ("Pizza", 1, 0, "Served")])
        self.assertFalse(self.line_of(self.burger, order=new).highlight)
        self.pay(new)
        self.assertCountEqual(self.dishes(order=new), [("Burger", 2, 0, "Preparing"), ("Pizza", 1, 0, "Served")])

    def test_courses(self):
        order = self.sync(table_id=self.table_5.id, lines=[
            Command.create(self.line_vals(self.burger)), Command.create(self.line_vals(self.pizza))], amount_total=20)
        first, second = self.env['restaurant.order.course'].create([
            {'name': f"Course {index}", 'index': index, 'order_id': order.id, 'fired': index == 1} for index in (1, 2)])
        order.lines[0].course_id = second
        order.lines[1].course_id = first
        self.send(order)
        lines = self.kitchen.get_board()['tickets'][0]['lines']
        self.assertEqual([(line['name'], line['course'], line['on_hold']) for line in lines],
                         [("Pizza", "Course 1", False), ("Burger", "Course 2", True)])
        self.env.cr.execute("UPDATE om_pos_kitchen_line SET sent_date = sent_date - interval '1 hour'")
        self.env.invalidate_all()
        pizza_sent = self.line_of(self.pizza).sent_date
        self.sync(order, course_ids=[Command.update(second.id, {'fired': True})])
        burger = self.line_of(self.burger)
        self.assertFalse(burger.on_hold)
        self.assertTrue(burger.highlight)
        self.assertGreater(burger.sent_date, pizza_sent, "The time of a course starts when it is fired")
        self.assertEqual(self.line_of(self.pizza).sent_date, pizza_sent)

    def test_paid_before_last_course(self):
        order = self.sync(
            table_id=self.table_5.id, lines=[Command.create(self.line_vals(self.burger))], amount_total=10)
        order.lines.course_id = self.env['restaurant.order.course'].create({'name': "Course 1", 'order_id': order.id})
        self.send(order)
        self.assertTrue(self.line_of(self.burger).on_hold)
        self.pay(order)
        self.assertFalse(self.line_of(self.burger).on_hold)

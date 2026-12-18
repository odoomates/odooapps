import math
import random
from collections import defaultdict

from odoo.fields import Command
from odoo.tests import tagged

from .common import MpsCommon


@tagged('post_install', '-at_install')
class TestMpsNet(MpsCommon):
    """ Net requirements, against figures worked out by hand or by a second calculation """

    # ------------------------------------------------------------------
    # One product
    # ------------------------------------------------------------------

    def test_nothing_needed_nothing_ordered(self):
        product = self.make_product('Plain', delay=2, stock=5)
        self.plan_products(product)
        node = self.node(product)
        self.assertEqual(node.orders, [])
        self.assertEqual(set(node.projected), {5})

    def test_shortage_by_period(self):
        product = self.make_product('Plain', delay=0, stock=10)
        self.plan_products(product)
        self.make_move(product, 4, 2)
        self.make_move(product, 8, 4)
        self.make_move(product, 5, 6)
        self.make_move(product, 1, 8, source=self.vendors, destination=self.stock)
        self.make_move(product, 3, 9)
        # 10 - 4 = 6, 6 - 8 = -2, then 5 more, then 1 comes in and 3 go out
        self.assertEqual(self.suggestions(product), [(4, 4, 2), (6, 6, 5), (9, 9, 2)])
        self.assertEqual(self.node(product).projected[1:12], [10, 10, 6, 6, 0, 0, 0, 0, 1, 0, 0])

    def test_negative_stock(self):
        product = self.make_product('Negative', delay=0, stock=-7)
        self.plan_products(product)
        node = self.node(product)
        self.assertEqual(node.projected[0], -7)
        self.assertEqual(self.suggestions(product), [(0, 0, 7)])

    def test_past_needs_are_late(self):
        product = self.make_product('Late', stock=2)
        self.make_bom(product, [], produce_delay=3)
        self.plan_products(product)
        self.make_move(product, 10, -4)
        self.make_move(product, 6, 1)
        self.make_move(product, 1, -2, source=self.vendors, destination=self.stock)
        node = self.node(product)
        self.assertEqual(node.projected[0], -7, "2 in stock, 1 overdue receipt, 10 late")
        late, following = node.orders
        self.assertEqual((late['bucket'], late['needed'], late['arrival'], late['quantity']), (0, 0, 3, 7))
        self.assertEqual(
            (following['bucket'], following['needed'], following['arrival'], following['quantity']), (2, 1, 3, 6))
        self.assertEqual(node.projected[1:6], [-7, -13, -13, 0, 0], "shown as short until the orders can arrive")

    def test_safety_stock(self):
        product = self.make_product('Safe', delay=0, stock=10)
        self.plan_products(product, safety_stock=15)
        self.make_move(product, 4, 3)
        self.assertEqual(self.suggestions(product), [(0, 0, 5), (3, 3, 4)])
        self.assertEqual(set(self.node(product).projected[1:]), {15})

    def test_safety_stock_of_the_reordering_rule(self):
        product = self.make_product('Safe', delay=0)
        self.plan_products(product)
        rule = self.env['stock.warehouse.orderpoint'].create({
            'product_id': product.id, 'location_id': self.stock.id, 'company_id': self.company.id, 'trigger': 'manual',
            'product_min_qty': 6, 'product_max_qty': 50})
        self.assertEqual(self.suggestions(product), [(0, 0, 6)])
        rule.unlink()
        self.assertEqual(self.suggestions(product), [])

    def test_automatic_reordering_rule(self):
        """ The plan shows what the rule will order, up to its maximum, and leaves it to the rule. """
        product = self.make_product('Ruled', delay=2)
        self.plan_products(product, safety_stock=99, min_qty=99)
        self.env['stock.warehouse.orderpoint'].create({
            'product_id': product.id, 'location_id': self.stock.id, 'company_id': self.company.id, 'trigger': 'auto',
            'product_min_qty': 0, 'product_max_qty': 20})
        self.company.horizon_days = 5
        self.make_move(product, 10, 12)
        self.assertEqual(self.suggestions(product), [(12, 7, 30)])
        self.assertEqual(self.lines(product), [])

    def test_minimum_and_multiple(self):
        product = self.make_product('Lots', delay=0)
        self.plan_products(product, min_qty=10, multiple_qty=4)
        self.make_move(product, 3, 1)
        self.make_move(product, 10, 2)
        self.make_move(product, 3, 3)
        # at least 10 gives 12: 9 left, 1 missing on the next day gives 12 again: 11 left
        self.assertEqual(self.suggestions(product), [(1, 1, 12), (2, 2, 12)])

    def test_receipt_before_a_new_order_could_arrive(self):
        """ 10 are short until day 4. A new order takes 6 days: it would come too late to help, and be too much. """
        product = self.make_product('Slow', delay=6)
        fast = self.make_product('Fast', delay=1)
        self.plan_products(product, fast)
        for item in (product, fast):
            self.make_move(item, 10, 1)
            self.make_move(item, 10, 4, source=self.vendors, destination=self.stock)
        self.assertEqual(self.suggestions(product), [])
        self.assertEqual(self.suggestions(fast), [(1, 1, 10)])

    def test_shortage_inside_a_period(self):
        """ The week is fine at its end, but not on every day: a warning, not an order. """
        product = self.make_product('Dip', delay=0)
        self.plan_products(product)
        plan = self.compute('month', 2)
        first, last = plan.buckets[2]['first'], plan.buckets[2]['last']
        self.make_move(product, 10, first + 3)
        self.make_move(product, 10, first + 9, source=self.vendors, destination=self.stock)
        self.make_move(product, 4, last)
        node = self.node(product, period='month', count=2)
        self.assertEqual(node.dips, {2: first + 3})
        self.assertEqual([(order['needed'], order['quantity']) for order in node.orders], [(last, 4)])
        self.make_move(product, 4, first + 8, source=self.vendors, destination=self.stock)
        node = self.node(product, period='month', count=2)
        self.assertEqual(node.orders, [])
        self.assertEqual(node.dips, {2: first + 3})

    def test_typed_quantity(self):
        product = self.make_product('Typed', delay=0)
        self.plan_products(product)
        self.make_move(product, 10, 2)
        self.env['om.mps.quantity']._set_quantity(product, self.warehouse, self.date(2), self.date(2), 4)
        self.assertEqual(self.suggestions(product), [(2, 2, 4), (3, 3, 6)])
        self.env['om.mps.quantity']._set_quantity(product, self.warehouse, self.date(2), self.date(2), None)
        self.assertEqual(self.suggestions(product), [(2, 2, 10)])

    # ------------------------------------------------------------------
    # Bills of materials
    # ------------------------------------------------------------------

    def test_lead_times_move_the_need(self):
        """ Table (3 days) of a top (2 days, after 1 day to prepare the order) of boards that come in 4 days. """
        table, top = self.make_product('Table'), self.make_product('Top')
        board = self.make_product('Board', delay=4)
        self.make_bom(table, [(top, 1)], produce_delay=3)
        self.make_bom(top, [(board, 2)], produce_delay=2, days_to_prepare_mo=1)
        self.plan_products(table)
        self.make_move(table, 5, 12)
        self.assertEqual(self.suggestions(table), [(12, 12, 5)])
        self.assertEqual(self.suggestions(top), [(9, 9, 5)])
        self.assertEqual(self.suggestions(board), [(7, 7, 10)])
        self.assertEqual([self.node(product).orders[0]['order_by'] for product in (table, top, board)], [9, 6, 3])

    def test_late_production_needs_components_now(self):
        table = self.make_product('Table')
        board = self.make_product('Board', delay=4)
        self.make_bom(table, [(board, 2)], produce_delay=3)
        self.plan_products(table)
        self.make_move(table, 5, 1)
        self.assertEqual(self.suggestions(table), [(1, 3, 5)])
        self.assertEqual(self.suggestions(board), [(0, 4, 10)])

    def test_shared_component(self):
        """ One screw in three products on two levels: its needs add up before the stock is used, once. """
        table, chair, frame = (self.make_product(name) for name in ('Table', 'Chair', 'Frame'))
        screw = self.make_product('Screw', delay=0, stock=50)
        self.make_bom(table, [(frame, 1), (screw, 8)])
        self.make_bom(chair, [(frame, 2), (screw, 4)])
        self.make_bom(frame, [(screw, 6)])
        self.plan_products(table, chair)
        self.make_move(table, 10, 5)
        self.make_move(chair, 5, 5)
        self.assertEqual(self.suggestions(frame), [(5, 5, 20)])
        self.assertEqual(self.suggestions(screw), [(5, 5, 10 * 8 + 5 * 4 + 20 * 6 - 50)])

    def test_kit_inside_a_bill_of_materials(self):
        table = self.make_product('Table')
        pack = self.make_product('Pack', is_storable=False)
        screw, glue = self.make_product('Screw', delay=0), self.make_product('Glue', delay=0)
        self.make_bom(pack, [(screw, 24), (glue, 1)], type='phantom', product_qty=2)
        bom = self.make_bom(table, [(pack, 3)])
        self.plan_products(table)
        self.make_move(table, 5, 5)
        self.assertEqual(self.suggestions(screw), [(5, 5, 5 * 3 * 12)])
        # half a glue per pack, 1.5 per table
        self.assertEqual(self.suggestions(glue), [(5, 5, 7.5)])
        self.assertEqual(
            {line.product_id: data['qty'] for line, data in bom.explode(table, 5)[1]}, {screw: 180, glue: 7.5})
        self.assertNotIn((pack.id, self.warehouse.id), self.compute().nodes)

    def test_byproduct(self):
        """ Cutting 10 boards gives 20 offcuts, so 10 of the 30 offcuts needed are still missing. """
        board, log = self.make_product('Board'), self.make_product('Log', delay=0)
        offcut = self.make_product('Offcut', delay=0)
        self.make_bom(board, [(log, 1)], produce_delay=1, byproduct_ids=[
            Command.create({'product_id': offcut.id, 'product_qty': 2, 'uom_id': offcut.uom_id.id})])
        self.plan_products(board, offcut)
        self.make_move(board, 10, 5)
        self.make_move(offcut, 30, 6)
        self.assertEqual(self.suggestions(offcut), [(6, 6, 10)])

    def test_byproduct_in_a_circle(self):
        """ Boards give offcuts, and offcuts are also cut from boards: no loop of bills of materials. The offcuts
        are ordered in full, what the planned boards give is left out. """
        board, offcut, log = self.make_product('Board'), self.make_product('Offcut'), self.make_product('Log', delay=0)
        self.make_bom(offcut, [(board, 1)], product_qty=4)
        self.make_bom(board, [(log, 1)], byproduct_ids=[
            Command.create({'product_id': offcut.id, 'product_qty': 1, 'uom_id': offcut.uom_id.id})])
        self.plan_products(board, offcut)
        self.make_move(board, 10, 5)
        self.make_move(offcut, 20, 5)
        plan = self.compute()
        self.assertFalse(plan.loops)
        self.assertTrue(plan.nodes[offcut.id, self.warehouse.id].notes)
        self.assertEqual(self.suggestions(offcut), [(5, 5, 20)])
        self.assertEqual(self.suggestions(board), [(5, 5, 15)])
        self.order(board)
        self.assertEqual(self.suggestions(offcut), [(5, 5, 5)], "the order gives 15 offcuts")

    def test_production_loss(self):
        """ 10% is lost: 100 good ones take 112 (111.1 rounded up), and 50 in production count for 45. """
        table, board = self.make_product('Table'), self.make_product('Board', delay=0)
        self.make_bom(table, [(board, 1)])
        self.plan_products(table, loss_percent=10)
        self.make_move(table, 100, 5)
        self.assertEqual(self.suggestions(table), [(5, 5, 112)])
        self.assertEqual(self.suggestions(board), [(5, 5, 112)])
        self.make_order(table, 50, 3)
        # 100 - 45 = 55, 55 / 0.9 = 61.1
        self.assertEqual(self.suggestions(table), [(5, 5, 62)])

    def test_units_and_rounding(self):
        """ The bill of materials makes 2 dozen with 0.5 dozen of a component counted in units. """
        table, knob = self.make_product('Table'), self.make_product('Knob', delay=0)
        bom = self.make_bom(table, [(knob, 1)], uom_id=self.dozen.id, product_qty=2)
        bom.bom_line_ids.write({'uom_id': self.dozen.id, 'product_qty': 0.5})
        self.plan_products(table)
        self.make_move(table, 30, 5)
        # whole dozens: 36 tables = 1.5 runs of 6 knobs
        self.assertEqual(self.suggestions(table), [(5, 5, 36)])
        self.assertEqual(self.suggestions(knob), [(5, 5, 9)])
        self.assertEqual(self.make_order(table, 36, 5, confirm=False).move_raw_ids.product_qty, 9)

    def test_batch_size(self):
        table, board = self.make_product('Table'), self.make_product('Board', delay=0)
        self.make_bom(table, [(board, 1)], enable_batch_size=True, batch_size=25)
        self.plan_products(table)
        self.make_move(table, 60, 5)
        self.assertEqual(self.suggestions(table), [(5, 5, 75)])
        self.assertEqual(self.suggestions(board), [(5, 5, 75)])

    def test_variants(self):
        """ A component for one variant only """
        attribute = self.env['product.attribute'].create({
            'name': 'Colour', 'value_ids': [Command.create({'name': 'Red'}), Command.create({'name': 'Blue'})]})
        template = self.env['product.template'].create({
            'name': 'Painted', 'is_storable': True, 'attribute_line_ids': [Command.create({
                'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]})
        red, blue = template.product_variant_ids
        paint, wood = self.make_product('Red Paint', delay=0), self.make_product('Wood', delay=0)
        bom = self.make_bom(red, [(paint, 1), (wood, 1)])
        bom.bom_line_ids[0].bom_product_template_attribute_value_ids = red.product_template_attribute_value_ids
        self.plan_products(red, blue)
        self.make_move(red, 3, 5)
        self.make_move(blue, 4, 5)
        self.assertEqual(self.suggestions(paint), [(5, 5, 3)])
        self.assertEqual(self.suggestions(wood), [(5, 5, 7)])

    def test_loop(self):
        """ Two products made from each other. Odoo refuses to save it, so it is forced into the database. """
        table, chair = self.make_product('Table'), self.make_product('Chair')
        wood, lamp = self.make_product('Wood', delay=0), self.make_product('Lamp', delay=0)
        self.make_bom(table, [(chair, 1), (wood, 1)])
        line = self.make_bom(chair, [(wood, 1)]).bom_line_ids
        self.env.flush_all()
        self.env.cr.execute('UPDATE mrp_bom_line SET product_id = %s WHERE id = %s', [table.id, line.id])
        self.env.invalidate_all()
        self.plan_products(table, lamp)
        self.make_move(table, 10, 5)
        self.make_move(lamp, 2, 5)
        plan = self.compute()
        self.assertEqual(len(plan.loops), 1)
        for name in ('Table', 'Chair'):
            self.assertIn(name, plan.loops[0])
        self.assertTrue(plan.nodes[table.id, self.warehouse.id].problem)
        self.assertEqual(self.lines(table, chair), [])
        self.assertEqual(self.suggestions(lamp), [(5, 5, 2)], "the other products are planned")

    def test_kit_loop(self):
        pack, box, screw = (self.make_product(name, delay=0) for name in ('Pack', 'Box', 'Screw'))
        table = self.make_product('Table')
        line = self.make_bom(pack, [(screw, 1)], type='phantom').bom_line_ids
        self.make_bom(box, [(pack, 1)], type='phantom')
        self.make_bom(table, [(box, 1)])
        self.env.flush_all()
        self.env.cr.execute('UPDATE mrp_bom_line SET product_id = %s WHERE id = %s', [box.id, line.id])
        self.env.invalidate_all()
        self.plan_products(table)
        plan = self.compute()
        self.assertEqual(len(plan.loops), 1)

    def test_missing_supply_is_said(self):
        orphan = self.make_product('Orphan')
        self.plan_products(orphan)
        self.make_move(orphan, 5, 2)
        node = self.node(orphan)
        self.assertTrue(node.problem)
        self.assertEqual(node.projected[-1], -5)
        self.assertEqual(self.lines(orphan), [])

    # ------------------------------------------------------------------
    # Make to order
    # ------------------------------------------------------------------

    def test_make_to_order_component(self):
        """ Odoo orders it with its parent, whatever is in stock: not suggested a second time. """
        mto = self.env.ref('stock.route_warehouse0_mto')
        mto.active = True
        table, board = self.make_product('Table'), self.make_product('Board', delay=0)
        top = self.make_product('Top', stock=3)
        self.make_bom(table, [(top, 1)], produce_delay=2)
        self.make_bom(top, [(board, 1)], produce_delay=1)
        top.route_ids = mto
        self.plan_products(table)
        self.make_move(table, 10, 6)
        self.make_move(top, 5, 4)
        orders = [(order['needed'], order['quantity'], order['with_parent']) for order in self.node(top).orders]
        # 10 for the tables with their order, and 2 for what leaves by itself: 3 are in stock
        self.assertEqual(orders, [(4, 10, True), (4, 2, False)])
        self.assertEqual(self.suggestions(board), [(3, 3, 12)])
        self.order(table, top)
        self.assertEqual(self.node(top).orders, [])
        self.assertEqual(self.node(table).orders, [])
        self.assertEqual(
            sorted(self.env['mrp.production'].search([('product_id', '=', top.id)]).mapped('product_qty')), [2, 10])
        self.assertEqual(self.suggestions(board), [(3, 3, 12)])

    # ------------------------------------------------------------------
    # Warehouses and companies
    # ------------------------------------------------------------------

    def test_resupply_from_another_warehouse(self):
        shop = self.env['stock.warehouse'].create({
            'name': 'Shop', 'code': 'SHOP', 'company_id': self.company.id,
            'resupply_wh_ids': [Command.set(self.warehouse.ids)]})
        product = self.make_product('Lamp', delay=4, stock=2)
        route = shop.resupply_route_ids
        route.rule_ids.filtered(lambda rule: rule.location_dest_id == shop.lot_stock_id).delay = 3
        product.route_ids += route
        self.plan_products(product, warehouse=shop)
        self.make_move(product, 10, 9, source=shop.lot_stock_id)
        self.assertEqual(self.suggestions(product, shop), [(9, 9, 10)])
        self.assertEqual(self.suggestions(product), [(6, 6, 8)])
        before = self.node(product).projected
        result = self.order(product, warehouse=shop)
        self.assertEqual((len(result['created']), result['failed']), (1, []))
        self.assertEqual(self.suggestions(product, shop), [])
        self.assertEqual(self.suggestions(product), [(6, 6, 8)])
        self.assertEqual(self.node(product).projected, before)

    def test_warehouses_do_not_mix(self):
        other = self.env['stock.warehouse'].create({'name': 'Other', 'code': 'OTH', 'company_id': self.company.id})
        product = self.make_product('Lamp', delay=0, stock=5)
        self.env['stock.quant']._update_available_quantity(product, other.lot_stock_id, 100)
        self.plan_products(product)
        self.make_move(product, 8, 3)
        self.make_move(product, 50, 3, source=other.lot_stock_id)
        self.assertEqual(self.suggestions(product), [(3, 3, 3)])

    def test_companies_do_not_mix(self):
        """ The bill of materials of another company is not used, nor its stock. """
        other = self.env['res.company'].create({'name': 'Other Company'})
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', other.id)])
        table, board = self.make_product('Table'), self.make_product('Board', delay=0)
        steel = self.make_product('Steel', delay=0)
        self.make_bom(table, [(steel, 1)], company_id=other.id, sequence=-5)
        self.make_bom(table, [(board, 1)])
        self.env['stock.quant'].with_company(other)._update_available_quantity(table, warehouse.lot_stock_id, 100)
        self.plan_products(table)
        self.make_move(table, 10, 3)
        self.assertEqual(self.suggestions(table), [(3, 3, 10)])
        self.assertEqual(self.suggestions(board), [(3, 3, 10)])
        self.assertNotIn((steel.id, self.warehouse.id), self.compute().nodes)

    # ------------------------------------------------------------------
    # Second calculation
    # ------------------------------------------------------------------

    def test_against_a_second_calculation(self):
        """ Random products on 4 levels, planned by the code below, written without the code of the plan. """
        rnd = random.Random(20)
        days = 25
        levels = [[self.make_product(
            f'L{level}-{index}', stock=rnd.choice((0, 0, 5, 30, -4)), delay=rnd.randint(0, 3) if level == 3 else None,
        ) for index in range(4)] for level in range(4)]
        delay, structure, multiple = {}, defaultdict(dict), {}
        for level in range(3):
            for product in levels[level]:
                below = [component for rest in levels[level + 1:] for component in rest]
                for component in rnd.sample(below, 3):
                    structure[product][component] = rnd.choice((1, 2, 5, 0.5, 1.25))
                delay[product] = rnd.randint(0, 2)
                self.make_bom(product, structure[product].items(), produce_delay=delay[product])
                multiple[product] = 1
        for product in levels[3]:
            delay[product] = product.route_ids.rule_ids.delay
            multiple[product] = rnd.choice((0, 10, 12))
            self.plan_products(product, multiple_qty=multiple[product])
        self.plan_products(*levels[0], *levels[1], *levels[2])
        demand = {product: [0.0] * days for level in levels for product in level}
        for _index in range(25):
            product, day, quantity = rnd.choice(levels[rnd.choice((0, 0, 1))]), rnd.randrange(days), rnd.randint(1, 40)
            self.make_move(product, quantity, day)
            demand[product][day] += quantity

        expected = {}
        for product in [product for level in levels for product in level]:
            balance = product.with_context(location=self.stock.id).qty_available
            expected[product] = []
            # what is missing in the late column: a negative stock
            needs = [(0, 0.0), *enumerate(demand[product])]
            for day, need in needs:
                balance -= need
                if balance < -1e-6:
                    quantity = -balance
                    if multiple[product]:
                        quantity = math.ceil(round(quantity / multiple[product], 6)) * multiple[product]
                    balance += quantity
                    arrival = max(day, delay[product])
                    expected[product].append((day, arrival, round(quantity, 2)))
                    for component, per_unit in structure[product].items():
                        if arrival - delay[product] < days:
                            demand[component][arrival - delay[product]] += quantity * per_unit
        plan = self.compute(count=days)
        compared = 0
        for product, orders in expected.items():
            node = plan.nodes[product.id, self.warehouse.id]
            found = [(order['needed'], order['arrival'], round(order['quantity'], 2)) for order in node.orders]
            self.assertEqual(found, orders, product.name)
            compared += len(orders)
        self.assertGreater(compared, 60)

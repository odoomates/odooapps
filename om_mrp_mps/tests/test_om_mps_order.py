from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import MpsCommon


@tagged('post_install', '-at_install')
class TestMpsOrder(MpsCommon):
    """ Orders made from the plan """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table, cls.top = cls.make_product('Table'), cls.make_product('Top')
        cls.board = cls.make_product('Board', delay=4)
        cls.make_bom(cls.table, [(cls.top, 1), (cls.board, 2)], produce_delay=2)
        cls.make_bom(cls.top, [(cls.board, 1)], produce_delay=1)
        cls.plan_products(cls.table)
        cls.products = cls.table | cls.top | cls.board

    def count_documents(self):
        return tuple(self.env[model].search_count([('product_id', 'in', self.products.ids)])
                     for model in ('mrp.production', 'stock.move', 'om.mps.order'))

    def snapshot(self, **options):
        """ What the planner sees of the products, apart from what is ordered or not yet. """
        plan = self.compute(**options)
        return {key: (node.projected, sorted((day, quantity) for day, quantity in self.needs(node).items() if quantity))
                for key, node in plan.nodes.items()}

    def needs(self, node):
        needs = dict(node.component_out)
        for day, quantity, *_rest in node.planned_out:
            needs[day] = needs.get(day, 0) + quantity
        return needs

    def test_the_orders_are_what_was_planned(self):
        self.make_move(self.table, 10, 12)
        self.make_move(self.table, 5, 15)
        self.make_move(self.table, 3, 0)
        before = self.snapshot()
        result = self.order()
        self.assertEqual(result['failed'], [])
        # tables and tops for today, day 12 and day 15, boards for each of their productions
        self.assertEqual(len(result['created']), 3 + 3 + 6 - 1, "both productions for today start today")
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.snapshot(), before, "needs and stock do not move when the plan becomes orders")
        tables = self.env['mrp.production'].search([('product_id', '=', self.table.id)]).sorted('date_start')
        self.assertEqual(
            [((order.date_start.date() - self.today).days, (order.date_deadline.date() - self.today).days,
              order.product_qty, order.state) for order in tables],
            [(0, 0, 3, 'confirmed'), (10, 12, 10, 'confirmed'), (13, 15, 5, 'confirmed')])

    def test_ordering_some_lines(self):
        """ The tables first, then the rest: the second time, the needs of the real orders are the same. """
        self.make_move(self.table, 10, 12)
        before = self.snapshot()
        self.order(self.table)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.suggestions(self.table), [])
        self.assertEqual(self.suggestions(self.top), [(10, 10, 10)])
        self.order(self.top, self.board)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.lines(), [])

    def test_nothing_is_made_before_the_confirmation(self):
        self.make_move(self.table, 10, 12)
        before = self.count_documents()
        Plan = self.env['om.mps.plan'].with_user(self.manager)
        Plan.get_plan(self.warehouse.id)
        Plan.set_forecast(self.warehouse.id, self.table.id, self.today_key(13), 40, 'day')
        Plan.set_quantity(self.warehouse.id, self.table.id, self.today_key(13), 60, 'day')
        Plan.get_details(self.warehouse.id, self.board.id, self.today_key(10), 'day')
        self.env.flush_all()
        self.assertEqual(self.count_documents(), before)

    def test_confirming_twice(self):
        self.make_move(self.table, 10, 12)
        lines = self.lines()
        Plan = self.env['om.mps.plan'].with_user(self.manager)
        self.assertFalse(Plan.create_orders(self.warehouse.id, lines, 'day')['changed'])
        documents = self.count_documents()
        self.assertTrue(Plan.create_orders(self.warehouse.id, lines, 'day')['changed'])
        self.assertEqual(self.count_documents(), documents)

    def test_quantities_changed_meanwhile(self):
        """ One line of the list is not up to date: nothing is ordered, not even the others. """
        self.make_move(self.table, 10, 12)
        lines = self.lines()
        self.make_move(self.table, 1, 12)
        documents = self.count_documents()
        self.assertTrue(
            self.env['om.mps.plan'].with_user(self.manager).create_orders(self.warehouse.id, lines, 'day')['changed'])
        self.assertEqual(self.count_documents(), documents)

    def test_draft_manufacturing_orders_count(self):
        self.make_move(self.table, 10, 12)
        self.make_order(self.table, 4, 10, confirm=False)
        self.assertEqual(self.suggestions(self.table), [(12, 12, 6)])
        self.assertEqual(self.suggestions(self.top), [(10, 10, 10)], "the draft order needs 4 tops")

    def test_order_by_order_when_not_confirmed_automatically(self):
        self.warehouse.manu_type_id.auto_confirm_production = False
        self.make_move(self.table, 10, 12)
        before = self.snapshot()
        self.order()
        self.assertEqual(self.env['mrp.production'].search([('product_id', '=', self.table.id)]).state, 'draft')
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.snapshot(), before)

    def test_late_production_is_not_ordered_again(self):
        """ The order ends days after the need, even after the day a new order would: still only one order. """
        self.make_move(self.table, 10, 3)
        self.order(self.table)
        order = self.env['mrp.production'].search([('product_id', '=', self.table.id)])
        order.move_finished_ids.date = self.noon(9)
        self.assertEqual(self.suggestions(self.table), [])
        self.assertEqual(self.node(self.table).projected[4:12], [-10] * 6 + [0] * 2)
        order.action_cancel()
        self.assertEqual(self.suggestions(self.table), [(3, 3, 10)], "cancelled: needed again")

    def test_backorder_keeps_the_need(self):
        self.make_move(self.table, 10, 3)
        self.order(self.table)
        order = self.env['mrp.production'].search([('product_id', '=', self.table.id)])
        order._split_productions({order: [4, 6]})
        orders = self.env['mrp.production'].search([('product_id', '=', self.table.id)])
        self.assertEqual(len(orders), 2)
        orders.move_finished_ids.date = self.noon(9)
        self.assertEqual(self.suggestions(self.table), [])

    def test_reordering_rule_makes_its_own_orders(self):
        """ The rule orders tops when the tables are confirmed. The plan shows them, but leaves them to the rule. """
        self.env['stock.warehouse.orderpoint'].create({
            'product_id': self.top.id, 'location_id': self.stock.id, 'company_id': self.company.id, 'trigger': 'auto'})
        self.company.horizon_days = 30
        self.make_move(self.table, 10, 12)
        self.assertEqual(self.suggestions(self.top), [(10, 1, 10)])
        self.assertEqual(self.lines(self.top), [])
        # the rule looks 30 days ahead and orders at once, so its production needs boards today
        self.assertEqual(self.suggestions(self.board), [(0, 4, 10), (10, 10, 20)])
        self.order()
        tops = self.env['mrp.production'].search([('product_id', '=', self.top.id)])
        self.assertEqual(sum(tops.mapped('product_qty')), 10)
        self.assertEqual(self.suggestions(self.top), [])
        self.env['stock.rule'].run_scheduler(company_id=self.company.id)
        self.assertEqual(self.env['mrp.production'].search([('product_id', '=', self.top.id)]), tops)
        self.assertEqual(self.lines(), [])

    def test_typed_quantity_is_ordered_once(self):
        self.make_move(self.table, 10, 2)
        Plan = self.env['om.mps.plan'].with_user(self.manager)
        Plan.set_quantity(self.warehouse.id, self.table.id, self.today_key(2), 4, 'day')
        self.assertEqual(self.suggestions(self.table), [(2, 2, 4), (3, 3, 6)])
        [first, _second] = self.lines(self.table)
        Plan.create_orders(self.warehouse.id, [first], 'day')
        self.assertEqual(
            self.lines(self.table), [{'product_id': self.table.id, 'key': self.today_key(3), 'quantity': 6}])
        # more than needed: the typed quantity is gone with its order
        Plan.set_quantity(self.warehouse.id, self.table.id, self.today_key(5), 8, 'day')
        Plan.create_orders(
            self.warehouse.id, [line for line in self.lines(self.table) if line['key'] == self.today_key(5)], 'day')
        self.assertFalse(self.env['om.mps.quantity'].search([('date', '=', self.date(5))]))
        self.assertEqual(self.suggestions(self.table), [(2, 2, 0), (3, 3, 6)])

    def test_one_failure_does_not_stop_the_others(self):
        self.make_move(self.table, 10, 12)
        Production = self.env.registry['mrp.production']
        create = Production.create

        def refuse_tops(productions, vals_list):
            if any(vals['product_id'] == self.top.id for vals in vals_list):
                raise UserError(self.env._("No tops today"))
            return create(productions, vals_list)

        with patch.object(Production, 'create', refuse_tops):
            result = self.order()
        self.assertEqual([failure['reason'] for failure in result['failed']], ["No tops today"])
        self.assertTrue(result['created'])
        self.assertEqual(self.env['om.mps.order'].search([('product_id', '=', self.top.id)]), self.env['om.mps.order'])
        self.assertEqual(self.suggestions(self.top), [(10, 10, 10)])

    def test_batches(self):
        self.table.bom_ids.write({'enable_batch_size': True, 'batch_size': 4})
        self.make_move(self.table, 10, 12)
        before = self.snapshot()
        self.order(self.table)
        self.assertEqual(
            self.env['mrp.production'].search([('product_id', '=', self.table.id)]).mapped('product_qty'), [4, 4, 4])
        self.assertEqual(self.snapshot(), before)

    def test_loss_after_the_order(self):
        self.env['om.mps.item'].search([('product_id', '=', self.table.id)]).loss_percent = 20
        self.make_move(self.table, 10, 12)
        before = self.snapshot()
        self.order()
        self.assertEqual(self.env['mrp.production'].search([('product_id', '=', self.table.id)]).product_qty, 13)
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.snapshot(), before)

    def test_several_steps(self):
        """ Components picked first, products stored after: the same figures. """
        self.make_move(self.table, 10, 12)
        self.warehouse.manufacture_steps = 'pbm_sam'
        self.env.invalidate_all()
        self.assertEqual(self.suggestions(self.top), [(10, 10, 10)])
        before = self.snapshot()
        self.order()
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.snapshot(), before)

    def test_rights(self):
        self.make_move(self.table, 10, 12)
        Plan = self.env['om.mps.plan'].with_user(self.worker)
        data = Plan.get_plan(self.warehouse.id, 'day')
        self.assertFalse(data['can_edit'])
        self.assertEqual(len(data['rows']), 3)
        self.assertTrue(Plan.get_details(self.warehouse.id, self.board.id, self.today_key(10), 'day')['demand'])
        lines = self.lines()
        for method, args in (
            ('create_orders', (lines, 'day')), ('set_forecast', (self.table.id, self.today_key(5), 5)),
            ('set_quantity', (self.table.id, self.today_key(5), 5)), ('add_products', (self.board.ids,)),
        ):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(Plan, method)(self.warehouse.id, *args)
        user = self.env['res.users'].create({
            'name': 'Nobody', 'login': 'mps_nobody', 'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set(self.env.ref('base.group_user').ids)]})
        with self.assertRaises(AccessError):
            self.env['om.mps.plan'].with_user(user).get_plan(self.warehouse.id)

    def test_warehouse_of_another_company(self):
        other = self.env['res.company'].create({'name': 'Other Company'})
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', other.id)])
        Plan = self.env['om.mps.plan'].with_user(self.manager)
        with self.assertRaises(UserError):
            Plan.create_orders(warehouse.id, [])
        with self.assertRaises(UserError):
            Plan.set_forecast(warehouse.id, self.table.id, self.today_key(5), 5, 'day')
        self.assertNotIn(warehouse.id, [record['id'] for record in Plan.get_plan()['warehouses']])

    def test_where_a_number_comes_from(self):
        self.make_move(self.table, 10, 12)
        self.make_order(self.table, 4, 10)
        Plan = self.env['om.mps.plan'].with_user(self.worker)
        details = Plan.get_details(self.warehouse.id, self.top.id, self.today_key(10), 'day')
        self.assertEqual(sorted(line['quantity'] for line in details['demand']), [4, 6])
        [order] = [line for line in details['demand'] if line['model']]
        self.assertEqual(order['model'], 'mrp.production')
        details = Plan.get_details(self.warehouse.id, self.table.id, self.today_key(12), 'day')
        self.assertEqual([line['quantity'] for line in details['supply']], [4])

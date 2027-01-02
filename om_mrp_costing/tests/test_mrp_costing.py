from datetime import timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_mrp_costing import _keep_plans_of_running_orders

CAUSES = ('price_var', 'qty_var', 'time_var', 'rate_var', 'extra_var', 'byproduct_var')


@tagged('post_install', '-at_install')
class TestMrpCosting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = 'UTC'
        cls.company = cls.env['res.company'].create({
            'name': 'Costing Company', 'currency_id': cls.env.ref('base.USD').id})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context={**cls.env.context, 'lang': 'en_US', 'allowed_company_ids': cls.company.ids})
        cls.categories = {method: cls.env['product.category'].create({
            'name': 'Costing %s' % method, 'property_cost_method': method,
        }) for method in ('standard', 'average', 'fifo')}
        cls.steel = cls._product('Steel', 10.0)
        cls.paint = cls._product('Paint', 5.0, 'average')
        cls.screw = cls._product('Screw', 2.0, 'fifo')
        cls.spare = cls._product('Spare', 7.0)
        cls.chips = cls._product('Chips', 1.0, 'average')
        for product in (cls.steel, cls.paint, cls.screw, cls.spare):
            cls._receive(product, 1000, product.standard_price)
        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Press', 'costs_hour': 60.0, 'time_start': 10, 'time_stop': 5, 'company_id': cls.company.id})

    @classmethod
    def _product(cls, name, price=0.0, method='standard', **values):
        return cls.env['product.product'].create({
            'name': name, 'is_storable': True, 'categ_id': cls.categories[method].id, 'standard_price': price,
            **values})

    @classmethod
    def _receive(cls, product, quantity, price, lot=None):
        warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        move = cls.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': quantity, 'uom_id': product.uom_id.id,
            'location_id': cls.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': warehouse.lot_stock_id.id, 'price_unit': price, 'company_id': cls.env.company.id})
        move._action_confirm()
        move.quantity = quantity
        if lot:
            move.move_line_ids.lot_id = lot
        move.picked = True
        move._action_done()
        if product.cost_method != 'standard':
            move.value_manual = price * quantity
        return move

    def _bom(self, product, components, **values):
        return self.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id, 'product_qty': 1, 'company_id': self.env.company.id,
            'bom_line_ids': [Command.create({'product_id': component.id, 'product_qty': quantity})
                             for component, quantity in components], **values})

    def _order(self, product, quantity, bom, confirm=True, **values):
        order = self.env['mrp.production'].create({
            'product_id': product.id, 'product_qty': quantity, 'bom_id': bom.id, **values})
        if confirm:
            order.action_confirm()
        return order

    def _produce(self, order, quantity=None, used=None, backorder=False):
        """Make ``quantity`` of the order, with the components of ``used`` ({product: quantity})."""
        order.qty_producing = quantity or order.product_qty
        order._set_qty_producing()
        for product, used_quantity in (used or {}).items():
            move = order.move_raw_ids.filtered(lambda m, product=product: m.product_id == product)
            if move:
                move.quantity = used_quantity
                move.picked = bool(used_quantity)
            else:
                order.move_raw_ids = [Command.create({
                    'product_id': product.id, 'product_uom_qty': used_quantity, 'quantity': used_quantity,
                    'uom_id': product.uom_id.id})]
        context = {'skip_consumption': True, 'skip_backorder': True}
        if backorder:
            context['mo_ids_to_backorder'] = order.ids
        order.with_context(**context).button_mark_done()
        self.assertEqual(order.state, 'done')
        self.env.flush_all()
        return order.production_group_id.production_ids - order

    def _cost(self, order):
        cost = self.env['om.mrp.cost.report']._om_order_costs(order)[0]
        # whatever happened, the causes explain the whole variance
        self.assertAlmostEqual(sum(cost[key] for key in CAUSES), cost['variance'], 6)
        self.assertAlmostEqual(cost['actual_cost'] - cost['planned_cost'], cost['variance'], 6)
        return cost

    def _line(self, cost, product):
        return next(line for line in cost['components'] if line['component_id'] == product.id)

    def _full_bom(self, product):
        return self._bom(
            product, [(self.steel, 2), (self.paint, 1), (self.screw, 4)], extra_cost=1.5,
            byproduct_ids=[Command.create({'product_id': self.chips.id, 'product_qty': 1, 'cost_share': 10})],
            operation_ids=[Command.create({'name': 'Pressing', 'workcenter_id': self.workcenter.id,
                                           'time_cycle_manual': 3})])

    # ------------------------------------------------------------------
    # The split of the variance
    # ------------------------------------------------------------------

    def test_price_and_quantity(self):
        """Steel 2 x 10 planned per unit; 23 used at 12 for 10 units."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        self.steel.standard_price = 12.0
        self._produce(order, used={self.steel: 23})
        line = self._line(self._cost(order), self.steel)
        self.assertAlmostEqual(line['planned_cost'], 200.0)  # 20 x 10
        self.assertAlmostEqual(line['actual_cost'], 276.0)  # 23 x 12
        self.assertAlmostEqual(line['price_var'], 46.0)  # 2 x 23
        self.assertAlmostEqual(line['qty_var'], 30.0)  # 3 x 10

    def test_all_causes_by_hand(self):
        """Every part of the cost, against figures worked out by hand."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._full_bom(table))
        # 10 cycles of 3 minutes, 15 of setup and cleanup
        self.assertEqual(order.workorder_ids.duration_expected, 45)
        order.workorder_ids.duration = 90
        self.workcenter.costs_hour = 80.0
        self._produce(order, used={self.steel: 21, self.paint: 8})
        cost = self._cost(order)
        self.assertAlmostEqual(cost['material_planned'], 330.0)  # 200 + 50 + 80
        self.assertAlmostEqual(cost['material_actual'], 330.0)  # 210 + 40 + 80
        self.assertAlmostEqual(cost['time_planned'], 45.0)  # 0.75 h x 60
        self.assertAlmostEqual(cost['time_actual'], 120.0)  # 1.5 h x 80
        self.assertAlmostEqual(cost['time_var'], 45.0)  # 0.75 h x 60
        self.assertAlmostEqual(cost['rate_var'], 30.0)  # 20 x 1.5 h
        self.assertAlmostEqual(cost['extra_actual'], 15.0)
        self.assertAlmostEqual(cost['planned_cost'], 351.0)  # 390 less 10 %
        self.assertAlmostEqual(cost['actual_cost'], 418.5)  # 465 less 10 %
        self.assertAlmostEqual(cost['byproduct_var'], -7.5)  # 39 planned, 46.5 taken
        self.assertAlmostEqual(cost['byproducts'][0]['actual_cost'], 46.5)
        self.assertAlmostEqual(cost['byproducts'][0]['stock_value'], 46.5)

    def test_component_added_or_not_used(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 5, self._bom(table, [(self.steel, 2), (self.paint, 1)]))
        self._produce(order, used={self.paint: 0, self.spare: 3})
        cost = self._cost(order)
        self.assertAlmostEqual(self._line(cost, self.paint)['qty_var'], -25.0)
        spare = self._line(cost, self.spare)
        self.assertFalse(spare['planned'])
        self.assertAlmostEqual(spare['planned_cost'], 0.0)
        self.assertAlmostEqual(spare['qty_var'], 21.0)
        self.assertAlmostEqual(spare['price_var'], 0.0)
        self.assertAlmostEqual(cost['variance'], -4.0)

    def test_units_of_measure(self):
        """A dozen of tables, each with half a dozen of screws, consumed in dozens."""
        dozen = self.env.ref('uom.product_uom_dozen')
        table = self._product('Table', 0.0, 'average')
        bom = self._bom(table, [])
        bom.write({'uom_id': dozen.id, 'bom_line_ids': [Command.create({
            'product_id': self.screw.id, 'product_qty': 6, 'uom_id': dozen.id})]})
        order = self._order(table, 2, bom, uom_id=dozen.id)
        self._produce(order, used={self.screw: 13})
        cost = self._cost(order)
        self.assertAlmostEqual(cost['produced'], 24.0)
        line = self._line(cost, self.screw)
        self.assertAlmostEqual(line['planned_qty'], 144.0)
        self.assertAlmostEqual(line['actual_qty'], 156.0)
        self.assertAlmostEqual(line['qty_var'], 24.0)
        self.assertAlmostEqual(line['actual_cost'], 312.0)

    def test_components_with_lots(self):
        resin = self._product('Resin', 0.0, 'fifo', tracking='lot', lot_valuated=True)
        lots = [self.env['stock.lot'].create({'name': name, 'product_id': resin.id}) for name in ('CHEAP', 'DEAR')]
        self._receive(resin, 100, 4.0, lots[0])
        self._receive(resin, 100, 6.0, lots[1])
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(resin, 1)]))
        self._produce(order)
        order.move_raw_ids.move_line_ids.lot_id = lots[1]
        self.env.flush_all()
        line = self._line(self._cost(order), resin)
        self.assertAlmostEqual(line['planned_cost'], 50.0)  # the average of the two lots
        self.assertAlmostEqual(line['actual_cost'], 60.0)
        self.assertAlmostEqual(line['price_var'], 10.0)

    # ------------------------------------------------------------------
    # The plan
    # ------------------------------------------------------------------

    def test_plan_survives_later_changes(self):
        """Prices, rate, bill of materials and demand changed after the confirmation do not touch the plan."""
        table = self._product('Table', 0.0, 'average')
        bom = self._full_bom(table)
        order = self._order(table, 10, bom)
        before = order.read(['product_qty', 'extra_cost', 'duration_expected', 'state'])
        self._produce(order)
        planned = self._cost(order)['planned_cost']
        self.assertAlmostEqual(planned, 351.0)
        self.steel.standard_price = 99.0
        self.workcenter.write({'costs_hour': 500.0, 'time_start': 60})
        bom.bom_line_ids[0].product_qty = 50
        bom.operation_ids.time_cycle_manual = 100
        bom.byproduct_ids.cost_share = 50
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertAlmostEqual(self._cost(order)['planned_cost'], planned)
        self.assertEqual(before[0]['product_qty'], order.product_qty)

    def test_demand_changed_on_the_order(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        order.move_raw_ids.product_uom_qty = 30
        self._produce(order)
        self.assertAlmostEqual(self._line(self._cost(order), self.steel)['qty_var'], 100.0)

    def test_set_back_to_draft(self):
        """An order confirmed again is planned again."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        order.action_cancel()
        order.action_reset_to_draft()
        self.steel.standard_price = 11.0
        order.action_confirm()
        plan = self.env['om.mrp.cost.plan'].search([('production_id', '=', order.id)])
        self.assertEqual(len(plan), 1)
        self.assertAlmostEqual(plan.line_ids.unit_cost, 11.0)

    def test_less_produced(self):
        """7 of 10 made without backorder: the plan is for 7, the setup of the operation counts once."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._full_bom(table))
        order.workorder_ids.duration = 36
        self._produce(order, 7)
        cost = self._cost(order)
        self.assertAlmostEqual(cost['produced'], 7.0)
        self.assertAlmostEqual(cost['time_planned'], 36.0)  # 15 + 7 x 3 minutes, 1 a minute
        self.assertAlmostEqual(cost['variance'], 0.0)

    def test_backorder(self):
        """The backorder keeps the prices of the order it comes from."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        self.steel.standard_price = 12.0
        backorder = self._produce(order, 6, backorder=True)
        self.assertEqual(len(backorder), 1)
        self._produce(backorder, used={self.steel: 9})
        self.assertEqual(self._cost(backorder)['basis'], 'confirmed')
        self.assertAlmostEqual(self._cost(order)['planned_cost'], 120.0)
        self.assertAlmostEqual(self._cost(order)['price_var'], 24.0)
        self.assertAlmostEqual(self._cost(backorder)['planned_cost'], 80.0)
        self.assertAlmostEqual(self._cost(backorder)['price_var'], 18.0)
        self.assertAlmostEqual(self._cost(backorder)['qty_var'], 10.0)

    def test_split_and_merge(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 9, self._bom(table, [(self.steel, 2)]))
        self.steel.standard_price = 12.0
        orders = order._split_productions({order: [4, 3, 2]})
        self.assertEqual(len(orders), 3)
        for part, made in zip(orders, (4, 3, 2), strict=True):
            self._produce(part)
            self.assertAlmostEqual(self._cost(part)['planned_cost'], made * 20)
        first, second = (self._order(table, quantity, order.bom_id) for quantity in (2, 3))
        merged = self.env['mrp.production'].browse((first | second).action_merge()['res_id'])
        self._produce(merged)
        self.assertAlmostEqual(self._cost(merged)['planned_cost'], 120.0)

    def test_nothing_produced(self):
        """The finished quantity corrected to zero: the plan for nothing is nothing, all of the cost is variance."""
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._full_bom(table))
        self._produce(order)
        order.move_finished_ids.filtered(lambda m: m.product_id == table).quantity = 0
        self.env.flush_all()
        cost = self._cost(order)
        self.assertEqual(cost['planned_cost'], 0.0)
        self.assertGreater(cost['actual_cost'], 300)
        report = self._report('orders', order)
        self.assertFalse(report['lines'][0]['values']['actual_unit'])

    def test_orders_of_before(self):
        """Without a kept plan: the demand of the order and the standard price of the day it was created."""
        table = self._product('Table', 0.0, 'average')
        bom = self._bom(table, [(self.steel, 2), (self.paint, 1), (self.spare, 1)])
        order = self._order(table, 10, bom)
        self.env.flush_all()
        self.env.cr.execute("UPDATE mrp_production SET create_date = create_date - interval '1 day' WHERE id = %s",
                            [order.id])
        self.env.cr.execute("UPDATE product_value SET date = date - interval '2 day' WHERE product_id = %s "
                            "AND date > '2000-01-01'", [self.steel.id])
        self.env.invalidate_all()
        self.steel.standard_price = 12.0
        self._produce(order, used={self.steel: 23, self.spare: 0})
        self.env['om.mrp.cost.plan'].search([('production_id', '=', order.id)]).sudo().unlink()
        with freeze_time(fields.Datetime.now() + timedelta(days=1)):
            self.steel.standard_price = 40.0
        bom.bom_line_ids[0].product_qty = 50
        cost = self._cost(order)
        self.assertEqual(cost['basis'], 'rebuilt')
        steel = self._line(cost, self.steel)
        self.assertAlmostEqual(steel['planned_cost'], 200.0)
        self.assertAlmostEqual(steel['price_var'], 46.0)
        self.assertAlmostEqual(steel['qty_var'], 30.0)
        self.assertAlmostEqual(self._line(cost, self.paint)['variance'], 0.0)
        self.assertAlmostEqual(self._line(cost, self.spare)['qty_var'], -70.0)
        self.assertIn('rebuilt', self._report('orders', order)['notice'])

    def test_running_orders_at_installation(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        draft = self._order(table, 1, order.bom_id, confirm=False)
        Plan = self.env['om.mrp.cost.plan']
        Plan.search([('production_id', '=', order.id)]).sudo().unlink()
        _keep_plans_of_running_orders(self.env)
        self.assertEqual(Plan.search([('production_id', '=', order.id)]).basis, 'installed')
        self.assertFalse(Plan.search([('production_id', '=', draft.id)]))

    # ------------------------------------------------------------------
    # Against what Odoo computes
    # ------------------------------------------------------------------

    def test_agrees_with_the_stock_value(self):
        for method in ('average', 'fifo', 'standard'):
            with self.subTest(method=method):
                table = self._product('Table %s' % method, 100.0 if method == 'standard' else 0.0, method)
                order = self._order(table, 10, self._full_bom(table))
                order.workorder_ids.duration = 61
                self._produce(order, used={self.steel: 23, self.spare: 3})
                cost = self._cost(order)
                move = order.move_finished_ids.filtered(lambda m, table=table: m.product_id == table)
                self.assertAlmostEqual(cost['stock_value'], move.value, 2)
                if method == 'standard':
                    self.assertAlmostEqual(cost['stock_value'], 1000.0, 2)
                    self.assertAlmostEqual(cost['stock_diff'], cost['actual_cost'] - 1000.0, 2)
                else:
                    self.assertAlmostEqual(cost['actual_cost'], move.value, 2)
                    self.assertAlmostEqual(cost['stock_diff'], 0.0, 2)

    def test_theoretical_time(self):
        """An operation costed on its expected time is, whatever the time spent."""
        table = self._product('Table', 0.0, 'average')
        bom = self._full_bom(table)
        bom.operation_ids.cost_mode = 'estimated'
        order = self._order(table, 10, bom)
        order.workorder_ids.duration = 300
        self._produce(order)
        cost = self._cost(order)
        self.assertAlmostEqual(cost['time_actual'], 45.0)
        self.assertAlmostEqual(cost['stock_diff'], 0.0, 2)

    def test_same_name_at_two_rates(self):
        """Two work orders of the same name are one line: 10 minutes at 60 and 50 minutes at 30 cost 35."""
        table = self._product('Table', 0.0, 'average')
        slow = self.workcenter.copy({'name': 'Slow Press', 'costs_hour': 30.0})
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]), confirm=False)
        order.workorder_ids = [Command.create({
            'name': 'Pressing', 'workcenter_id': workcenter.id, 'duration_expected': minutes,
        }) for workcenter, minutes in ((self.workcenter, 10), (slow, 50))]
        order.action_confirm()
        self.assertEqual(order.workorder_ids.mapped('duration_expected'), [10, 50])
        self._produce(order)
        line, = self._cost(order)['operations']
        self.assertAlmostEqual(line['planned_qty'], 1.0)
        self.assertAlmostEqual(line['planned_cost'], 35.0)

    def test_scrap_is_apart(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        self._produce(order)
        before = self._cost(order)
        for product, quantity, location in (
                (self.steel, 3, order.location_src_id), (table, 2, order.location_dest_id)):
            self.env['stock.move'].create({
                'product_id': product.id, 'quantity': quantity, 'uom_id': product.uom_id.id, 'is_scrap': True,
                'production_id': order.id, 'location_id': location.id,
                'location_dest_id': self.company.scrap_location_id.id}).action_scrap()
        self.env.flush_all()
        cost = self._cost(order)
        self.assertAlmostEqual(cost['scrap'], 70.0)
        for key in ('actual_cost', 'planned_cost', 'produced', 'stock_value'):
            self.assertAlmostEqual(cost[key], before[key])
        report = self._report('scrap', order, group_by=['kind'])
        self.assertAlmostEqual(report['total']['values']['value'], 70.0)
        self.assertEqual({line['name']: line['values']['value'] for line in report['lines']},
                         {'Components': 30.0, 'Finished products': 40.0})

    def test_byproduct_not_produced(self):
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._full_bom(table))
        order.workorder_ids.duration = 45
        order.move_byproduct_ids.quantity = 0
        order.qty_producing = 10
        order.move_raw_ids.picked = True
        order.with_context(skip_consumption=True).button_mark_done()
        self.env.flush_all()
        cost = self._cost(order)
        self.assertAlmostEqual(cost['byproduct_var'], 39.0)
        self.assertAlmostEqual(cost['stock_diff'], 0.0, 2)
        # the quantity corrected to zero once the order is done
        corrected = self._order(table, 10, order.bom_id)
        self._produce(corrected)
        corrected.move_byproduct_ids.quantity = 0
        self.env.flush_all()
        self.assertEqual(self._cost(corrected)['byproducts'][0]['actual_share'], 0.0)

    # ------------------------------------------------------------------
    # The reports
    # ------------------------------------------------------------------

    def _report(self, name, orders, **options):
        today = fields.Date.today()
        return self.env['om.mrp.cost.report.%s' % name].om_get_report({
            'date_preset': 'custom', 'date_from': str(today - timedelta(days=2)), 'date_to': str(today),
            'order_ids': orders.ids, **options})

    def test_reports_agree(self):
        """The total of every report is the figure of the orders, whatever the grouping; unfolding and export work."""
        table = self._product('Table', 0.0, 'average')
        orders = self.env['mrp.production']
        for quantity in (10, 5):
            order = self._order(table, quantity, self._full_bom(table))
            self._produce(order, used={self.steel: quantity * 2 + 1})
            orders |= order
        costs = self.env['om.mrp.cost.report']._om_order_costs(orders)
        for name, column, key in (
                ('orders', 'actual_cost', 'actual_cost'), ('materials', 'actual_cost', 'material_actual'),
                ('time', 'actual_cost', 'time_actual'), ('materials', 'variance', None)):
            report = self.env['om.mrp.cost.report.%s' % name]
            for group_by in [*([dim] for dim in report._report_group_by), list(report._report_group_by[:3])]:
                expected = sum(cost[key] if key else cost['price_var'] + cost['qty_var'] for cost in costs)
                values = self._report(name, orders, group_by=group_by)['total']['values']
                self.assertAlmostEqual(values[column], expected, 4)
        for name in ('orders', 'materials', 'time', 'byproducts', 'scrap', 'trend'):
            report = self.env['om.mrp.cost.report.%s' % name]
            options = self._report(name, orders)['options']
            data = report.om_export_data(options, expand_all=True)
            if name != 'scrap':
                self.assertTrue([line for line in data['lines'] if line['kind'] == 'detail'])

    def test_unit_cost_trend(self):
        table = self._product('Table', 0.0, 'average')
        bom = self._bom(table, [(self.steel, 2)])
        orders = self.env['mrp.production']
        for month, quantity, used in ((3, 10, 20), (3, 5, 13), (5, 4, 10)):
            order = self._order(table, quantity, bom)
            self._produce(order, used={self.steel: used})
            self.env.flush_all()
            self.env.cr.execute("UPDATE mrp_production SET date_finished = %s WHERE id = %s",
                                ['2025-%02d-15 12:00:00' % month, order.id])
            orders |= order
        self.env.invalidate_all()
        report = self.env['om.mrp.cost.report.trend'].om_get_report({
            'date_preset': 'custom', 'date_from': '2025-01-01', 'date_to': '2025-12-31', 'order_ids': orders.ids})
        values = report['lines'][0]['values']
        self.assertAlmostEqual(values['p_202503'], 22.0)  # 330 / 15
        self.assertAlmostEqual(values['p_202505'], 25.0)  # 100 / 4
        self.assertNotIn('p_202504', values)
        self.assertAlmostEqual(values['average'], 430 / 19)
        self.assertAlmostEqual(values['change_pct'], 3 / 22 * 100)
        long = self.env['om.mrp.cost.report.trend']._om_normalize_options({
            'date_preset': 'custom', 'date_from': '2015-01-01', 'date_to': '2025-12-31'})
        self.assertEqual(long['interval'], 'year')

    def test_companies_and_currencies(self):
        """An order of a company in another currency, at the rate of the day it was done."""
        euro = self.env.ref('base.EUR')
        euro.active = True
        other = self.env['res.company'].create({'name': 'Costing Europe', 'currency_id': euro.id})
        self.env.user.company_ids += other
        self.env['res.currency.rate'].create({
            'name': fields.Date.today(), 'currency_id': euro.id, 'rate': 0.5, 'company_id': self.company.id})
        table = self._product('Table', 0.0, 'average')
        order = self._order(table, 10, self._bom(table, [(self.steel, 2)]))
        self._produce(order)
        abroad = self.env(context={**self.env.context, 'allowed_company_ids': other.ids})
        steel = self.steel.with_env(abroad)
        steel.standard_price = 7.0
        bom = abroad['mrp.bom'].create({
            'product_tmpl_id': table.product_tmpl_id.id, 'product_qty': 1, 'company_id': other.id,
            'bom_line_ids': [Command.create({'product_id': steel.id, 'product_qty': 1})]})
        foreign = abroad['mrp.production'].create({'product_id': table.id, 'product_qty': 3, 'bom_id': bom.id})
        foreign.action_confirm()
        foreign.qty_producing = 3
        foreign._set_qty_producing()
        foreign.with_context(skip_consumption=True).button_mark_done()
        self.env.flush_all()
        both = self.env['om.mrp.cost.report.orders'].with_context(allowed_company_ids=[self.company.id, other.id])
        options = {'group_by': ['company'], 'product_ids': table.ids, 'date_preset': 'today'}
        values = {line['name']: line['values'] for line in both.om_get_report(options)['lines']}
        self.assertAlmostEqual(values['Costing Company']['planned_cost'], 200.0)
        self.assertAlmostEqual(values['Costing Europe']['planned_cost'], 42.0)  # 21 euros
        alone = self.env['om.mrp.cost.report.orders'].om_get_report(options)
        self.assertEqual(len(alone['lines']), 1)

    def test_access(self):
        table = self._product('Table', 0.0, 'average')
        values = {'company_ids': [Command.set(self.company.ids)], 'company_id': self.company.id}
        worker = new_test_user(self.env, 'costing_worker', 'base.group_user,mrp.group_mrp_user', **values)
        manager = new_test_user(self.env, 'costing_manager', 'base.group_user,mrp.group_mrp_manager', **values)
        bom = self._full_bom(table)
        order = self.env['mrp.production'].with_user(worker).create({
            'product_id': table.id, 'product_qty': 10, 'bom_id': bom.id})
        order.action_confirm()
        self._produce(order)
        self.assertFalse(self.env['om.mrp.cost.report.orders'].with_user(worker)._om_has_access())
        with self.assertRaises(AccessError):
            self.env['om.mrp.cost.report.orders'].with_user(worker).om_get_report({})
        with self.assertRaises(AccessError):
            self.env['om.mrp.cost.plan'].with_user(worker).search([])
        for name in ('orders', 'materials', 'time', 'byproducts', 'scrap', 'trend'):
            report = self.env['om.mrp.cost.report.%s' % name].with_user(manager).om_get_report(
                {'product_ids': table.ids})
            self.assertTrue(report['columns'])
        with self.assertRaises(AccessError):
            self.env['om.mrp.cost.plan'].with_user(manager).search([], limit=1).quantity = 5

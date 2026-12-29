from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged

from .common import PlmCommon


@tagged('post_install', '-at_install')
class TestOrders(PlmCommon):

    def state_of(self, order):
        return (
            order.bom_id, order.state, order.is_outdated_bom, order.product_qty,
            [(m.id, m.product_id.id, m.product_uom_qty, m.bom_line_id.id, m.state) for m in order.move_raw_ids],
            [(w.id, w.operation_id.id, w.duration_expected, w.state) for w in order.workorder_ids],
            [(m.id, m.product_id.id, m.product_uom_qty, m.cost_share) for m in order.move_finished_ids],
        )

    def test_orders_keep_their_revision(self):
        draft = self.make_order()
        confirmed = self.make_order(confirm=True)
        started = self.make_order(quantity=2, confirm=True)
        started.workorder_ids[0].button_start()
        orders = draft + confirmed + started
        self.env.flush_all()
        before = [self.state_of(order) for order in orders]
        new = self.make_revision()
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual([self.state_of(order) for order in orders], before)
        self.assertEqual(orders.mapped('om_bom_revision'), [1, 1, 1])

        later = self.make_order()
        self.assertEqual((later.bom_id, later.om_bom_revision), (new, 2))
        self.assertIn(20, later.move_raw_ids.mapped('product_uom_qty'))

        # they can be finished
        started.workorder_ids.button_finish()
        started.qty_producing = 2
        started.move_raw_ids.picked = True
        started.button_mark_done()
        self.assertEqual((started.state, started.bom_id), ('done', self.bom))
        draft.action_confirm()
        self.assertEqual(draft.bom_id, self.bom)

    def test_backorder_keeps_the_revision(self):
        order = self.make_order(quantity=4, confirm=True)
        self.make_revision()
        order.qty_producing = 1
        order.move_raw_ids.picked = True
        order.with_context(skip_backorder=True, mo_ids_to_backorder=order.ids).button_mark_done()
        self.assertEqual(order.production_group_id.production_ids.bom_id, self.bom)

    def test_draft_on_request(self):
        draft, other, confirmed = self.make_order(quantity=3), self.make_order(), self.make_order(confirm=True)
        new = self.make_revision()
        change = new.om_change_id.with_user(self.engineer)
        self.assertEqual(change.draft_order_count, 2)
        wizard = self.env['om.mrp.change.orders'].with_user(self.engineer).browse(
            change.action_open_draft_orders()['res_id'])
        self.assertEqual(wizard.production_ids, draft + other)
        wizard.production_ids -= other
        wizard.production_ids += confirmed
        wizard.action_confirm()
        self.assertEqual((draft + other + confirmed).mapped('om_bom_revision'), [2, 1, 1])
        self.assertEqual(draft.product_qty, 3)
        screws = draft.move_raw_ids.filtered(lambda m: m.product_id == self.screw)
        self.assertEqual(screws.product_uom_qty, 60)
        self.assertEqual(draft.workorder_ids.operation_id, new.operation_ids)
        with self.assertRaises(UserError):
            confirmed.action_om_use_current_revision()

    def test_proposal_not_used(self):
        proposal = self.make_change().new_bom_id
        with self.assertRaises(ValidationError):
            self.make_order(bom_id=proposal.id)
        unbuild = self.env['mrp.unbuild'].create({'product_id': self.table.id})
        self.assertEqual(unbuild.bom_id, self.bom)
        with self.assertRaises(ValidationError):
            unbuild.bom_id = proposal

    def test_kit(self):
        kit = self.env['product.product'].create({'name': 'Kit', 'is_storable': True})
        bom = self.make_bom(kit, [(self.leg, 4), (self.screw, 8)], type='phantom')
        table_bom = self.bom
        table_bom.bom_line_ids = [Command.create({'product_id': kit.id})]
        order = self.make_order(confirm=True)
        before = order.move_raw_ids.mapped('product_uom_qty')
        self.env['stock.quant']._update_available_quantity(self.leg, self.env.ref('stock.stock_location_stock'), 40)
        self.env['stock.quant']._update_available_quantity(self.screw, self.env.ref('stock.stock_location_stock'), 40)
        self.assertEqual(kit.qty_available, 5)
        new = self.make_revision(bom, quantity=10)
        self.env.invalidate_all()
        self.assertEqual(order.move_raw_ids.mapped('product_uom_qty'), before)
        self.assertEqual(kit.qty_available, 4)
        self.assertEqual(self.env['mrp.bom']._bom_find(kit, bom_type='phantom')[kit], new)
        later = self.make_order(confirm=True)
        self.assertIn(self.line_of(new, self.screw), later.move_raw_ids.bom_line_id)

    def test_kit_half_received(self):
        """ What was received with a revision of a kit is counted with it, also in a kit of kits """
        if 'purchase_mrp' not in self.env.registry._init_modules:
            self.skipTest("Needs purchase_mrp")
        kit, big = self.env['product.product'].create([{'name': 'Kit'}, {'name': 'Big Kit'}])
        kit_bom = self.make_bom(kit, [(self.top, 1), (self.leg, 2)], type='phantom')
        self.make_bom(big, [(kit, 2)], type='phantom')
        order = self.env['purchase.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Vendor'}).id,
            'order_line': [
                Command.create({'product_id': product.id, 'product_qty': 4, 'price_unit': 1})
                for product in (kit, big)],
        })
        order.button_confirm()
        picking = order.picking_ids
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty / 2
        picking.move_ids.picked = True
        picking._action_done()
        self.assertEqual(order.order_line.mapped('qty_received'), [2, 2])

        self.make_revision(kit_bom, self.leg, 3)
        rest = order.picking_ids - picking
        self.assertTrue(rest)
        for move in rest.move_ids:
            move.quantity = move.product_uom_qty
        rest.move_ids.picked = True
        rest._action_done()
        self.assertEqual(order.order_line.mapped('qty_received'), [4, 4])

        # one kit more comes with the revision in use, next to the four of the earlier one
        order.order_line[0].product_qty = 5
        last = order.picking_ids - picking - rest
        self.assertEqual({move.product_id: move.product_uom_qty for move in last.move_ids}, {self.top: 1, self.leg: 3})
        for move in last.move_ids:
            move.quantity = move.product_uom_qty
        last.move_ids.picked = True
        last._action_done()
        self.assertEqual(order.order_line.mapped('qty_received'), [5, 4])

    def test_kit_being_sold(self):
        """ The refusal of Odoo to archive a kit being sold leaves everything as it was """
        if 'sale_mrp' not in self.env.registry._init_modules:
            self.skipTest("Needs sale_mrp")
        self.patch(self.env.registry['ir.cron'], '_commit_progress', lambda *args, **kwargs: 1.0)
        kit = self.env['product.product'].create({'name': 'Kit'})
        bom = self.make_bom(kit, [(self.leg, 2)], type='phantom')
        order = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Customer'}).id,
            'order_line': [Command.create({'product_id': kit.id, 'product_uom_qty': 4})],
        })
        order.action_confirm()
        change = self.make_change(bom, effective_date=self.env.company._get_company_today())
        self.set_quantity(change, self.leg, 3)
        self.approve(change)
        self.env['om.mrp.change']._cron_put_in_use()
        self.assertEqual(change.state, 'approved')
        self.assertTrue(change.problem)
        self.assertTrue(bom.active)
        self.assertEqual(change.new_bom_id.om_revision_state, 'proposed')

        order._action_cancel()
        self.env['om.mrp.change']._cron_put_in_use()
        self.assertEqual((change.state, change.problem), ('done', False))
        self.assertFalse(bom.active)

    def test_subcontracting(self):
        if 'mrp_subcontracting' not in self.env.registry._init_modules:
            self.skipTest("Needs mrp_subcontracting")
        one, two = self.env['res.partner'].create([{'name': 'Subcontractor 1'}, {'name': 'Subcontractor 2'}])
        product = self.env['product.product'].create({'name': 'Lamp', 'is_storable': True})
        bom = self.make_bom(
            product, [(self.leg, 2)], type='subcontract', subcontractor_ids=[Command.set(one.ids)])

        def receive(partner):
            picking_type = self.env.ref('stock.warehouse0').in_type_id
            locations = {
                'location_id': self.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': picking_type.default_location_dest_id.id,
            }
            picking = self.env['stock.picking'].create({
                'partner_id': partner.id, 'picking_type_id': picking_type.id, **locations,
                'move_ids': [Command.create({'product_id': product.id, 'product_uom_qty': 1, **locations})],
            })
            picking.action_confirm()
            return picking._get_subcontract_production()

        before = receive(one)
        change = self.make_change(bom)
        self.assertEqual(change.new_bom_id.subcontractor_ids, one)
        change.new_bom_id.with_user(self.engineer).subcontractor_ids = [Command.link(two.id)]
        self.set_quantity(change, self.leg, 3)
        self.assertIn('Subcontractor 2', change.comparison)
        new = self.apply(change)
        self.assertEqual((before.bom_id, before.move_raw_ids.product_uom_qty), (bom, 2))
        for partner in (one, two):
            after = receive(partner)
            self.assertEqual((after.bom_id, after.move_raw_ids.product_uom_qty), (new, 3))

    def test_multi_level(self):
        """ The sub-assembly made for a new order uses its revision in use. """
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        mto = warehouse.mto_pull_id.route_id
        (mto + warehouse.manufacture_pull_id.route_id).product_selectable = True
        mto.active = True
        self.top.route_ids = mto + warehouse.manufacture_pull_id.route_id
        new = self.make_revision(self.make_bom(self.top, [(self.screw, 2)]), quantity=3)
        order = self.make_order(confirm=True)
        child = order._get_children()
        self.assertEqual(child.bom_id, new)

    def test_replenishment(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        warehouse.manufacture_pull_id.route_id.product_selectable = True
        self.table.route_ids = warehouse.manufacture_pull_id.route_id
        point = self.env['stock.warehouse.orderpoint'].create({
            'product_id': self.table.id, 'product_min_qty': 5, 'product_max_qty': 5, 'bom_id': self.bom.id})
        change = self.make_change()
        with self.assertRaises(ValidationError):
            point.bom_id = change.new_bom_id
        new = self.make_revision()
        self.assertEqual(point.bom_id, new)
        with self.assertRaises(ValidationError):
            point.bom_id = self.bom
        point.action_replenish()
        order = self.env['mrp.production'].search([('product_id', '=', self.table.id)])
        self.assertEqual(order.bom_id, new)

    def test_variants(self):
        attribute = self.env['product.attribute'].create({
            'name': 'Color', 'value_ids': [Command.create({'name': name}) for name in ('Red', 'Blue')]})
        template = self.table.product_tmpl_id
        template.attribute_line_ids = [Command.create({
            'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]
        red, blue = template.product_variant_ids
        red_bom = self.make_bom(red, [(self.leg, 1)], product_id=red.id, sequence=-1)
        self.line_of(self.bom, self.screw).bom_product_template_attribute_value_ids = \
            blue.product_template_attribute_value_ids
        new_red = self.make_revision(red_bom, self.leg, 2)
        new = self.make_revision(quantity=30)
        found = self.env['mrp.bom']._bom_find(red + blue)
        self.assertEqual((found[red], found[blue]), (new_red, new))
        self.assertEqual(new_red.product_id, red)
        self.assertEqual(
            self.line_of(new, self.screw).bom_product_template_attribute_value_ids,
            blue.product_template_attribute_value_ids)

    def test_computed_duration(self):
        """ The time computed from past work orders is the estimate of the new revision. """
        self.bom.operation_ids[0].time_mode = 'auto'
        order = self.make_order(confirm=True)
        order.workorder_ids[0].button_start()
        order.workorder_ids.button_finish()
        order.workorder_ids[0].duration = 33
        order.qty_producing = 1
        order.move_raw_ids.picked = True
        order.button_mark_done()
        self.env.invalidate_all()
        self.assertEqual(self.bom.operation_ids[0].time_cycle, 33)
        new = self.make_revision()
        self.assertEqual(new.operation_ids[0].time_cycle, 33)

    def test_form(self):
        order = self.make_order()
        self.make_revision()
        with Form(order) as form:
            form.product_qty = 2
        self.assertEqual(order.bom_id, self.bom)
        self.assertEqual(order.om_current_bom_id.om_revision, 2)

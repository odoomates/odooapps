from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_stock_negative.models.stock_move_line import StockMoveLine


@tagged('post_install', '-at_install')
class TestOmStockNegative(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Negative Stock Company'})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.shelf_1, cls.shelf_2 = cls.env['stock.location'].create([
            {'name': 'Shelf 1', 'location_id': cls.stock.id},
            {'name': 'Shelf 2', 'location_id': cls.stock.id},
        ])
        cls.customers = cls.env.ref('stock.stock_location_customers')
        cls.suppliers = cls.env.ref('stock.stock_location_suppliers')
        cls.category = cls.env['product.category'].create({'name': 'Parent'})
        cls.sub_category = cls.env['product.category'].create({'name': 'Child', 'parent_id': cls.category.id})
        cls.product, cls.other_product = cls.env['product.product'].create([
            {'name': 'Desk', 'is_storable': True, 'categ_id': cls.sub_category.id},
            {'name': 'Chair', 'is_storable': True, 'categ_id': cls.sub_category.id},
        ])
        cls.user = new_test_user(
            cls.env, login='negative_user', groups='stock.group_stock_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.Log = cls.env['om.stock.negative.log']

    @classmethod
    def _set_stock(cls, product, quantity, location=None, **kwargs):
        cls.env['stock.quant']._update_available_quantity(product, location or cls.stock, quantity, **kwargs)

    def _on_hand(self, product, location=None):
        return sum(self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', 'child_of', (location or self.stock).id),
        ]).mapped('quantity'))

    def _transfer(self, quantities, source=None, destination=None, picking_type=None):
        picking_type = picking_type or self.warehouse.out_type_id
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': (source or self.stock).id,
            'location_dest_id': (destination or self.customers).id,
            'move_ids': [Command.create({
                'product_id': product.id,
                'product_uom_qty': quantity,
                'uom_id': product.uom_id.id,
                'location_id': (source or self.stock).id,
                'location_dest_id': (destination or self.customers).id,
            }) for product, quantity in quantities],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.move_ids.picked = True
        return picking

    def _open_check(self, pickings, user=None):
        pickings = pickings.with_user(user) if user else pickings
        action = pickings.with_context(om_negative_dialog=True).button_validate()
        self.assertEqual(action['res_model'], 'om.stock.negative.check')
        return self.env[action['res_model']].with_user(user or self.env.user).with_context(
            **action['context']).browse(action['res_id'])

    # ------------------------------------------------------------------
    # Policy
    # ------------------------------------------------------------------

    def test_policy_precedence(self):
        def policy():
            return self.env['om.stock.negative']._get_policy(self.product, self.shelf_1, self.company)

        self.assertEqual(policy(), ('warn', self.company), "The default policy warns")
        for record, value in (
            (self.warehouse, 'allow'), (self.stock, 'block'), (self.shelf_1, 'warn'),
            (self.category, 'block'), (self.sub_category, 'allow'), (self.product.product_tmpl_id, 'block'),
        ):
            record.om_negative_policy = value
            self.assertEqual(policy(), (value, record))

    def test_policy_shown_on_product(self):
        self.assertEqual(self.product.om_negative_policy_info, "Warn, from the company Negative Stock Company")
        self.shelf_1.om_negative_policy = 'block'
        self.env.invalidate_all()
        self.assertIn("Shelf 1 (Block)", self.product.om_negative_policy_info)
        self.category.om_negative_policy = 'allow'
        self.env.invalidate_all()
        self.assertEqual(self.product.om_negative_policy_info, "Allow, from the category Parent")

    def test_policy_per_company(self):
        self.product.om_negative_policy = 'block'
        other = self.env['res.company'].create({'name': 'Other'})
        policy = self.env['om.stock.negative']._get_policy(self.product, self.env['stock.location'], other)
        self.assertEqual(policy, ('warn', other))

    # ------------------------------------------------------------------
    # Stock engine
    # ------------------------------------------------------------------

    def test_block_lists_every_short_line(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 2)
        picking = self._transfer([(self.product, 5), (self.other_product, 3)])
        with self.assertRaises(UserError) as error, self.cr.savepoint():
            picking.button_validate()
        self.assertIn("Desk", str(error.exception))
        self.assertIn("needed 5, on hand 2, missing 3", str(error.exception))
        self.assertIn("Chair", str(error.exception))
        self.assertIn("needed 3, on hand 0, missing 3", str(error.exception))
        self.assertFalse(self.Log.search([('product_id', 'in', (self.product | self.other_product).ids)]))

    def test_warn_never_raises_and_logs(self):
        self._set_stock(self.product, 2)
        picking = self._transfer([(self.product, 5)])
        self.assertTrue(picking.with_user(self.user).button_validate())
        self.assertEqual(picking.state, 'done')
        self.assertRecordValues(self.Log.search([('product_id', '=', self.product.id)]), [{
            'user_id': self.user.id, 'company_id': self.company.id, 'document_name': picking.name,
            'location_id': self.stock.id, 'quantity_needed': 5, 'quantity_on_hand': 2, 'quantity_missing': 3,
            'policy': 'warn', 'result': 'warned',
        }])

    def test_allow_is_silent(self):
        self.product.om_negative_policy = 'allow'
        picking = self._transfer([(self.product, 5)])
        self.assertIs(picking.with_context(om_negative_dialog=True).button_validate(), True)
        self.assertFalse(self.Log.search([('product_id', '=', self.product.id)]))

    def test_whole_operation_is_compared(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 5)
        pickings = self._transfer([(self.product, 3)]) | self._transfer([(self.product, 3)])
        with self.assertRaisesRegex(UserError, "needed 6, on hand 5, missing 1"), self.cr.savepoint():
            pickings.button_validate()
        pickings[0].button_validate()
        self.assertEqual(pickings[0].state, 'done')

    def test_never_blocked_operations(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, -10)
        # A receipt that leaves the stock negative.
        receipt = self._transfer([(self.product, 4)], self.suppliers, self.stock, self.warehouse.in_type_id)
        receipt.button_validate()
        self.assertEqual(self._on_hand(self.product), -6)
        # A return from the customer.
        returned = self._transfer([(self.product, 1)], self.customers, self.stock, self.warehouse.in_type_id)
        returned.button_validate()
        self.assertEqual(self._on_hand(self.product), -5)
        # Inventory adjustments, also to a lower and to a negative quantity.
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.stock.id)])
        for counted in (-2, -7, 3, 0):
            quant = quant.exists() or self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': self.product.id, 'location_id': self.stock.id})
            quant.with_context(inventory_mode=True).inventory_quantity = counted
            quant.action_apply_inventory()
            self.assertEqual(self._on_hand(self.product), counted)
        self.assertFalse(self.Log.search([('product_id', '=', self.product.id)]))

    def test_neutral_move(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, -1)
        picking = self._transfer([(self.product, 2)], self.stock, self.stock, self.warehouse.int_type_id)
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def test_lot_package_and_owner(self):
        self.company.om_negative_policy = 'block'
        tracked = self.env['product.product'].create({'name': 'Milk', 'is_storable': True, 'tracking': 'lot'})
        lots = self.env['stock.lot'].create([
            {'name': name, 'product_id': tracked.id, 'company_id': self.company.id} for name in ('A', 'B')])
        self._set_stock(tracked, 1, lot_id=lots[0])
        self._set_stock(tracked, 10, lot_id=lots[1])
        picking = self._transfer([(tracked, 3)])
        picking.move_line_ids[1:].unlink()
        picking.move_line_ids.write({'lot_id': lots[0].id, 'quantity': 3, 'picked': True})
        with self.assertRaisesRegex(UserError, r"Milk \(.*, A\): needed 3, on hand 1"), self.cr.savepoint():
            picking.button_validate()
        # The engine uses the stock without a lot for the missing part of the lot.
        self._set_stock(tracked, 2)
        self.assertFalse(picking._om_negative_shortages())
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

        owner = self.env['res.partner'].create({'name': 'Owner'})
        self._set_stock(self.product, 5, owner_id=owner)
        picking = self._transfer([(self.product, 2)])
        picking.move_line_ids.owner_id = False
        with self.assertRaisesRegex(UserError, "needed 2, on hand 0"), self.cr.savepoint():
            picking.button_validate()

    def test_unit_and_tolerance(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 11)
        picking = self._transfer([(self.product, 1)])
        picking.move_line_ids.write({'uom_id': self.env.ref('uom.product_uom_dozen').id, 'quantity': 1})
        with self.assertRaisesRegex(UserError, "needed 12, on hand 11, missing 1"), self.cr.savepoint():
            picking.button_validate()
        self.product.om_negative_tolerance = 1
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._on_hand(self.product), -1)

    def test_exception_until_a_date(self):
        self.company.om_negative_policy = 'block'
        today = fields.Date.context_today(self.Log)
        exception = self.env['om.stock.negative.exception'].create({
            'name': 'Go-live', 'location_id': self.stock.id, 'product_id': self.other_product.id,
            'date_end': today,
        })
        with self.assertRaises(UserError), self.cr.savepoint():
            self._transfer([(self.product, 1)], self.shelf_1).button_validate()
        exception.product_id = False
        picking = self._transfer([(self.product, 1)], self.shelf_1)
        self.assertIs(picking.with_context(om_negative_dialog=True).button_validate(), True)
        self.assertEqual(self.Log.search([('product_id', '=', self.product.id)]).result, 'exception')
        exception.date_end = today - timedelta(days=1)
        with self.assertRaises(UserError), self.cr.savepoint():
            self._transfer([(self.product, 1)], self.shelf_1).button_validate()

    def test_scrap(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 1)
        scrap = self.env['stock.move'].create({
            'product_id': self.product.id, 'product_uom_qty': 2, 'quantity': 2, 'is_scrap': True,
            'location_id': self.stock.id, 'company_id': self.company.id,
        })
        with self.assertRaises(UserError), self.cr.savepoint():
            scrap._action_scrap()

    def test_change_of_a_done_transfer(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 5)
        picking = self._transfer([(self.product, 3)])
        picking.button_validate()
        with self.assertRaisesRegex(UserError, "needed 3, on hand 2, missing 1"), self.cr.savepoint():
            picking.move_line_ids.quantity = 6
        picking.move_line_ids.quantity = 5
        self.assertEqual(self._on_hand(self.product), 0)
        picking.move_line_ids.quantity = 1
        self.assertEqual(self._on_hand(self.product), 4)

    def test_point_of_sale_is_never_blocked(self):
        self.company.om_negative_policy = 'block'
        picking = self._transfer([(self.product, 5)])
        with patch.object(StockMoveLine, '_om_negative_is_pos', lambda line: True):
            picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self.Log.search([('product_id', '=', self.product.id)]).result, 'not_enforced')

    # ------------------------------------------------------------------
    # Dialog
    # ------------------------------------------------------------------

    def test_dialog_warn_continue(self):
        self._set_stock(self.product, 2)
        picking = self._transfer([(self.product, 5)])
        check = self._open_check(picking, self.user)
        self.assertRecordValues(check.line_ids, [{
            'product_id': self.product.id, 'quantity_needed': 5, 'quantity_on_hand': 2, 'quantity_missing': 3,
            'policy': 'warn'}])
        self.assertTrue(check.can_continue)
        check.reason = "Counted"
        check.action_continue()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self.Log.search([('product_id', '=', self.product.id)]).reason, "Counted")

    def test_dialog_override_rights(self):
        self.company.om_negative_policy = 'block'
        picking = self._transfer([(self.product, 5)])
        check = self._open_check(picking, self.user)
        self.assertFalse(check.can_continue)
        check.reason = "Because"
        with self.assertRaises(UserError), self.cr.savepoint():
            check.action_continue()
        # The context alone gives no right.
        with self.assertRaises(UserError), self.cr.savepoint():
            picking.with_user(self.user).with_context(om_negative_reason="Because").button_validate()
        self.user.group_ids += self.env.ref('om_stock_negative.group_override')
        check = self._open_check(picking, self.user)
        self.assertTrue(check.can_continue)
        with self.assertRaisesRegex(UserError, "reason"), self.cr.savepoint():
            check.action_continue()
        check.reason = "Because"
        check.action_continue()
        self.assertEqual(picking.state, 'done')
        self.assertRecordValues(self.Log.search([('product_id', '=', self.product.id)]), [
            {'result': 'overridden', 'reason': 'Because', 'user_id': self.user.id}])

    def test_dialog_validate_available(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 2)
        self._set_stock(self.other_product, 9)
        picking = self._transfer([(self.product, 5), (self.other_product, 3)])
        action = self._open_check(picking, self.user).action_validate_available()
        self.assertEqual(action['res_model'], 'stock.backorder.confirmation')
        self.env[action['res_model']].with_user(self.user).with_context(**action['context']).create({}).process()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.mapped('quantity'), [2, 3])
        backorder = picking.backorder_ids
        self.assertEqual(backorder.move_ids.mapped('product_uom_qty'), [3])
        self.assertEqual(self._on_hand(self.product), 0)

    def test_dialog_nothing_available(self):
        picking = self._transfer([(self.product, 5)])
        check = self._open_check(picking)
        with self.assertRaisesRegex(UserError, "Nothing can be validated"), self.cr.savepoint():
            check.action_validate_available()
        self.assertEqual(picking.move_ids.quantity, 5)

    def test_dialog_take_from_another_location(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 2, self.shelf_1)
        self._set_stock(self.product, 10, self.shelf_2)
        picking = self._transfer([(self.product, 5)], self.shelf_1)
        check = self._open_check(picking, self.user)
        line = check.line_ids
        self.assertEqual(line.alternative_quant_ids.location_id, self.shelf_2)
        self.assertIn("Shelf 2: 10", line.other_stock)
        line.quant_id = line.alternative_quant_ids
        check.action_take_from()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._on_hand(self.product, self.shelf_1), 0)
        self.assertEqual(self._on_hand(self.product, self.shelf_2), 7)

    def test_dialog_batch(self):
        self.company.om_negative_policy = 'block'
        self._set_stock(self.product, 4)
        pickings = self._transfer([(self.product, 3)]) | self._transfer([(self.product, 3)]) \
            | self._transfer([(self.other_product, 1)])
        batch = self.env['stock.picking.batch'].create({
            'picking_ids': [Command.set(pickings.ids)], 'company_id': self.company.id})
        batch.action_confirm()
        action = batch.with_context(om_negative_dialog=True).action_done()
        check = self.env[action['res_model']].with_context(**action['context']).browse(action['res_id'])
        self.assertEqual(sorted(check.line_ids.mapped('quantity_missing')), [1, 2])
        action = check.action_validate_available()
        self.env[action['res_model']].with_context(**action['context']).create({}).process()
        self.assertEqual(pickings.mapped('state'), ['done', 'done', pickings[2].state])
        self.assertNotEqual(pickings[2].state, 'done')
        self.assertFalse(pickings[2].batch_id, "The transfer with nothing to send leaves the batch")
        self.assertEqual(self._on_hand(self.product), 0)

    def test_many_lines_without_more_queries(self):
        def count(size):
            products = self.env['product.product'].create([
                {'name': f'Product {index}', 'is_storable': True} for index in range(size)])
            for product in products:
                self._set_stock(product, 1)
            picking = self._transfer([(product, 1) for product in products])
            self.env.flush_all()
            self.env.invalidate_all()
            lines = picking.move_line_ids
            before = self.cr.sql_log_count
            self.assertFalse(self.env['om.stock.negative']._get_shortages(lines))
            return self.cr.sql_log_count - before

        self.assertLessEqual(count(40), count(4) + 2)

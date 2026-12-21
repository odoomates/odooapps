from datetime import datetime, time, timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.om_foodics.tests.common import mock_foodics

from .common import TRANSACTIONS, FoodicsStockCommon, _transaction


@tagged('post_install', '-at_install')
class TestFoodicsStock(FoodicsStockCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'import_recipes' in cls.backend._fields:
            # the recipes bridge is installed: here the sales consume nothing in Odoo
            cls.backend.import_recipes = False

    def test_inventory_items(self):
        products = self.env['product.product'].search_count([])
        self.import_inventory()
        chicken = self.item('ii-chicken')
        self.assertTrue(chicken.is_storable)
        self.assertEqual((chicken.default_code, chicken.uom_id, chicken.standard_price),
                         ('ING-CHK', self.env.ref('uom.product_uom_kgm'), 20))
        self.assertEqual(chicken.categ_id.name, 'Foodics Meat')
        self.assertFalse(chicken.sale_ok)
        bread = self.item('ii-bread')
        self.assertEqual(bread.uom_id, self.env.ref('uom.product_uom_unit'))
        # the cola of the menu, made by the menu import: the same product, now tracked in stock
        cola = self.env['om.foodics.product']._fdk_record(self.backend, 'p-cola')
        self.assertEqual(self.item('ii-cola'), cola)
        self.assertTrue(cola.is_storable)
        self.assertEqual(cola.name, 'Cola', "a product of the menu is not renamed by the inventory")
        # a product of the user, found by its barcode, is not changed
        self.assertEqual(self.item('ii-oil'), self.oil)
        self.assertEqual(self.oil.name, 'Sunflower Oil 1L')
        warehouse = self.backend.warehouse_ids.record_id
        self.assertEqual(warehouse.name, 'Central Kitchen')
        self.assertEqual(self.env['product.product'].search_count([]), products + 2)
        # again: nothing made twice
        self.import_inventory()
        self.assertEqual(self.env['product.product'].search_count([]), products + 2)
        self.assertEqual(len(self.backend.warehouse_ids), 1)
        self.assertEqual(self.env['stock.warehouse'].search_count([('name', '=', 'Central Kitchen')]), 1)

    def test_user_product_not_tracked(self):
        self.oil.is_storable = False
        self.import_inventory()
        self.assertFalse(self.oil.is_storable, "a product of the user is not changed")
        mismatch = self.env['om.connector.mismatch'].search([('backend_model', '=', 'om.foodics.backend'),
                                                             ('backend_id', '=', self.backend.id)])
        self.assertIn('not tracked in stock', ' '.join(mismatch.mapped('message')))

    def test_opening_stock_at_cutover(self):
        self.backend.mode = 'switch'
        today = self.backend._fdk_today()
        with self.assertRaises(UserError):
            self.backend.action_switch_stock()
        self.backend.cutover_date = today + timedelta(days=1)
        with self.assertRaises(UserError):
            self.backend.action_switch_stock()
        cutover = today - timedelta(days=2)
        self.backend.cutover_date = cutover
        self.backend.action_switch_stock()
        with mock_foodics(self.routes()):
            self.backend._fdk_import_stock_levels()
        chicken, bread = self.item('ii-chicken'), self.item('ii-bread')
        branch = self.location('br-1')
        self.assertEqual(self.location('br-2'), branch, "both branches sell from the same Odoo location")
        self.assertEqual(self.qty(chicken, branch), 12.5)
        self.assertEqual(self.qty(bread, branch), 210, "the levels of the branches of one location add up")
        kitchen = self.backend.warehouse_ids.record_id.lot_stock_id
        self.assertEqual(self.qty(chicken, kitchen), 40)
        moves = self.env['stock.move'].search([('product_id', 'in', (chicken | bread).ids)])
        start = datetime.combine(cutover, time.min) - timedelta(hours=3)
        self.assertEqual(set(moves.mapped('date')), {start}, "dated at the start of the cutover day")
        self.assertEqual(set(moves.move_line_ids.mapped('date')), {start})
        self.assertTrue(all(moves.mapped('is_inventory')))
        self.assertEqual(self.backend.stock_levels_date, cutover)
        # again: only what changed is adjusted
        with mock_foodics(self.routes()):
            self.backend._fdk_import_stock_levels()
        self.assertEqual(self.env['stock.move'].search_count([('product_id', 'in', (chicken | bread).ids)]),
                         len(moves))
        levels = {'br-1': [{'id': 'ii-chicken', 'pivot': {'quantity': 10, 'cost_per_unit': 20}}]}
        with mock_foodics(self.routes(levels=levels)):
            self.backend._fdk_import_stock_levels()
        self.assertEqual(self.qty(chicken, branch), 10)
        self.assertEqual(self.qty(bread, branch), 210, "an item Foodics does not give is not changed")

    def test_connector_levels_today(self):
        with mock_foodics(self.routes()):
            self.backend._fdk_import_stock_levels()
        self.assertEqual(self.backend.stock_levels_date, self.backend._fdk_today())

    def test_transactions(self):
        self.import_stock()
        chicken, bread = self.item('ii-chicken'), self.item('ii-bread')
        branch, kitchen = self.location('br-1'), self.backend.warehouse_ids.record_id.lot_stock_id
        self.assertEqual(self.qty(chicken, kitchen), -10)
        self.assertEqual(self.qty(chicken, branch), 9.5, "10 received, 0.5 spoiled")
        self.assertEqual(self.qty(bread, branch), -5, "3 sold (no recipes in Odoo), 2 short in the count")
        Transaction = self.env['om.foodics.stock.transaction']
        transactions = Transaction.search([('backend_id', '=', self.backend.id)])
        self.assertEqual(sorted(transactions.mapped('external_id')),
                         ['count:cnt-1', 't-receive', 't-sales', 't-send', 't-waste'])
        waste = transactions.filtered(lambda t: t.external_id == 't-waste')
        self.assertEqual(waste.name, 'Foodics T-WASTE (Spoiled)')
        self.assertEqual(waste.move_ids.location_dest_id, chicken.property_stock_inventory)
        self.assertEqual(waste.move_ids.date, datetime(2026, 12, 2, 9, 0))
        send = transactions.filtered(lambda t: t.external_id == 't-send')
        self.assertEqual(send.move_ids.location_dest_id, self.company.internal_transit_location_id)
        count = transactions.filtered(lambda t: t.external_id == 'count:cnt-1')
        self.assertTrue(count.move_ids.is_inventory)
        # again: nothing moved twice
        moves = self.env['stock.move'].search_count([])
        self.import_stock()
        self.import_stock(payload={})
        self.assertEqual(self.env['stock.move'].search_count([]), moves)
        self.assertEqual(self.qty(chicken, branch), 9.5)

    def test_transactions_inside_levels(self):
        """ The transactions posted before the stock levels were read are in the levels already. """
        with mock_foodics(self.routes()):
            self.backend._fdk_import_stock_levels()
        chicken = self.item('ii-chicken')
        branch = self.location('br-1')
        self.assertEqual(self.qty(chicken, branch), 12.5)
        later = fields.Datetime.to_string(self.backend.stock_levels_at + timedelta(hours=1))
        transactions = TRANSACTIONS + [_transaction('t-late', 3, 'br-1', [('ii-chicken', 1.5)], posted=later)]
        self.import_stock(transactions=transactions, counts=[])
        self.assertEqual(self.qty(chicken, branch), 11, "only the waste posted after the levels")

    def test_daily_sync(self):
        fake = self.import_stock(payload={})
        params = next(c[2] for c in fake.calls if c[1] == 'inventory_transactions')
        self.assertEqual(params['filter[updated_after]'], '2026-11-30 00:00:00')
        self.assertEqual(params['filter[status]'], 4)
        cursor = self.backend.stock_updated_after
        self.assertTrue(cursor)
        fake = self.import_stock(payload={})
        params = next(c[2] for c in fake.calls if c[1] == 'inventory_transactions')
        self.assertEqual(params['filter[updated_after]'], fields.Datetime.to_string(cursor - timedelta(days=1)))
        self.assertTrue(self.backend._fdk_schedule_stock())

    def test_unknown_location(self):
        transactions = [_transaction('t-far', 3, 'br-9', [('ii-chicken', 1)])]
        self.import_stock(transactions=transactions, counts=[])
        transaction = self.env['om.foodics.stock.transaction'].search([('external_id', '=', 't-far')])
        self.assertEqual(transaction.state, 'skipped')
        self.assertFalse(transaction.move_ids)
        self.assertTrue(self.env['om.connector.mismatch'].search([('reference', '=', 'Foodics T-FAR')]))

    def test_switched_read_only(self):
        self.backend.write({'mode': 'switched'})
        with self.assertRaises(UserError):
            self.backend.action_import_stock()

    def test_opening_stock_accounting_date(self):
        """ With an automated valuation, the entries of the opening stock are dated on the cutover day. """
        self.import_inventory()
        chicken = self.item('ii-chicken')
        chicken.categ_id.property_valuation = 'real_time'
        # an entry per stock move only when the inventory location has its own account
        self.env['stock.location'].search([('usage', '=', 'inventory'), ('company_id', '=', self.company.id)]) \
            .valuation_account_id = self.company_data['default_account_assets']
        self.backend.mode = 'switch'
        cutover = self.backend._fdk_today() - timedelta(days=3)
        self.backend.cutover_date = cutover
        with mock_foodics(self.routes()):
            self.backend._fdk_import_stock_levels()
        moves = self.env['stock.move'].search([('product_id', '=', chicken.id), ('account_move_id', '!=', False)])
        self.assertEqual(len(moves), 2, "the branch and the central kitchen")
        entries = moves.account_move_id
        self.assertEqual(set(entries.mapped('date')), {cutover})
        self.assertEqual(sum(entries.mapped('amount_total')), (12.5 + 40) * 20)

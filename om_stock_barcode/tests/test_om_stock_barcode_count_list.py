import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestOmStockBarcodeCountList(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').implied_ids += (
            cls.env.ref('stock.group_stock_multi_locations') + cls.env.ref('stock.group_production_lot'))
        cls.company = cls.env['res.company'].create({'name': 'OMC Company'})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.counter, cls.other = (new_test_user(
            cls.env, login, groups='stock.group_stock_user', company_id=cls.company.id,
            company_ids=[(6, 0, cls.company.ids)]) for login in ('omc_counter', 'omc_other'))
        cls.manager = new_test_user(
            cls.env, 'omc_manager', groups='stock.group_stock_manager', company_id=cls.company.id,
            company_ids=[(6, 0, cls.company.ids)])
        cls.stock = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1).lot_stock_id
        cls.shelf_a, cls.shelf_b = cls.env['stock.location'].create([
            {'name': name, 'barcode': f'OMC-{name}', 'location_id': cls.stock.id} for name in ('A', 'B')])
        cls.categories = cls.env['product.category'].create([{'name': 'OMC 1'}, {'name': 'OMC 2'}])
        cls.gold, cls.tin, cls.clay = cls.env['product.product'].create([{
            'name': f'OMC {name}', 'barcode': f'OMC{name}', 'is_storable': True, 'standard_price': cost,
            'categ_id': category.id,
        } for name, cost, category in (
            ('Gold', 100, cls.categories[0]), ('Tin', 10, cls.categories[1]), ('Clay', 1, cls.categories[1]))])
        for product, location, quantity in (
                (cls.gold, cls.shelf_a, 10), (cls.tin, cls.shelf_a, 15), (cls.clay, cls.shelf_b, 20)):
            cls.env['stock.quant']._update_available_quantity(product, location, quantity)

    def _app(self, user=None):
        return self.env['om.stock.barcode'].with_user(user or self.counter)

    def _quant(self, product, location=None):
        return self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', '=', (location or self.shelf_a).id)])

    def _set(self, product, qty, user=None, state=None, **kwargs):
        quant = self._quant(product)
        return self._app(user).count_set_qty(quant.location_id.id, quant.id, qty, state, **kwargs)

    def test_count_of_somebody_else_is_kept(self):
        quant = self._quant(self.gold)
        self._set(self.gold, 8, user=self.other, seen={'counted': None})
        answer = self._set(self.gold, 3, seen={'counted': None})
        self.assertEqual(answer['type'], 'error')
        self.assertEqual((quant.inventory_quantity, quant.user_id), (8, self.other))
        self._set(self.gold, False, delta=1)
        self.assertEqual(quant.inventory_quantity, 9)

    def test_blind_count_sends_no_recorded_quantity(self):
        self.company.om_barcode_count_blind = True
        self._quant(self.gold).quantity = 8642
        answers = [
            self._app().get_count(self.shelf_a.id), self._app().get_count(self.shelf_a.id, True),
            self._app().count_scan(self.shelf_a.id, 'OMCGold', {}), self._set(self.gold, 5),
            self._app(self.manager).get_count(self.shelf_a.id),
        ]
        for answer in answers:
            self.assertNotRegex(json.dumps(answer, default=str), r'86[34]\d')
        review = self._app(self.manager).get_count(self.shelf_a.id, True)
        self.assertIn(8642, [line['quantity'] for line in review['lines']])

    def test_recount_above_the_tolerance(self):
        self.company.write({'om_barcode_count_recount': True, 'om_barcode_count_tolerance': 10})
        gold, tin = self._quant(self.gold), self._quant(self.tin)
        self._set(self.gold, 9)
        self._set(self.tin, 5)
        self.assertEqual(self._app().count_apply(self.shelf_a.id)['type'], 'warning')
        self.assertEqual((gold.quantity, tin.quantity), (10, 15), "Nothing is applied before the second count.")
        self.assertEqual((gold.inventory_quantity_set, tin.inventory_quantity_set), (True, False))
        self.assertEqual((tin.om_count_status, tin.om_count_first_quantity), ('recount', 5))
        self.assertEqual(self._app().count_apply(self.shelf_a.id)['type'], 'warning')
        self._set(self.tin, 6)
        self.assertEqual(self._app().count_apply(self.shelf_a.id)['type'], 'success')
        self.assertEqual((gold.quantity, tin.quantity, tin.om_count_status), (9, 6, False))

    def test_approval(self):
        self.company.om_barcode_count_approval = True
        gold = self._quant(self.gold)
        self._set(self.gold, 9)
        self._app().count_apply(self.shelf_a.id)
        self.assertEqual((gold.quantity, gold.om_count_status), (10, 'submitted'))
        self.assertEqual(self._set(self.gold, 7)['type'], 'error')
        with self.assertRaises(UserError):
            gold.with_user(self.counter).with_context(inventory_mode=True).action_apply_inventory()
        with self.assertRaises(UserError):
            gold.with_user(self.counter).with_context(inventory_mode=True).inventory_quantity_auto_apply = 4
            gold.flush_recordset()
        gold.invalidate_recordset()
        self.assertEqual(self._app().count_again(self.shelf_a.id, gold.id)['type'], 'error')
        self._app(self.manager).count_apply(self.shelf_a.id)
        self.assertEqual((gold.quantity, gold.om_count_status), (9, False))

    def _list(self, **vals):
        count_list = self.env['om.stock.count.list'].with_user(self.manager).create(
            {'location_id': self.stock.id, **vals})
        count_list.action_open()
        return count_list

    def test_count_list_filters(self):
        self.assertEqual(self._list(category_ids=self.categories[0].ids).quant_ids.product_id, self.gold)
        # 1000 of gold, 150 of tin, 20 of clay.
        for name, products in (('b', self.tin), ('c', self.clay)):
            self.assertEqual(self._list(abc_class=name, abc_basis='stock').quant_ids.product_id, products)
        with self.assertRaises(UserError):
            self._list(abc_class='a', abc_basis='stock')

    def test_count_list_never_counted(self):
        self._set(self.gold, 10)
        self._app().count_apply(self.shelf_a.id)
        self.assertEqual(self._list(never_counted=True).quant_ids.product_id, self.tin + self.clay)

    def test_count_list_assigned_and_applied(self):
        count_list = self._list(user_ids=self.counter.ids)
        with self.assertRaises(UserError):
            self._app(self.other).get_count_list(count_list.id)
        self.assertFalse(self._app(self.other).get_count_locations()['lists'])
        with self.assertRaises(AccessError):
            count_list.with_user(self.counter).state = 'done'
        self.assertEqual(self._app().count_scan(self.shelf_a.id, 'OMCGold', {})['type'], 'error',
                         "A line of a list is counted in its list.")
        app, state = self._app(), {'count_list_id': count_list.id}
        for code in ['OMC-A'] + ['OMCGold'] * 9 + ['OMC-B', 'OMCClay']:
            state = app.count_scan(False, code, state)['state']
        self.assertEqual(app.count_apply(False, state)['type'], 'success')
        self.assertEqual((self._quant(self.gold).quantity, self._quant(self.clay, self.shelf_b).quantity), (9, 1))
        self.assertEqual((count_list.state, count_list.applied_count, count_list.applied_diff_count), ('open', 2, 2))
        app.count_set_qty(False, self._quant(self.tin).id, 15, state)
        app.count_apply(False, state)
        self.assertEqual((count_list.state, count_list.applied_count, count_list.applied_diff_count), ('done', 3, 2))

    def test_count_list_cancel_gives_the_lines_back(self):
        count_list = self._list()
        self._app().count_set_qty(False, self._quant(self.gold).id, 1, {'count_list_id': count_list.id})
        count_list.action_cancel()
        gold = self._quant(self.gold)
        self.assertEqual((gold.om_count_list_id.id, gold.inventory_quantity_set, gold.quantity), (False, False, 10))

    def test_count_list_without_lines_is_done(self):
        """ The stock of the lines leaves before they are counted: nothing is left to do. """
        count_list = self._list(location_id=self.shelf_a.id)
        self.assertEqual(count_list.line_count, 2)
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.gold, self.shelf_a, -10)
        Quant._quant_tasks()
        self.assertEqual(count_list.state, 'open')
        Quant._update_available_quantity(self.tin, self.shelf_a, -15)
        self.env.flush_all()
        Quant._unlink_zero_quants()
        self.assertEqual((count_list.state, count_list.applied_count), ('done', 0))
        # a screen still open on the list does not give it new lines
        self._app().count_scan(False, 'OMC-A', {'count_list_id': count_list.id})
        answer = self._app().count_scan(False, 'OMCGold', {
            'count_list_id': count_list.id, 'location_id': self.shelf_a.id})
        self.assertEqual(answer['type'], 'error')
        self.assertIn('not open anymore', answer['message'])
        self.assertFalse(count_list.quant_ids)

    def test_count_list_merged_line_is_done(self):
        """ The line of the list is merged into an older line of the same stock. """
        count_list = self._list(location_id=self.shelf_b.id)
        older = count_list.quant_ids
        line = older.create({
            'product_id': older.product_id.id, 'location_id': older.location_id.id, 'quantity': 5})
        older.om_count_list_id = False
        line.om_count_list_id = count_list
        self.env.flush_all()
        self.env['stock.quant']._quant_tasks()
        self.assertFalse(line.exists())
        self.assertEqual(count_list.state, 'done')

    def test_labels(self):
        app = self._app()
        self.assertEqual(app.get_label_action('product', self.gold.id)['res_model'], 'product.label.layout')
        lot = self.env['stock.lot'].create({'name': 'OMC-L', 'product_id': self.gold.id})
        package = self.env['stock.quant.package'].create({'name': 'OMC-P'})
        for kind, record in (('lot', lot), ('location', self.shelf_a), ('package', package)):
            for print_format in ('pdf', 'zpl'):
                action = app.get_label_action(kind, record.id, print_format)
                self.assertEqual(action['type'], 'ir.actions.report')

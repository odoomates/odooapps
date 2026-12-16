from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestOmStockBarcodeCount(TransactionCase):
    """Stock that moves while its location is counted."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picker = new_test_user(cls.env, 'om_count_picker', groups='stock.group_stock_user')
        cls.manager = new_test_user(cls.env, 'om_count_manager', groups='stock.group_stock_manager')
        warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.shelf = cls.env['stock.location'].create({'name': 'Counted', 'location_id': warehouse.lot_stock_id.id})
        cls.product, cls.other = cls.env['product.product'].create([
            {'name': name, 'barcode': name, 'is_storable': True} for name in ('OMCOUNT1', 'OMCOUNT2')])
        products = cls.product + cls.other
        for product in products:
            cls.env['stock.quant']._update_available_quantity(product, cls.shelf, 40)
        cls.quant, cls.other_quant = (cls.env['stock.quant'].search(
            [('product_id', '=', product.id), ('location_id', '=', cls.shelf.id)]) for product in products)

    def _app(self, user):
        return self.env['om.stock.barcode'].with_user(user)

    def _move_out(self):
        self.env['stock.quant']._update_available_quantity(self.product, self.shelf, -3)

    def _keep_difference(self):
        action = self._app(self.manager).count_apply(self.shelf.id)['action']
        self.assertEqual(action['res_model'], 'stock.inventory.conflict')
        self.env['stock.inventory.conflict'].with_user(self.manager).with_context(
            **action['context']).create({}).action_keep_difference()

    def test_scan_after_a_move(self):
        """39 counted, 3 of them leave, the last one is scanned: 37 are there, not 40."""
        self._app(self.picker).count_set_qty(self.shelf.id, self.quant.id, 39)
        self._move_out()
        self._app(self.picker).count_scan(self.shelf.id, 'OMCOUNT1', {})
        self.assertEqual(self.quant.inventory_quantity, 40)
        self._keep_difference()
        self.assertEqual(self.quant.quantity, 37)

    def test_button_after_a_move(self):
        self._app(self.picker).count_set_qty(self.shelf.id, self.quant.id, 39)
        self._move_out()
        self._app(self.picker).count_set_qty(self.shelf.id, self.quant.id, None, {}, 1)
        self.assertEqual(self.quant.inventory_quantity, 40)
        self._keep_difference()
        self.assertEqual(self.quant.quantity, 37)

    def test_picker_counts_again(self):
        """A user who may not decide on the conflict counts the line again; the other counts stay."""
        self._app(self.picker).count_set_qty(self.shelf.id, self.quant.id, 40)
        self._app(self.picker).count_set_qty(self.shelf.id, self.other_quant.id, 38)
        self._move_out()
        answer = self._app(self.picker).count_apply(self.shelf.id)
        self.assertNotIn('action', answer)
        self.assertEqual(answer['type'], 'warning')
        self.assertIn('OMCOUNT1', answer['message'])
        self.assertFalse(self.quant.inventory_quantity_set)
        self.assertEqual(self.other_quant.inventory_quantity, 38)
        # the whole quantity typed after the move is a new count
        self._app(self.picker).count_set_qty(self.shelf.id, self.quant.id, 37)
        self.assertEqual(self._app(self.picker).count_apply(self.shelf.id)['type'], 'success')
        self.assertEqual((self.quant.quantity, self.other_quant.quantity), (37, 38))

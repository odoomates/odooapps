from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestCostSheetPurchase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, 'cspu_user', 'om_cost_sheet.group_cost_sheet_user,purchase.group_purchase_user')
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.steel, cls.paint = cls.env['product.product'].create([
            {'name': 'Steel', 'standard_price': 10, 'supplier_taxes_id': False},
            {'name': 'Paint', 'standard_price': 5, 'supplier_taxes_id': False}])
        cls.suppliers = cls.env['res.partner'].create([{'name': 'North'}, {'name': 'South'}])
        cls.sheet = cls.env['om.cost.sheet'].with_user(cls.user).create({
            'title': 'Gate', 'quantity': 12, 'line_ids': [
                Command.create({'product_id': cls.steel.id, 'quantity': 2}),
                Command.create({'product_id': cls.paint.id}),
                Command.create({'name': 'Welding', 'cost_type': 'labour', 'cost_unit': 30})]})
        cls.line = cls.sheet.line_ids[0]

    def _request(self):
        wizard = self.env['om.cost.sheet.rfq'].with_user(self.user).create({
            'sheet_id': self.sheet.id, 'partner_ids': [Command.set(self.suppliers.ids)]})
        self.assertEqual(wizard.line_ids.product_id, self.steel + self.paint)
        return self.env['purchase.order'].search(wizard.action_create()['domain'], order='id')

    def test_supplier_prices(self):
        north, south = self._request()
        self.assertEqual((north.partner_id + south.partner_id), self.suppliers)
        self.assertEqual(north.order_line.mapped('product_qty'), [24, 12])
        self.assertEqual(self.sheet.offer_count, 4)
        offer = south.order_line[0]
        offer.write({'uom_id': self.dozen.id, 'product_qty': 2})
        offer.write({'price_unit': 100, 'discount': 10})
        offer.with_user(self.user).action_om_use_cost()
        self.assertAlmostEqual(self.line.cost_unit, 7.5)
        self.assertAlmostEqual(self.line.subtotal, 180)
        self.assertTrue(offer.om_cost_used)
        self.assertFalse(north.order_line[0].om_cost_used)
        self.steel.standard_price = 50
        self.sheet.action_update_costs()
        self.assertAlmostEqual(self.line.cost_unit, 7.5)
        # another product has its own cost
        self.line.product_id = self.paint
        self.assertFalse(self.line.offer_id)
        self.assertEqual(self.line.cost_unit, 5)

    def test_locked(self):
        order = self._request()[0]
        order.order_line[0].price_unit = 0
        with self.assertRaises(UserError):
            order.order_line[0].with_user(self.user).action_om_use_cost()
        order.order_line[0].price_unit = 8
        self.sheet.action_confirm()
        with self.assertRaises(UserError):
            order.order_line[0].with_user(self.user).action_om_use_cost()

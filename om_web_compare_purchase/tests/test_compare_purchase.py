from datetime import datetime

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestComparePurchase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendors = cls.env['res.partner'].create([{'name': 'Vendor A'}, {'name': 'Vendor B'}])
        cls.bolt, cls.nut = cls.env['product.product'].create([{'name': 'Bolt'}, {'name': 'Nut'}])

    def _order(self, vendor, lines, date_planned):
        return self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'date_order': datetime(2026, 3, 2, 10),
            'date_planned': date_planned,
            'order_line': [
                Command.create({'product_id': product.id, 'product_qty': 10, 'price_unit': price,
                                'discount': discount, 'date_planned': date_planned})
                for product, price, discount in lines
            ],
        })

    def test_compare_orders(self):
        order_a = self._order(self.vendors[0], [(self.bolt, 2.0, 0), (self.nut, 1.0, 0)], datetime(2026, 3, 9, 10))
        # cheaper bolt once the discount is applied, no nut
        order_b = self._order(self.vendors[1], [(self.bolt, 2.5, 40)], datetime(2026, 3, 6, 10))
        orders = order_a | order_b
        self.assertEqual(orders.mapped('om_compare_lead_days'), [7, 4])
        data = self.env['purchase.order'].get_compare_data(orders.ids)
        self.assertEqual(data['best']['om_compare_lead_days'], order_b.ids)
        self.assertEqual(data['best']['amount_total'], order_b.ids)
        prices = next(m for m in data['matrices'] if m['key'] == 'order_line:product_id:price_unit_discounted')
        self.assertEqual(prices['type'], 'monetary')
        rows = {row['label']: row for row in prices['rows']}
        self.assertEqual([cell and cell['value'] for cell in rows['Bolt']['cells']], [2.0, 1.5])
        self.assertEqual(rows['Bolt']['best'], order_b.ids)
        # a product quoted by one vendor only has no cheapest offer
        self.assertEqual(rows['Nut']['cells'][1], None)
        self.assertEqual(rows['Nut']['best'], [])

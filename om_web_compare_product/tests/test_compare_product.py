from lxml import etree

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCompareProduct(TransactionCase):

    def test_stock_section_only_with_inventory(self):
        for model in ('product.template', 'product.product'):
            arch = etree.fromstring(self.env[model].get_view(view_type='compare')['arch'])
            names = arch.xpath('//field/@name')
            self.assertIn('list_price' if model == 'product.template' else 'lst_price', names)
            self.assertEqual('qty_available' in names, 'stock.quant' in self.env, model)

    def test_vendor_prices(self):
        vendors = self.env['res.partner'].create([{'name': 'Cheap Vendor'}, {'name': 'Dear Vendor'}])
        desk, chair = self.env['product.template'].create([
            {'name': 'Desk', 'seller_ids': [
                Command.create({'partner_id': vendors[0].id, 'price': 100}),
                Command.create({'partner_id': vendors[1].id, 'price': 120}),
            ]},
            {'name': 'Chair', 'seller_ids': [
                Command.create({'partner_id': vendors[0].id, 'price': 90}),
                Command.create({'partner_id': vendors[0].id, 'price': 80}),
            ]},
        ])
        data = self.env['product.template'].get_compare_data((desk | chair).ids)
        prices = next(m for m in data['matrices'] if m['field'] == 'seller_ids')
        rows = {row['label']: row for row in prices['rows']}
        # lowest price of a vendor for each product, in the currency of the price
        self.assertEqual([cell and cell['value'] for cell in rows['Cheap Vendor']['cells']], [100, 80])
        self.assertEqual(prices['type'], 'monetary')
        self.assertEqual(rows['Dear Vendor']['cells'][1], None)

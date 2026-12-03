from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MagentoCase, listing, mock_magento, simple_product

COLOR = {'attribute_id': 93, 'attribute_code': 'color', 'default_frontend_label': 'Color',
         'options': [{'label': ' ', 'value': ''}, {'label': 'Red', 'value': '58'}, {'label': 'Blue', 'value': '59'}]}
SIZE = {'attribute_id': 144, 'attribute_code': 'size', 'default_frontend_label': 'Size',
        'options': [{'label': 'S', 'value': '167'}, {'label': 'M', 'value': '168'}]}


def configurable():
    return {'id': 50, 'sku': 'TEE', 'name': 'Tee', 'type_id': 'configurable', 'status': 1, 'visibility': 4,
            'price': 0, 'updated_at': '2026-11-16 09:00:00',
            'extension_attributes': {'website_ids': [1], 'category_links': [{'category_id': '4', 'position': 0}],
                                     'configurable_product_options': [
                                         {'id': 1, 'attribute_id': '93', 'label': 'Color', 'position': 0,
                                          'values': [{'value_index': 58}, {'value_index': 59}]},
                                         {'id': 2, 'attribute_id': '144', 'label': 'Size', 'position': 1,
                                          'values': [{'value_index': 167}, {'value_index': 168}]}]},
            'custom_attributes': [{'attribute_code': 'url_key', 'value': 'tee'}]}


def child(product_id, sku, color, size, price=15.0):
    return dict(simple_product(product_id, sku, price=price, visibility=1),
                custom_attributes=[{'attribute_code': 'color', 'value': color},
                                   {'attribute_code': 'size', 'value': size}])


def attribute_search(params, body):
    attribute_id = next(v for k, v in params.items() if k.endswith('[value]'))
    return listing([{'93': COLOR, '144': SIZE}[str(attribute_id)]])


@tagged('post_install', '-at_install')
class TestProductImport(MagentoCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.state = 'connected'
        cls.Template = cls.env['om.magento.product.template']

    def _import(self, routes, sku, **kwargs):
        with mock_magento(routes):
            return self.Template._mag_import_product(self.store, sku, **kwargs)

    def test_simple_product_created_or_matched(self):
        binding = self._import({'GET products/TOTE/1': simple_product(10, 'TOTE/1', 'Tote Bag', price=25)}, 'TOTE/1')
        template = binding.product_tmpl_id
        self.assertEqual((template.name, template.default_code, template.list_price), ('Tote Bag', 'TOTE/1', 25.0))
        self.assertTrue(template.is_storable)
        self.assertEqual(binding.variant_ids.stock_item_id, '1010')
        mug = self.env['product.product'].create({'name': 'Mug', 'default_code': 'MUG-1'})
        binding = self._import({'GET products/MUG-1': simple_product(11, 'MUG-1', 'Big Mug')}, 'MUG-1')
        self.assertEqual(binding.variant_ids.product_id, mug, "linked by SKU")
        self.store.product_auto_create = False
        with self.assertRaises(UserError):
            self._import({'GET products/NOPE': simple_product(12, 'NOPE')}, 'NOPE')

    def test_configurable_product(self):
        root = {'id': 1, 'level': 0, 'name': 'Root Catalog', 'children_data': [
            {'id': 2, 'level': 1, 'parent_id': 1, 'name': 'Default Category', 'children_data': [
                {'id': 4, 'level': 2, 'parent_id': 2, 'name': 'Tops', 'children_data': []}]}]}
        with mock_magento({'GET categories': root}):
            self.env['om.magento.category']._mag_import_categories(self.store)
        tops = self.env['om.magento.category']._connector_find(self.store, 4).category_id
        self.assertEqual(tops.complete_name, 'Default Category / Tops')
        routes = {
            'GET products/TEE': configurable(),
            'GET configurable-products/TEE/children': [child(51, 'TEE-RED-S', '58', '167'),
                                                       child(52, 'TEE-BLUE-M', '59', '168')],
            'GET products/attributes': attribute_search,
        }
        binding = self._import(routes, 'TEE')
        template = binding.product_tmpl_id
        self.assertEqual(template.categ_id, tops)
        self.assertEqual(sorted(template.product_variant_ids.mapped('default_code')), ['TEE-BLUE-M', 'TEE-RED-S'],
                         "only the children of Magento exist in Odoo")
        red = binding.variant_ids.filtered(lambda v: v.sku == 'TEE-RED-S')
        self.assertEqual(red.parent_mag_id, '50')
        self.assertEqual(sorted(red.product_id.product_template_attribute_value_ids.mapped('name')), ['Red', 'S'])
        # a child alone is a variant of the configurable product: not imported again
        result = self._import({'GET products/TEE-RED-S': child(51, 'TEE-RED-S', '58', '167')}, 'TEE-RED-S')
        self.assertIsInstance(result, str)

    def test_skipped_types(self):
        result = self._import({'GET products/GIFT': simple_product(30, 'GIFT', type_id='giftcard')}, 'GIFT')
        self.assertIn('not imported', result)
        hidden = simple_product(31, 'HIDDEN', visibility=1)
        self.assertIsInstance(self._import({'GET products/HIDDEN': hidden}, 'HIDDEN'), str)
        self.assertTrue(self._import({'GET products/HIDDEN': hidden}, 'HIDDEN', force=True),
                        "an order line imports it anyway")

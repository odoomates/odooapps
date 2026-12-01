from odoo.tests import tagged

from .common import MagentoCase, mock_magento

PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='
MISSING = (404, {'message': "The product that was requested doesn't exist. Verify the product and try again."})


@tagged('post_install', '-at_install')
class TestProductExport(MagentoCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.state = 'connected'
        cls.Template = cls.env['om.magento.product.template']

    def test_export_simple_product_with_category_and_image(self):
        root = self.env['product.category'].create({'name': 'All'})
        lighting = self.env['product.category'].create({'name': 'Lighting', 'parent_id': root.id})
        lamp = self.env['product.template'].create({
            'name': 'Desk Lamp', 'default_code': 'LAMP-1', 'list_price': 40.0, 'categ_id': lighting.id,
            'is_storable': True, 'image_1920': PNG, 'weight': 1.0})
        saved = lambda params, body: {'id': 300, **body['product'],  # noqa: E731
                                      'extension_attributes': {'stock_item': {'item_id': 900}}}
        with mock_magento({'POST categories': {'id': 40, 'name': 'Lighting'},
                           'GET products/LAMP-1': MISSING, 'POST products': saved,
                           'POST products/LAMP-1/media': 11}) as fake:
            binding = self.Template._mag_export_product(self.store, lamp)
        product = fake.bodies('POST products')[0]['product']
        self.assertEqual((product['sku'], product['type_id'], product['price'], product['status']),
                         ('LAMP-1', 'simple', 40.0, 2), "a new product is disabled until checked in Magento")
        self.assertEqual(product['extension_attributes']['category_links'], [{'category_id': '40', 'position': 0}])
        self.assertEqual(fake.bodies('POST categories')[0]['category']['parent_id'], 2)
        self.assertEqual(fake.bodies('POST products/LAMP-1/media')[0]['entry']['content']['type'], 'image/png')
        self.assertEqual((binding.external_id, binding.variant_ids.stock_item_id, binding.image_entry_id),
                         ('300', '900', '11'))
        # again: updated by its SKU, the unchanged image not sent
        with mock_magento({'GET products/LAMP-1': {'id': 300, 'sku': 'LAMP-1'},
                           'PUT products/LAMP-1': lambda params, body: {'id': 300, **body['product']}}) as fake:
            self.Template._mag_export_product(self.store, lamp)
        self.assertEqual(fake.paths(), ['GET products/LAMP-1', 'PUT products/LAMP-1'])

    def test_export_configurable_product(self):
        color = self.env['product.attribute'].create({'name': 'Shade', 'create_variant': 'always'})
        red, blue = self.env['product.attribute.value'].create(
            [{'name': 'Red', 'attribute_id': color.id}, {'name': 'Blue', 'attribute_id': color.id}])
        shirt = self.env['product.template'].create({
            'name': 'Shirt', 'list_price': 20.0, 'categ_id': self.env['product.category'].create({'name': 'All'}).id,
            'attribute_line_ids': [(0, 0, {'attribute_id': color.id, 'value_ids': [(6, 0, (red | blue).ids)]})]})
        for variant in shirt.product_variant_ids:
            variant.default_code = f'SHIRT-{variant.product_template_attribute_value_ids.name.upper()}'
        self.env['om.magento.attribute'].create({'store_id': self.store.id, 'code': 'color',
                                                 'attribute_id': color.id, 'mag_attribute_id': '93'})
        ids = {'SHIRT-RED': 401, 'SHIRT-BLUE': 402, 'SHIRT': 400}
        routes = {
            'GET products/attributes/color/options': [{'label': ' ', 'value': ''}, {'label': 'Red', 'value': '58'}],
            'POST products/attributes/color/options': 'id_59',
            'GET products/SHIRT-RED': MISSING, 'GET products/SHIRT-BLUE': MISSING, 'GET products/SHIRT': MISSING,
            'POST products': lambda params, body: {'id': ids[body['product']['sku']], **body['product']},
        }
        with mock_magento(routes) as fake:
            binding = self.Template._mag_export_product(self.store, shirt, images=False)
        bodies = {b['product']['sku']: b['product'] for b in fake.bodies('POST products')}
        self.assertEqual(fake.bodies('POST products/attributes/color/options'), [{'option': {'label': 'Blue'}}])
        self.assertIn({'attribute_code': 'color', 'value': '59'}, bodies['SHIRT-BLUE']['custom_attributes'])
        self.assertEqual(bodies['SHIRT-RED']['visibility'], 1, "a child is not visible individually")
        options = bodies['SHIRT']['extension_attributes']['configurable_product_options']
        self.assertEqual(options[0]['attribute_id'], '93')
        self.assertEqual(sorted(v['value_index'] for v in options[0]['values']), [58, 59])
        self.assertEqual(sorted(bodies['SHIRT']['extension_attributes']['configurable_product_links']), [401, 402])
        self.assertEqual(binding.mag_type, 'configurable')
        self.assertEqual(sorted(binding.variant_ids.mapped('sku')), ['SHIRT-BLUE', 'SHIRT-RED'])
        self.assertEqual(set(binding.variant_ids.mapped('parent_mag_id')), {'400'})

    def test_prices_per_website(self):
        with mock_magento({'GET store/websites': [{'id': 1, 'code': 'base', 'name': 'Main'}],
                           'GET store/storeViews': [{'id': 1, 'code': 'default', 'website_id': 1}],
                           'GET store/storeConfigs': []}):
            self.store._mag_import_websites()
        mug = self.env['product.product'].create({'name': 'Mug', 'default_code': 'MUG-1', 'list_price': 10.0})
        template = self.Template.create({'store_id': self.store.id, 'external_id': '10', 'sku': 'MUG-1',
                                         'product_tmpl_id': mug.product_tmpl_id.id})
        self.env['om.magento.product'].create({'store_id': self.store.id, 'external_id': '10', 'sku': 'MUG-1',
                                               'product_id': mug.id, 'template_binding_id': template.id})
        euro = self.env['product.pricelist'].create({'name': 'Website', 'item_ids': [(0, 0, {
            'compute_price': 'fixed', 'fixed_price': 12.5, 'applied_on': '0_product_variant', 'product_id': mug.id})]})
        self.store.website_ids.pricelist_id = euro
        job = self.store._connector_enqueue('_connector_job_mag_export_prices')
        with mock_magento({'POST products/base-prices': []}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('POST products/base-prices'), [{'prices': [
            {'sku': 'MUG-1', 'price': 10.0, 'store_id': 0}, {'sku': 'MUG-1', 'store_id': 1, 'price': 12.5}]}])

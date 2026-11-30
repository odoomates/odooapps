from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import BASE, MagentoCase, mock_magento

WEBSITES = [{'id': 0, 'code': 'admin', 'name': 'Admin'}, {'id': 1, 'code': 'base', 'name': 'Main Website'}]
VIEWS = [{'id': 0, 'code': 'admin', 'name': 'Admin', 'website_id': 0},
         {'id': 1, 'code': 'default', 'name': 'Default Store View', 'website_id': 1, 'is_active': 1},
         {'id': 2, 'code': 'fr', 'name': 'French', 'website_id': 1, 'is_active': 1}]
CONFIGS = [{'id': 1, 'code': 'default', 'base_currency_code': 'EUR', 'weight_unit': 'lbs',
            'timezone': 'Europe/Paris'}]


def connect_routes(**extra):
    return {'GET store/websites': WEBSITES, 'GET store/storeViews': VIEWS, 'GET store/storeConfigs': CONFIGS,
            **extra}


@tagged('post_install', '-at_install')
class TestStore(MagentoCase):

    def test_store_defaults(self):
        self.assertEqual(self.store.base_url, BASE)
        self.assertEqual(self.store.store_code, 'all')
        self.assertTrue(self.store.workflow_id)
        self.assertEqual(sorted(self.store.order_status_ids.mapped('code')), ['complete', 'pending', 'processing'])
        self.assertTrue(self.store.sudo().access_token_encrypted.startswith('enc1:'))
        self.assertEqual(self.store.sudo().access_token, 'tok_test')
        self.store.base_url = 'https://Shop.example.com/rest/default/V1/'
        self.assertEqual(self.store.base_url, BASE, "the address of the API gives the address of the store")
        with self.assertRaises(ValidationError):
            self.store.base_url = 'http://insecure.example.com'

    def test_connect(self):
        with mock_magento(connect_routes()) as fake:
            self.store.action_mag_connect()
        self.assertEqual(self.store.state, 'connected')
        self.assertEqual(fake.calls[0][4]['Authorization'], 'Bearer tok_test')
        self.assertTrue(fake.calls[0][0:2] == ('GET', 'store/websites'))
        self.assertEqual(self.store.website_ids.mapped('name'), ['Main Website'], "not the admin website")
        self.assertEqual(sorted(self.store.storeview_ids.mapped('code')), ['default', 'fr'])
        self.assertEqual(self.store.base_currency_id.name, 'EUR')
        self.assertEqual(self.store.weight_unit, 'lbs')
        self.assertIn('/rest/all/V1/', self.store._mag_client().url('orders'))

    def test_wrong_token(self):
        refused = (401, {'message': "The consumer isn't authorized to access %resources.",
                         'parameters': {'resources': 'Magento_Backend::store'}})
        with mock_magento(connect_routes(**{'GET store/websites': refused})):
            self.store.action_mag_connect()
        self.assertEqual(self.store.state, 'error')
        self.assertIn('Magento_Backend::store', self.store.last_error, "the placeholders are filled")

    def test_setup_wizard(self):
        wizard = self.env['om.magento.setup.wizard'].create({
            'base_url': 'https://wizard.example.com', 'access_token': 'tok_wizard'})
        with mock_magento(connect_routes()):
            wizard.action_connect()
        store = wizard.store_id
        self.assertEqual(store.state, 'connected')
        self.assertEqual(wizard.website_id, store.website_ids, "the only website is chosen")
        wizard.write({'stock_api': 'msi', 'msi_source_code': 'eu', 'tax_included': True})
        wizard.action_settings()
        self.assertEqual((store.stock_api, store.msi_source_code, store.website_id), ('msi', 'eu', store.website_ids))
        self.assertTrue(store.tax_included)
        wizard.action_finish()
        methods = self.env['om.connector.job'].search(store._connector_job_domain()).mapped('method_name')
        self.assertEqual(sorted(methods), sorted([
            '_connector_job_mag_import_categories', '_connector_job_mag_fetch_products',
            '_connector_job_mag_fetch_orders', '_connector_job_mag_export_stock']))

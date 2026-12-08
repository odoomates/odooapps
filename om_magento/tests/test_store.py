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
        self.assertTrue(store.setup_pending, "nothing runs on schedule before the end of the wizard")
        self.assertFalse(self.env['om.magento.store']._mag_connected() & store)
        self.assertEqual(wizard.website_id, store.website_ids, "the only website is chosen")
        wizard.write({'stock_api': 'msi', 'msi_source_code': 'eu', 'tax_included': True})
        wizard.action_settings()
        self.assertEqual((store.stock_api, store.msi_source_code, store.website_id), ('msi', 'eu', store.website_ids))
        self.assertTrue(store.tax_included)
        wizard.action_finish()
        self.assertFalse(store.setup_pending)
        self.assertEqual((store.stock_export, store.customer_auto_import), (False, False), "the choices of the wizard")
        methods = self.env['om.connector.job'].search(store._connector_job_domain()).mapped('method_name')
        self.assertEqual(sorted(methods), sorted([
            '_connector_job_mag_import_categories', '_connector_job_mag_fetch_products',
            '_connector_job_mag_fetch_orders']))


@tagged('post_install', '-at_install')
class TestJobKindsAndProblems(MagentoCase):
    """ The kinds of the jobs of the store (Jobs dashboard and filters) and the reasons of their
    failures (Problems), with the fix of an unmapped product. """

    def test_job_kinds_and_problems(self):
        def job(method):
            return self.store._connector_enqueue(f'_connector_job_mag_{method}', dedupe_key=method)

        self.assertEqual({method: job(method).kind for method in (
            'import_order', 'export_stock', 'import_product', 'import_customer', 'refund')}, {
            'import_order': 'order', 'export_stock': 'stock', 'import_product': 'product',
            'import_customer': 'customer', 'refund': 'refund'})
        failed = job('import_order')
        for error, problem in (("The product SKU-9 is not mapped", 'product'),
                               ("No tax account on the tax 20%", 'tax'),
                               ("The country XX is unknown", 'address'),
                               ("Something else", 'other')):
            failed.write({'state': 'pending', 'problem': False})
            failed._failed(1, error, retry=False)
            self.assertEqual((failed.state, failed.problem), ('failed', problem), error)
        failed.write({'state': 'pending'})
        failed._failed(1, "The product SKU-9 is not mapped", retry=False)
        action = failed.action_fix()
        self.assertEqual((action['res_model'], action['domain']), ('om.magento.product.template', [('store_id', '=', self.store.id)]))
        failed._failed(1, "The country XX is unknown", retry=False)
        self.assertEqual(failed.action_fix()['res_model'], self.store._name, "else the store")

    def test_migration_computes_kind_and_connector(self):
        """ The jobs queued before the update get their connector and kind, and those failed their
        reason, once every connector is loaded (the end of the update). """
        import importlib.util

        from odoo.tools.misc import file_path

        job = self.store._connector_enqueue('_connector_job_mag_export_stock')
        job.write({'state': 'failed', 'error': "The product SKU-9 is not mapped"})
        self.env.flush_all()
        self.env.cr.execute("UPDATE om_connector_job SET kind = 'other', connector = backend_model, problem = NULL "
                            "WHERE id = %s", [job.id])
        self.env.invalidate_all()
        self.assertEqual((job.kind, job.connector), ('other', 'om.magento.store'), "as an update leaves them")
        spec = importlib.util.spec_from_file_location(
            'end_migrate', file_path('om_connector_base/migrations/1.1.2/end-migrate.py'))
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        script.migrate(self.env.cr, '20.0.1.1.1')
        self.env.invalidate_all()
        self.assertEqual((job.kind, job.connector, job.problem), ('stock', self.store._description, 'product'))

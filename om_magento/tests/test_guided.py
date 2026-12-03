from datetime import date, datetime

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import BASE, MagentoCase, filters_of, listing, mock_magento
from .test_store import connect_routes

REFUSED = (401, {'message': "The consumer isn't authorized to access %resources.",
                 'parameters': {'resources': 'Magento_Backend::store'}})
READS = ['store/storeConfigs', 'orders', 'invoices', 'creditmemos', 'products', 'customers/search',
         'products/attributes', 'inventory/sources']


def token_routes(refused=(), **extra):
    """ Every read of the live check answered, those of ``refused`` refused. """
    routes = {f'GET {path}': REFUSED if path in refused else (
        [] if path == 'store/storeConfigs' else listing([])) for path in READS}
    routes.update(extra)
    return routes


@tagged('post_install', '-at_install')
class TestGuidedConnection(MagentoCase):
    """ The guided connection: what Magento says of the address and of the token, at once. """

    def _wizard(self, **values):
        return self.env['om.magento.setup.wizard'].create({'base_url': BASE, **values})

    def test_store_checks(self):
        wizard = self._wizard()
        with mock_magento({'GET store/storeConfigs': REFUSED}) as fake:
            wizard._onchange_base_url()
        self.assertIn('Magento 2 REST API found at https://shop.example.com/rest/all/V1/', wizard.store_check)
        self.assertNotIn('Authorization', fake.calls[0][4], "no token yet")
        self.assertEqual(wizard.api_url, 'https://shop.example.com/rest/all/V1/')
        no_route = (404, {'message': 'Request does not match any route.'})
        with mock_magento({'GET store/storeConfigs': no_route}):
            wizard._onchange_base_url()
        self.assertIn('No Magento 2 REST API at https://shop.example.com', wizard.store_check)
        with mock_magento({'GET store/storeConfigs': (200, '<html>a shop</html>')}):
            wizard._onchange_base_url()
        self.assertIn('No Magento 2 REST API', wizard.store_check, "a page that is not JSON")
        wizard.base_url = 'http://shop.example.com'
        wizard._onchange_base_url()
        self.assertIn('is not an https address', wizard.store_check)

    def test_token_checks(self):
        wizard = self._wizard(access_token='tok_good')
        with mock_magento(token_routes()) as fake:
            wizard._onchange_credentials()
        self.assertIn('Token accepted', wizard.connection_check)
        self.assertIn('Every resource Odoo reads is allowed', wizard.connection_check)
        self.assertEqual(set(fake.paths()), {f'GET {path}' for path in READS}, "reads only")
        self.assertEqual(fake.calls[1][4]['Authorization'], 'Bearer tok_good')
        self.assertEqual(fake.params('GET orders')[0]['searchCriteria[pageSize]'], 1)

        # a token refused everywhere: wrong token, inactive integration, or the bearer setting of 2.4.4
        with mock_magento(token_routes(refused=READS)):
            wizard._onchange_credentials()
        self.assertIn('Magento refuses this token', wizard.connection_check)
        self.assertIn('Allow OAuth Access Tokens to be used as standalone Bearer tokens', wizard.connection_check)

        # resources missing: named as the tree of Magento names them
        with mock_magento(token_routes(refused=['invoices', 'customers/search'])):
            wizard._onchange_credentials()
        check = wizard.connection_check
        self.assertIn('The token may not use', check)
        self.assertIn('Sales › Operations › Invoices', check)
        self.assertIn('Customers', check)
        self.assertIn('Reauthorize', check)
        self.assertIn('text-danger', check)

        # no Multi-Source Inventory: a warning, not a failure
        no_msi = (404, {'message': 'Request does not match any route.'})
        with mock_magento(token_routes(**{'GET inventory/sources': no_msi})):
            wizard._onchange_credentials()
        self.assertIn('Every resource Odoo reads is allowed', wizard.connection_check)
        self.assertIn('has no Multi-Source Inventory', wizard.connection_check)

    def test_steps_and_connect(self):
        wizard = self._wizard(base_url='https://new.example.com', access_token='tok_wizard')
        wizard.action_store_given()
        self.assertEqual(wizard.step, 'method')
        wizard.action_method_chosen()
        self.assertEqual(wizard.step, 'integration')
        self.assertIn('Sales › Operations › Orders › Actions › Ship', wizard.resources_lines)
        self.assertIn('Stores › Settings › All Stores', wizard.resources_html)
        wizard.action_integration_ready()
        self.assertEqual(wizard.step, 'credentials')
        with mock_magento(connect_routes()):
            wizard.action_connect()
        self.assertEqual((wizard.step, wizard.store_id.state), ('settings', 'connected'))
        admin = self._wizard(base_url='https://other.example.com', auth_method='admin')
        admin.action_store_given()
        admin.action_method_chosen()
        self.assertEqual(admin.step, 'credentials', "no integration page for an admin user")
        admin.action_back()
        self.assertEqual(admin.step, 'method')


@tagged('post_install', '-at_install')
class TestRunOperation(MagentoCase):
    """ The Run an Operation wizard of the connector engine, on a Magento store. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.write({'state': 'connected', 'order_import_from': datetime(2026, 9, 1),
                         'order_cursor': datetime(2026, 11, 30, 8, 0), 'order_last_sync': datetime(2026, 11, 30, 8, 5),
                         'product_cursor': datetime(2026, 11, 29, 3, 0),
                         'customer_cursor': datetime(2026, 11, 28, 3, 0)})
        cls.Job = cls.env['om.connector.job']
        cls.cursors = ['order_cursor', 'order_last_sync', 'order_import_from', 'product_cursor', 'product_last_sync',
                       'customer_cursor', 'customer_last_sync', 'stock_last_sync', 'price_last_sync']

    def _wizard(self, user=None):
        Wizard = self.env['om.connector.operation.wizard']
        if user:
            Wizard = Wizard.with_user(user)
        action = Wizard.with_context(active_model=self.store._name, active_id=self.store.id)._action_open(
            self.store._name)
        return Wizard.browse(action['res_id'])

    def _run(self, wizard, key, tz='UTC', **values):
        wizard.write({'operation_id': wizard.line_ids.filtered(lambda l: l.key == key).id, **values})
        return wizard.with_context(tz=tz).action_run()

    def test_operations_listed(self):
        wizard = self._wizard()
        self.assertEqual(wizard.line_ids.mapped('key'), [
            'test_connection', 'import_orders', 'import_customers', 'import_products', 'import_categories',
            'import_stock', 'export_stock', 'export_prices', 'import_websites', 'link_records'])
        self.assertEqual(wizard.line_ids.filtered('supports_range').mapped('key'),
                         ['import_orders', 'import_customers', 'import_products'])
        self.assertTrue(all(wizard.line_ids.mapped('help')))
        action = self.store.action_mag_run_operation()
        self.assertEqual((action['res_model'], action['target']), ('om.connector.operation.wizard', 'new'))

    def test_test_connection(self):
        self.store.state = 'error'
        wizard = self._wizard()
        with mock_magento(token_routes()):
            self._run(wizard, 'test_connection')
        self.assertEqual(wizard.result_state, 'success')
        self.assertIn('Magento 2 REST API found', wizard.result_message)
        self.assertIn('Token accepted', wizard.result_message)
        self.assertEqual(self.store.state, 'error', "a test writes nothing on the store")
        wizard.action_run_another()
        with mock_magento(token_routes(refused=['orders'])):
            self._run(wizard, 'test_connection')
        self.assertEqual(wizard.result_state, 'failure')
        self.assertIn('Sales › Operations › Orders › Actions › View', wizard.result_message)

    def test_link_records_opens_its_wizard(self):
        wizard = self._wizard()
        action = self._run(wizard, 'link_records')
        self.assertEqual(action['res_model'], 'om.connector.link.wizard')
        link = self.env['om.connector.link.wizard'].browse(action['res_id'])
        self.assertEqual((link.backend_model, link.backend_id), (self.store._name, self.store.id))

    def test_import_orders_range(self):
        before = self.store.read(self.cursors)[0]
        self.env['sale.order'].create({'partner_id': self.env.user.partner_id.id, 'mag_store_id': self.store.id,
                                       'mag_order_id': '3'})
        orders = [{'entity_id': 1, 'increment_id': '0001', 'status': 'processing'},
                  {'entity_id': 2, 'increment_id': '0002', 'status': 'pending_payment'},
                  {'entity_id': 3, 'increment_id': '0003', 'status': 'canceled'},
                  {'entity_id': 4, 'increment_id': '0004', 'status': 'complete', 'created_at': '2026-08-01 10:00:00'}]
        wizard = self._wizard()
        with mock_magento({'GET orders': listing(orders)}) as fake:
            self._run(wizard, 'import_orders', date_from=date(2026, 10, 1), date_to=date(2026, 10, 15),
                      date_field='created')
        params = fake.params('GET orders')[0]
        keys = [k for k in params if k.startswith('searchCriteria[filter_groups]') and k.endswith('[field]')]
        groups = sorted((params[k], params[k.replace('[field]', '[value]')],
                         params[k.replace('[field]', '[condition_type]')]) for k in keys)
        self.assertEqual(groups, [('created_at', '2026-10-01 00:00:00', 'gteq'),
                                  ('created_at', '2026-10-15 23:59:59', 'lteq')])
        self.assertEqual(params['searchCriteria[sortOrders][0][field]'], 'created_at')
        self.assertEqual(wizard.job_ids.mapped('dedupe_key'), ['order:1', 'order:3', 'order:4'],
                         "a status to import, or an order imported before; the range wins over Import Orders From")
        self.assertEqual(set(wizard.job_ids.mapped('method_name')), {'_connector_job_mag_import_order'})
        self.assertEqual(self.store.read(self.cursors)[0], before, "a range moves no cursor")

        wizard.action_run_another()
        with mock_magento({'GET orders': listing([])}) as fake:
            self._run(wizard, 'import_orders', tz='Europe/Paris', date_field='updated')
        self.assertEqual(filters_of(fake.params('GET orders')[0])['updated_at'][1], 'lteq')
        self.assertEqual(self.store.read(self.cursors)[0], before)

        # the scheduled import still starts from its cursor
        fetch = self.store._connector_enqueue('_connector_job_mag_fetch_orders')
        with mock_magento({'GET orders': listing([])}) as fake:
            fetch._run()
        self.assertEqual(filters_of(fake.params('GET orders')[0])['updated_at'], ('2026-11-30 08:00:00', 'gteq'))

    def test_import_products_and_customers_range(self):
        before = self.store.read(self.cursors)[0]
        wizard = self._wizard()
        products = [{'id': 7, 'sku': 'MUG', 'name': 'Mug', 'type_id': 'simple', 'updated_at': '2026-10-02 10:00:00'}]
        with mock_magento({'GET products': listing(products)}) as fake:
            self._run(wizard, 'import_products', date_from=date(2026, 10, 1))
        self.assertEqual(filters_of(fake.params('GET products')[0]), {'updated_at': ('2026-10-01 00:00:00', 'gteq')})
        self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.dedupe_key, wizard.job_ids.payload['sku']),
                         ('_connector_job_mag_import_product', 'product:7', 'MUG'))
        wizard.action_run_another()
        with mock_magento({'GET customers/search': listing([{'id': 5, 'email': 'a@example.com'}])}) as fake:
            self._run(wizard, 'import_customers', date_to=date(2026, 10, 31), date_field='created')
        self.assertEqual(filters_of(fake.params('GET customers/search')[0]),
                         {'created_at': ('2026-10-31 23:59:59', 'lteq')})
        self.assertEqual(wizard.job_ids.dedupe_key, 'customer:5')
        self.assertEqual(self.store.read(self.cursors)[0], before)

    def test_without_range_send_stock_and_prices(self):
        wizard = self._wizard()
        for key, method, payload in (
                ('import_orders', '_connector_job_mag_fetch_orders', {}),
                ('import_customers', '_connector_job_mag_fetch_customers', {'full': True}),
                ('import_products', '_connector_job_mag_fetch_products', {'full': True}),
                ('import_categories', '_connector_job_mag_import_categories', {}),
                ('import_stock', '_connector_job_mag_import_stock', {}),
                ('export_stock', '_connector_job_mag_export_stock', {'full': True}),
                ('export_prices', '_connector_job_mag_export_prices', {})):
            self._run(wizard, key)
            self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.payload or {}), (method, payload), key)
            wizard.action_run_another()
        self.assertEqual(self.Job.search_count(self.store._connector_job_domain()), 7)

    def test_import_websites(self):
        wizard = self._wizard()
        with mock_magento(connect_routes()):
            self._run(wizard, 'import_websites')
        self.assertEqual(wizard.result_state, 'success')
        self.assertIn('1 website(s), 2 store view(s)', wizard.result_message)

    def test_access(self):
        nobody = new_test_user(self.env, 'mag_op_nobody', groups='om_connector_base.group_om_connector_user')
        with self.assertRaises(AccessError):
            self._wizard(nobody)
        user = new_test_user(self.env, 'mag_op_user', groups='om_magento.group_om_magento_user')
        wizard = self._wizard(user)
        keys = wizard.line_ids.mapped('key')
        self.assertNotIn('test_connection', keys)
        self.assertNotIn('link_records', keys, "linking records is for the administrators")
        self._run(wizard, 'export_prices')
        self.assertEqual(wizard.job_ids.method_name, '_connector_job_mag_export_prices')

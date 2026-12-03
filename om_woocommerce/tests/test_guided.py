from datetime import date, datetime

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import INDEX, SITE, WooCase, mock_woo

STATUS = {'environment': {'version': '9.4.2', 'wp_version': '6.7.1'}}
REFUSED = (401, {'code': 'woocommerce_rest_cannot_view', 'message': 'Sorry, you cannot list resources.'})
READ_ONLY = (401, {'code': 'woocommerce_rest_authentication_error',
                   'message': 'The API key provided does not have write permissions.'})


def key_routes(**extra):
    return {
        'GET /': INDEX,
        'GET settings/general/woocommerce_currency': {'id': 'woocommerce_currency', 'value': 'EUR'},
        'POST products/batch': [],
        'GET system_status': STATUS,
        **extra,
    }


@tagged('post_install', '-at_install')
class TestGuidedConnection(WooCase):
    """ The guided connection: what WooCommerce says of the site and of the key, at once. """

    def _wizard(self, **values):
        return self.env['om.woocommerce.setup.wizard'].create({'site_url': SITE, **values})

    def test_site_checks(self):
        wizard = self._wizard()
        with mock_woo({'GET /': INDEX}):
            wizard._onchange_site_url()
        self.assertIn('WooCommerce found on Demo Shop', wizard.site_check)
        self.assertFalse(wizard.rest_route)

        # plain permalinks: found through ?rest_route=
        with mock_woo({'GET /': lambda params, body: INDEX if 'rest_route' in params else (404, '<html/>')}):
            wizard._onchange_site_url()
        self.assertIn('permalinks of the site are Plain', wizard.site_check)
        self.assertTrue(wizard.rest_route)

        # WordPress without WooCommerce, no WordPress, no https
        with mock_woo({'GET /': dict(INDEX, namespaces=['oembed/1.0', 'wp/v2'])}):
            wizard._onchange_site_url()
        self.assertIn('has no WooCommerce', wizard.site_check)
        with mock_woo({'GET /': (404, '<html>Not found</html>')}):
            wizard._onchange_site_url()
        self.assertIn('No WordPress REST API at https://shop.example.com', wizard.site_check)
        wizard.site_url = 'http://shop.example.com'
        wizard._onchange_site_url()
        self.assertIn('is not an https address', wizard.site_check)

    def test_key_checks(self):
        wizard = self._wizard(consumer_key='ck_good', consumer_secret='cs_good')
        with mock_woo(key_routes()) as fake:
            wizard._onchange_credentials()
        check = wizard.connection_check
        self.assertIn('Key accepted, with the read permission', check)
        self.assertIn('The key has the write permission', check)
        self.assertIn('WooCommerce 9.4.2 on WordPress 6.7.1', check)
        self.assertEqual(fake.bodies('POST products/batch'), [{}], "an empty batch: nothing written")
        self.assertEqual(fake.calls[-1][2]['_fields'], 'environment.version,environment.wp_version')
        self.assertFalse(wizard.query_auth)

        # a Read only key
        with mock_woo(key_routes(**{'POST products/batch': READ_ONLY})):
            wizard._onchange_credentials()
        self.assertIn('The key has no write permission', wizard.connection_check)
        self.assertIn('Read/Write', wizard.connection_check)

        # a wrong key (a guest for WooCommerce), a wrong secret
        wizard.consumer_key = 'oops'
        with mock_woo(key_routes(**{'GET settings/general/woocommerce_currency': REFUSED})) as fake:
            wizard._onchange_credentials()
        self.assertIn('did not let this key read the settings', wizard.connection_check)
        self.assertIn('starts with ck_', wizard.connection_check)
        self.assertNotIn('POST products/batch', fake.paths(), "no write check with a key refused")
        secret_refused = (401, {'code': 'woocommerce_rest_authentication_error',
                                'message': 'Consumer secret is invalid.'})
        with mock_woo(key_routes(**{'GET settings/general/woocommerce_currency': secret_refused})):
            wizard._onchange_credentials()
        self.assertIn('refuses the consumer secret', wizard.connection_check)

    def test_header_dropped_key_in_the_address(self):
        wizard = self._wizard(consumer_key='ck_good', consumer_secret='cs_good')

        def settings(params, body):
            return {'value': 'EUR'} if params.get('consumer_key') == 'ck_good' else REFUSED

        with mock_woo(key_routes(**{'GET settings/general/woocommerce_currency': settings})):
            wizard._onchange_credentials()
        self.assertTrue(wizard.query_auth)
        self.assertIn('drops the Authorization header', wizard.connection_check)

    def test_steps_and_connect(self):
        wizard = self._wizard(site_url='https://new.example.com', webhook_base_url=False)
        wizard.action_store_given()
        self.assertEqual(wizard.step, 'method')
        self.assertIn('o_om_woocommerce_stepper_current', wizard.progress)
        wizard.action_method_chosen()
        self.assertEqual(wizard.step, 'key')
        self.assertIn('section=keys&create-key=1', wizard.keys_url)
        wizard.action_key_ready()
        self.assertEqual(wizard.step, 'credentials')
        wizard.write({'consumer_key': 'ck_new', 'consumer_secret': 'cs_new', 'query_auth': True})
        routes = key_routes(**{'GET settings/products/woocommerce_weight_unit': {'value': 'kg'}})
        with mock_woo(routes):
            wizard.action_connect()
        store = wizard.store_id
        self.assertEqual((store.state, wizard.step), ('connected', 'webhooks'))
        self.assertTrue(store.query_auth, "the key goes in the address, as found by the check")
        wizard.action_webhooks()
        self.assertEqual(wizard.step, 'settings')
        wizard.action_back()
        self.assertEqual(wizard.step, 'webhooks')

        # the approval in WordPress skips the key pages
        other = self._wizard(site_url='https://other.example.com', auth_method='authorize',
                             webhook_base_url='https://odoo.example.com')
        other.action_store_given()
        other.action_method_chosen()
        self.assertEqual(other.step, 'webhooks')
        other.action_webhooks()
        self.assertEqual((other.step, other.store_id.state), ('settings', 'draft'))


@tagged('post_install', '-at_install')
class TestRunOperation(WooCase):
    """ The Run an Operation wizard of the connector engine, on a WooCommerce store. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.write({'state': 'connected', 'order_import_from': datetime(2026, 9, 1),
                         'order_last_sync': datetime(2026, 11, 30, 8, 0),
                         'product_last_sync': datetime(2026, 11, 29, 3, 0),
                         'customer_last_sync': datetime(2026, 11, 28, 3, 0)})
        cls.Job = cls.env['om.connector.job']
        cls.cursors = ['order_last_sync', 'order_import_from', 'product_last_sync', 'customer_last_sync',
                       'stock_last_sync', 'price_last_sync']

    def _wizard(self, user=None):
        Wizard = self.env['om.connector.operation.wizard']
        if user:
            Wizard = Wizard.with_user(user)
        action = Wizard.with_context(active_model=self.store._name, active_id=self.store.id)._action_open(
            self.store._name)
        return Wizard.browse(action['res_id'])

    def _run(self, wizard, key, tz='UTC', **values):
        wizard.write({'operation_id': wizard.line_ids.filtered(lambda l: l.key == key).id, **values})
        wizard.with_context(tz=tz).action_run()
        return wizard

    def test_operations_listed(self):
        wizard = self._wizard()
        self.assertEqual((wizard.step, wizard.backend_ref), ('operation', self.store))
        self.assertEqual(wizard.line_ids.mapped('key'), [
            'test_connection', 'import_orders', 'import_customers', 'import_products', 'import_coupons',
            'import_stock', 'export_stock', 'export_prices', 'sync_webhooks'])
        self.assertEqual(wizard.line_ids.filtered('supports_range').mapped('key'),
                         ['import_orders', 'import_customers', 'import_products'])
        self.assertTrue(all(wizard.line_ids.mapped('help')))
        action = self.store.action_woo_run_operation()
        self.assertEqual((action['res_model'], action['target']), ('om.connector.operation.wizard', 'new'))

    def test_test_connection(self):
        self.store.state = 'error'
        wizard = self._wizard()
        with mock_woo(key_routes()):
            self._run(wizard, 'test_connection')
        self.assertEqual(wizard.result_state, 'success')
        self.assertIn('WooCommerce found on Demo Shop', wizard.result_message)
        self.assertIn('The key has the write permission', wizard.result_message)
        self.assertEqual(self.store.state, 'error', "a test writes nothing on the store")
        wizard.action_run_another()
        with mock_woo(key_routes(**{'GET settings/general/woocommerce_currency': REFUSED})):
            self._run(wizard, 'test_connection')
        self.assertEqual(wizard.result_state, 'failure')

    def test_import_orders_range(self):
        before = self.store.read(self.cursors)[0]
        self.env['sale.order'].create({'partner_id': self.env.user.partner_id.id, 'woo_store_id': self.store.id,
                                       'woo_order_id': '3'})
        orders = [{'id': 1, 'number': '1', 'status': 'processing'}, {'id': 2, 'number': '2', 'status': 'pending'},
                  {'id': 3, 'number': '3', 'status': 'cancelled'}]
        wizard = self._wizard()
        with mock_woo({'GET orders': orders}) as fake:
            self._run(wizard, 'import_orders', date_from=date(2026, 10, 1), date_to=date(2026, 10, 15),
                      date_field='created')
        params = fake.calls[0][2]
        self.assertEqual((params['after'], params['before'], params['dates_are_gmt'], params['status']),
                         ('2026-10-01T00:00:00', '2026-10-15T23:59:59', 'true', 'any'))
        self.assertNotIn('modified_after', params)
        self.assertEqual(wizard.job_ids.mapped('dedupe_key'), ['order:1', 'order:3'],
                         "a status to import, or an order imported before")
        self.assertEqual(set(wizard.job_ids.mapped('method_name')), {'_connector_job_woo_import_order'})
        self.assertEqual(self.store.read(self.cursors)[0], before, "a range moves no cursor")

        wizard.action_run_another()
        with mock_woo({'GET orders': []}) as fake:
            self._run(wizard, 'import_orders', tz='Europe/Brussels', date_field='updated')
        params = fake.calls[0][2]
        self.assertEqual((params['modified_after'], params['modified_before']),
                         ('2026-09-30T22:00:00', '2026-10-15T21:59:59'))
        self.assertEqual(self.store.read(self.cursors)[0], before)

        # the scheduled import still starts from its cursor
        fetch = self.store._connector_enqueue('_connector_job_woo_fetch_orders')
        with mock_woo({'GET orders': []}) as fake:
            fetch._run()
        self.assertEqual(fake.calls[0][2]['modified_after'], '2026-11-30T07:50:00')

    def test_import_products_and_customers_range(self):
        before = self.store.read(self.cursors)[0]
        wizard = self._wizard()
        with mock_woo({'GET products': [{'id': 7, 'name': 'Mug', 'type': 'simple'}]}) as fake:
            self._run(wizard, 'import_products', date_from=date(2026, 10, 1))
        self.assertEqual(fake.calls[0][2]['modified_after'], '2026-10-01T00:00:00')
        self.assertNotIn('modified_before', fake.calls[0][2])
        self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.dedupe_key),
                         ('_connector_job_woo_import_product', 'product:7'))
        customers = [
            {'id': 1, 'email': 'a@example.com', 'date_created_gmt': '2026-09-01T10:00:00',
             'date_modified_gmt': '2026-10-05T10:00:00'},
            {'id': 2, 'email': 'b@example.com', 'date_created_gmt': '2026-10-03T10:00:00',
             'date_modified_gmt': '2026-10-03T10:00:00'},
            {'id': 3, 'email': 'c@example.com', 'date_created_gmt': '2026-11-03T10:00:00',
             'date_modified_gmt': '2026-11-03T10:00:00'},
        ]
        wizard.action_run_another()
        with mock_woo({'GET customers': customers}):
            self._run(wizard, 'import_customers', date_from=date(2026, 10, 1), date_to=date(2026, 10, 31),
                      date_field='created')
        self.assertEqual(wizard.job_ids.mapped('dedupe_key'), ['customer:2'])
        wizard.action_run_another()
        with mock_woo({'GET customers': customers}):
            self._run(wizard, 'import_customers', date_from=date(2026, 10, 1), date_to=date(2026, 10, 31),
                      date_field='updated')
        self.assertEqual(sorted(wizard.job_ids.mapped('dedupe_key')), ['customer:1', 'customer:2'])
        self.assertEqual(self.store.read(self.cursors)[0], before)

    def test_without_range_send_stock_and_prices(self):
        wizard = self._wizard()
        for key, method, payload in (
                ('import_orders', '_connector_job_woo_fetch_orders', {}),
                ('import_products', '_connector_job_woo_fetch_products', {'full': True}),
                ('import_coupons', '_connector_job_woo_fetch_coupons', {}),
                ('import_stock', '_connector_job_woo_import_stock', {}),
                ('export_stock', '_connector_job_woo_export_stock', {'full': True}),
                ('export_prices', '_connector_job_woo_export_prices', {})):
            self._run(wizard, key)
            self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.payload or {}), (method, payload), key)
            self.assertEqual(wizard.result_state, 'queued')
            wizard.action_run_another()
        self.assertEqual(self.Job.search_count(self.store._connector_job_domain()), 6)

    def test_access(self):
        nobody = new_test_user(self.env, 'woo_op_nobody', groups='om_connector_base.group_om_connector_user')
        with self.assertRaises(AccessError):
            self._wizard(nobody)
        user = new_test_user(self.env, 'woo_op_user', groups='om_woocommerce.group_om_woocommerce_user')
        wizard = self._wizard(user)
        self.assertNotIn('test_connection', wizard.line_ids.mapped('key'), "for the administrators")
        self.assertNotIn('sync_webhooks', wizard.line_ids.mapped('key'))
        self._run(wizard, 'export_prices')
        self.assertEqual(wizard.job_ids.method_name, '_connector_job_woo_export_prices')
        test = self.env['om.connector.operation.wizard.line'].create({
            'wizard_id': wizard.id, 'key': 'test_connection', 'name': 'Test Connection'})
        wizard.action_run_another()
        wizard.operation_id = test
        with self.assertRaises(AccessError):
            wizard.with_user(user).action_run()

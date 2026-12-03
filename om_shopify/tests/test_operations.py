from datetime import date, datetime

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.om_shopify.tools.client import DEFAULT_SCOPES

from .common import SHOP_ANSWER, ShopifyCase, mock_shopify


def _ids(kind, nodes):
    return {'data': {kind: {'nodes': nodes, 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}


@tagged('post_install', '-at_install')
class TestRunOperation(ShopifyCase):
    """ The Run an Operation wizard of the connector engine, on a Shopify store. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.write({'state': 'connected', 'order_import_from': datetime(2026, 9, 1),
                         'order_last_sync': datetime(2026, 11, 30, 8, 0), 'payout_journal_id': False})
        cls.Job = cls.env['om.connector.job']

    def _wizard(self, user=None):
        Wizard = self.env['om.connector.operation.wizard']
        if user:
            Wizard = Wizard.with_user(user)
        action = Wizard.with_context(active_model='om.shopify.store', active_id=self.store.id)._action_open(
            'om.shopify.store')
        return Wizard.browse(action['res_id'])

    def _run(self, wizard, key, tz='UTC', **values):
        wizard.write({'operation_id': wizard.line_ids.filtered(lambda l: l.key == key).id, **values})
        wizard.with_context(tz=tz).action_run()
        return wizard

    def test_operations_listed(self):
        wizard = self._wizard()
        self.assertEqual(wizard.step, 'operation')
        self.assertEqual(wizard.backend_ref, self.store)
        self.assertEqual(wizard.line_ids.mapped('key'), [
            'test_connection', 'import_orders', 'import_customers', 'import_products', 'import_stock',
            'export_stock', 'export_prices', 'import_payouts'])
        ranged = wizard.line_ids.filtered('supports_range').mapped('key')
        self.assertEqual(ranged, ['import_orders', 'import_customers', 'import_products'])
        self.assertTrue(all(wizard.line_ids.mapped('help')), "each operation has a one-line help")

    def test_test_connection(self):
        scopes = {'data': {'currentAppInstallation': {'accessScopes': [
            {'handle': scope} for scope in DEFAULT_SCOPES.split(',')]}}}
        self.store.state = 'error'
        wizard = self._wizard()
        with mock_shopify({'OmShopifyShop': SHOP_ANSWER, 'OmShopifyAccessScopes': scopes}):
            self._run(wizard, 'test_connection')
        self.assertEqual((wizard.step, wizard.result_state), ('result', 'success'))
        self.assertIn('Connected to Demo Shop', wizard.result_message)
        self.assertIn('scopes Odoo needs are granted', wizard.result_message)
        self.assertFalse(wizard.job_ids)
        self.assertEqual(self.store.state, 'error', "a test writes nothing on the store")

        wizard.action_run_another()
        with mock_shopify({'OmShopifyShop': (401, {'errors': 'Invalid API key or access token'})}):
            self._run(wizard, 'test_connection')
        self.assertEqual(wizard.result_state, 'failure')
        self.assertIn('Shopify refuses this token for demo-shop.myshopify.com', wizard.result_message)

    def test_import_orders_range(self):
        nodes = [{'id': 'gid://shopify/Order/1', 'name': '#1001', 'updatedAt': '2026-10-02T10:00:00Z'},
                 {'id': 'gid://shopify/Order/2', 'name': '#1002', 'updatedAt': '2026-10-15T23:00:00Z'}]
        cursors = self.store.read(['order_last_sync', 'order_import_from', 'product_last_sync',
                                   'customer_last_sync'])[0]
        wizard = self._wizard()
        with mock_shopify({'OmShopifyOrderIds': _ids('orders', nodes)}) as fake:
            self._run(wizard, 'import_orders', date_from=date(2026, 10, 1), date_to=date(2026, 10, 15),
                      date_field='created')
        self.assertEqual(fake.calls[0][1]['query'],
                         "created_at:>='2026-10-01T00:00:00Z' created_at:<='2026-10-15T23:59:59Z'",
                         "both days included")
        self.assertEqual(wizard.job_ids.mapped('dedupe_key'),
                         ['order:gid://shopify/Order/1', 'order:gid://shopify/Order/2'])
        self.assertEqual(set(wizard.job_ids.mapped('method_name')), {'_connector_job_shopify_import_order'})
        self.assertEqual(set(wizard.job_ids.mapped('state')), {'pending'})
        self.assertIn('2 job(s) queued', wizard.result_message)
        self.assertEqual(self.store.read(list(cursors))[0], cursors, "a range moves no cursor")

        # by last update, in the timezone of the user; an order imported and unchanged is skipped
        wizard.job_ids[0].state = 'done'
        wizard.action_run_another()
        with mock_shopify({'OmShopifyOrderIds': _ids('orders', nodes)}) as fake:
            self._run(wizard, 'import_orders', tz='Europe/Brussels', date_field='updated')
        self.assertEqual(fake.calls[0][1]['query'],
                         "updated_at:>='2026-09-30T22:00:00Z' updated_at:<='2026-10-15T21:59:59Z'")
        self.assertEqual(len(wizard.job_ids), 2)
        self.assertIn('1 job(s) queued', wizard.result_message)
        self.assertIn('1 already imported and unchanged', wizard.result_message)
        self.assertEqual(self.store.read(list(cursors))[0], cursors)

        # the scheduled import still starts from its cursor, and moves it
        fetch = self.store._connector_enqueue('_connector_job_shopify_fetch_orders')
        with mock_shopify({'OmShopifyOrderIds': _ids('orders', [])}) as fake:
            fetch._run()
        self.assertEqual(fake.calls[0][1]['query'], "updated_at:>='2026-11-30T07:50:00Z'")
        self.assertGreater(self.store.order_last_sync, cursors['order_last_sync'])

    def test_import_without_range_is_the_button(self):
        wizard = self._wizard()
        self._run(wizard, 'import_orders')
        self.assertEqual(wizard.job_ids.method_name, '_connector_job_shopify_fetch_orders')
        wizard.action_run_another()
        self.store.product_bulk_import = False
        self._run(wizard, 'import_products')
        self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.payload),
                         ('_connector_job_shopify_fetch_products', {'full': True}))

    def test_send_stock_and_prices(self):
        wizard = self._wizard()
        self._run(wizard, 'export_stock')
        self.assertEqual((wizard.job_ids.method_name, wizard.job_ids.payload),
                         ('_connector_job_shopify_export_stock', {'full': True}))
        self.assertEqual(wizard.result_state, 'queued')
        self.assertIn('1 job(s) queued', wizard.result_message)
        action = wizard.action_open_jobs()
        self.assertEqual(action['domain'], [('id', 'in', wizard.job_ids.ids)])
        wizard.action_run_another()
        self._run(wizard, 'export_prices')
        self.assertEqual(wizard.job_ids.method_name, '_connector_job_shopify_export_prices')
        self.assertEqual(self.Job.search_count(self.store._connector_job_domain()), 2)

    def test_access(self):
        nobody = new_test_user(self.env, 'op_nobody', groups='base.group_user')
        with self.assertRaises(AccessError):
            self._wizard(nobody)
        connector_user = new_test_user(self.env, 'op_connector', groups='om_connector_base.group_om_connector_user')
        with self.assertRaises(AccessError):
            self._wizard(connector_user)
        shopify_user = new_test_user(self.env, 'op_shopify', groups='om_shopify.group_om_shopify_user')
        wizard = self._wizard(shopify_user)
        self.assertNotIn('test_connection', wizard.line_ids.mapped('key'), "the test is for the administrators")
        self._run(wizard, 'export_prices')
        self.assertEqual(wizard.job_ids.method_name, '_connector_job_shopify_export_prices')
        test = self.env['om.connector.operation.wizard.line'].create({
            'wizard_id': wizard.id, 'key': 'test_connection', 'name': 'Test Connection'})
        wizard.action_run_another()
        wizard.operation_id = test
        with self.assertRaises(AccessError):
            wizard.with_user(shopify_user).action_run()

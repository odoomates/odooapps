from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.sync_takeover import SyncTakeOverMixin

from .common import ShopifyCase, line, mock_shopify, order


@tagged('post_install', '-at_install')
class TestShopifyQueueUpgrade(SyncTakeOverMixin, ShopifyCase):
    """ First store button, data received by the jobs, Sync Schedule of the stores. """
    MODULE = 'om_shopify'
    VERSION = '1.0.5'
    CRONS = {
        'orders': ('om_shopify.ir_cron_om_shopify_import_orders', 'model._cron_shopify_import_orders()'),
        'stock': ('om_shopify.ir_cron_om_shopify_export_stock', 'model._cron_shopify_export_stock()'),
        'products': ('om_shopify.ir_cron_om_shopify_import_products', 'model._cron_shopify_import_products()'),
        'prices': ('om_shopify.ir_cron_om_shopify_daily', 'model._cron_shopify_daily()'),
        'payouts': ('om_shopify.ir_cron_om_shopify_daily', 'model._cron_shopify_daily()'),
    }

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.state = 'connected'
        cls.mug = cls.env['product.product'].create({
            'name': 'Mug', 'default_code': 'MUG-1', 'list_price': 10.0, 'invoice_policy': 'order', 'taxes_id': False})
        template = cls.env['om.shopify.product.template'].create({
            'store_id': cls.store.id, 'external_id': 'gid://shopify/Product/1',
            'product_tmpl_id': cls.mug.product_tmpl_id.id})
        cls.env['om.shopify.product'].create({
            'store_id': cls.store.id, 'external_id': 'gid://shopify/ProductVariant/11', 'product_id': cls.mug.id,
            'template_binding_id': template.id, 'inventory_item_gid': 'gid://shopify/InventoryItem/11', 'tracked': True})

    def test_first_store_button_opens_the_wizard(self):
        action = self.env['om.shopify.store'].action_connector_setup()
        self.assertEqual(action['res_model'], 'om.shopify.setup.wizard')
        self.assertEqual(action['target'], 'new')

    def test_sync_lines_of_a_new_store(self):
        syncs = {s.key: (s.interval_number, s.interval_type) for s in self.store.connector_sync_ids}
        self.assertEqual(syncs, {'orders': (15, 'minutes'), 'stock': (15, 'minutes'), 'products': (1, 'days'),
                                 'prices': (1, 'days'), 'payouts': (1, 'days')})
        other = self.env['om.shopify.store'].create({'name': 'Other', 'shop_domain': 'other-shop',
                                                     'auth_type': 'token', 'access_token': 'shpat_x'})
        self.assertEqual(other.connector_sync_ids.filtered(lambda s: s.key == 'orders').next_run,
                         self.store.connector_sync_ids.filtered(lambda s: s.key == 'orders').next_run,
                         "a new store syncs with the others, as the scheduled action ran them together")

    def test_runner_queues_as_the_scheduled_actions(self):
        self._runner_case(['_connector_job_shopify_fetch_orders', '_connector_job_shopify_export_stock',
                           '_connector_job_shopify_fetch_products'])

    def test_runner_daily_prices_and_payouts(self):
        journal = self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', self.store.company_id.id)],
                                                     limit=1)
        self.store.write({'price_auto_export': True, 'payout_import': True, 'payout_journal_id': journal.id,
                          'order_auto_import': False, 'stock_export': False, 'product_auto_import': False})
        self._runner_case(['_connector_job_shopify_export_prices', '_connector_job_shopify_import_payouts'])

    def test_take_over_the_scheduled_actions(self):
        self._take_over_case('orders', 'prices')
        self.assertFalse(self.store.payout_import, "the prices and payouts had one scheduled action")

    def test_order_job_keeps_the_data_received(self):
        data = order(lines=[line(1, 11, 1, 1, 10)], total=10)
        job = self.store._connector_enqueue('_connector_job_shopify_import_order',
                                            {'id': 'gid://shopify/Order/1001', 'updatedAt': '2026-11-16T09:05:00Z'},
                                            model_name='sale.order', dedupe_key='order:gid://shopify/Order/1001')
        with mock_shopify({'OmShopifyOrder': data}):
            job._run()
        self.assertEqual(job.state, 'done')
        self.assertEqual(job.received_reference, '#1001')
        self.assertEqual(self.env['om.connector.job'].search([('received_reference', 'ilike', '#1001')]), job)
        self.assertEqual(job._received_load()['order:gid://shopify/Order/1001']['name'], '#1001')
        sale = job._get_record()
        job.action_process_stored_data()
        with mock_shopify({}) as fake:
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertNotIn('OmShopifyOrder', fake.names(), "the stored data, not read again")
        self.assertEqual(job._get_record(), sale)

    def _job_with_data(self, gid, email, customer):
        data = order(gid=gid, name=f'#{gid}', lines=[line(gid, 11, 1, 1, 10)], total=10, email=email, customer={
            'id': f'gid://shopify/Customer/{customer}', 'firstName': email.split('@')[0], 'lastName': 'Doe',
            'defaultEmailAddress': {'emailAddress': email}, 'defaultPhoneNumber': None})
        job = self.store._connector_enqueue('_connector_job_shopify_import_order', {'id': f'gid://shopify/Order/{gid}'},
                                            model_name='sale.order', dedupe_key=f'order:{gid}')
        with mock_shopify({'OmShopifyOrder': data}):
            job._run()
        self.assertTrue(job.received_kept)
        return job

    def test_privacy_requests_clear_the_data_received(self):
        jane = self._job_with_data(2001, 'jane@example.com', 7)
        john = self._job_with_data(2002, 'john@example.com', 8)
        redact = self.store._connector_enqueue('_connector_job_shopify_gdpr_customer_redact', {
            'customer': {'id': 7, 'email': 'jane@example.com'}, 'orders_to_redact': []})
        redact._run()
        self.assertEqual(redact.state, 'done', redact.error)
        self.assertFalse(jane.received_kept)
        self.assertFalse(jane.received_reference)
        self.assertTrue(john.received_kept, "the data of the other customers stays")
        shop = self.store._connector_enqueue('_connector_job_shopify_gdpr_shop_redact', {'shop_domain': 'demo-shop'})
        shop._run()
        self.assertEqual(shop.state, 'done', shop.error)
        self.assertFalse(john.received_kept)

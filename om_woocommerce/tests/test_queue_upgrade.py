from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.sync_takeover import SyncTakeOverMixin

from .common import item, mock_woo, order
from .test_order import WooOrderCase


@tagged('post_install', '-at_install')
class TestWooQueueUpgrade(SyncTakeOverMixin, WooOrderCase):
    """ First store button, data received by the jobs, Sync Schedule of the stores. """
    MODULE = 'om_woocommerce'
    VERSION = '1.0.4'
    CRONS = {
        'orders': ('om_woocommerce.ir_cron_om_woocommerce_import_orders', 'model._cron_woo_import_orders()'),
        'stock': ('om_woocommerce.ir_cron_om_woocommerce_export_stock', 'model._cron_woo_export_stock()'),
        'products': ('om_woocommerce.ir_cron_om_woocommerce_import_products', 'model._cron_woo_import_products()'),
        'prices': ('om_woocommerce.ir_cron_om_woocommerce_daily', 'model._cron_woo_daily()'),
    }

    def test_first_store_button_opens_the_wizard(self):
        action = self.env['om.woocommerce.store'].action_connector_setup()
        self.assertEqual(action['res_model'], 'om.woocommerce.setup.wizard')

    def test_sync_lines_of_a_new_store(self):
        syncs = {s.key: (s.interval_number, s.interval_type) for s in self.store.connector_sync_ids}
        self.assertEqual(syncs, {'orders': (15, 'minutes'), 'stock': (15, 'minutes'), 'products': (1, 'days'),
                                 'prices': (1, 'days')})

    def test_runner_queues_as_the_scheduled_actions(self):
        self.store.price_auto_export = True
        self._runner_case(['_connector_job_woo_fetch_orders', '_connector_job_woo_export_stock',
                           '_connector_job_woo_fetch_products', '_connector_job_woo_export_prices'])

    def test_take_over_the_scheduled_actions(self):
        self._take_over_case('stock', 'prices')

    def test_order_job_keeps_the_data_received(self):
        data = order(items=[item(1, 10, 1, 10, 10)], total=10)
        job = self.store._connector_enqueue('_connector_job_woo_import_order', {'id': data['id']},
                                            model_name='sale.order', dedupe_key=f"order:{data['id']}")
        with mock_woo({f"GET orders/{data['id']}": data}):
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(job.received_reference, f"#{data['number']}")
        sale = job._get_record()
        job.action_process_stored_data()
        with mock_woo({}) as fake:
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertNotIn(f"GET orders/{data['id']}", fake.paths(), "the stored data, not read again")
        self.assertEqual(job._get_record(), sale)

    def test_webhook_order_keeps_only_the_reference(self):
        data = order(items=[item(1, 10, 1, 10, 10)], total=10)
        job = self.store._connector_enqueue('_connector_job_woo_order_webhook', data, model_name='sale.order')
        with mock_woo({}):
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertFalse(job.received_kept, "the webhook is the data: kept once, in the job")
        self.assertEqual(job.received_reference, f"#{data['number']}")

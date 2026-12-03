from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.sync_takeover import SyncTakeOverMixin

from .common import item, mock_magento, order
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestMagentoQueueUpgrade(SyncTakeOverMixin, MagentoOrderCase):
    """ First store button, data received by the jobs, Sync Schedule of the stores. """

    def test_first_store_button_opens_the_wizard(self):
        action = self.env['om.magento.store'].action_connector_setup()
        self.assertEqual(action['res_model'], 'om.magento.setup.wizard')

    def test_sync_lines_of_a_new_store(self):
        syncs = {s.key: (s.interval_number, s.interval_type) for s in self.store.connector_sync_ids}
        self.assertEqual(syncs, {'orders': (15, 'minutes'), 'stock': (15, 'minutes'), 'products': (1, 'days'),
                                 'customers': (1, 'days'), 'prices': (1, 'days')})

    def test_runner_queues_as_the_scheduled_actions(self):
        self._runner_case(['_connector_job_mag_fetch_orders', '_connector_job_mag_export_stock',
                           '_connector_job_mag_fetch_products', '_connector_job_mag_fetch_customers'])

    def test_order_job_keeps_the_data_received(self):
        data = order(items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0)
        job = self.store._connector_enqueue('_connector_job_mag_import_order', {'id': data['entity_id']},
                                            model_name='sale.order', dedupe_key=f"order:{data['entity_id']}")
        with mock_magento({f"GET orders/{data['entity_id']}": data}):
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(job.received_reference, data['increment_id'])
        sale = job._get_record()
        job.action_process_stored_data()
        with mock_magento({}) as fake:
            job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertNotIn(f"GET orders/{data['entity_id']}", fake.paths(), "the stored data, not read again")
        self.assertEqual(job._get_record(), sale)

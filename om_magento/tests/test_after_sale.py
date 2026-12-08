import base64
import hashlib
import hmac
import json

from odoo.tests import HttpCase, tagged

from .common import item, listing, mock_magento, order, simple_product
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestAfterSale(MagentoOrderCase):

    def test_credit_note_refunded_in_magento_once(self):
        self.store.write({'refund_push': True, 'refund_return_stock': True})
        data = order(items=[item(1, 10, 'MUG-1', 2, 10.0, tax_percent=10.0)], total=22.0)
        sale = self._sync(data)
        credit_note = sale._connector_credit_note([(sale.order_line, 1)], 11.0, 'Broken')
        self.assertEqual(credit_note.mag_order_id, sale)
        job = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_refund')])
        self.assertEqual(len(job), 1, "posted in Odoo: refunded in Magento")
        with mock_magento({'POST order/5/refund': 777, 'GET orders/5': data,
                           'GET creditmemo/777': {'entity_id': 777, 'grand_total': 11.0}}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('POST order/5/refund'), [{
            'items': [{'order_item_id': 1, 'qty': 1.0}], 'notify': False,
            'arguments': {'shipping_amount': 0.0, 'extension_attributes': {'return_to_stock_items': [1]}}}])
        self.assertEqual(credit_note.mag_creditmemo_id, '777')
        # the next sync finds the credit memo of Magento already applied, and imports nothing back
        memo = {'entity_id': 777, 'order_id': 5, 'grand_total': 11.0, 'items': [{'order_item_id': 1, 'qty': 1}]}
        self._sync(dict(data, total_refunded=11.0), {'GET creditmemos': listing([memo])})
        self.assertEqual(len(sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')), 1)
        self.assertEqual(self.env['om.connector.job'].search_count(
            [('method_name', '=', '_connector_job_mag_refund')]), 1, "an imported credit memo is not sent back")

    def test_stock_per_source_and_import(self):
        shop = self.env['stock.warehouse'].create({'name': 'Shop', 'code': 'SHP'})
        stock = self.store.warehouse_id.lot_stock_id
        self.env['stock.quant']._update_available_quantity(self.mug, stock, 5)
        self.env['stock.quant']._update_available_quantity(self.mug, shop.lot_stock_id, 2)
        self.store.write({'stock_api': 'msi', 'stock_import_apply': True})
        self.env['om.magento.source'].create([
            {'store_id': self.store.id, 'code': 'main', 'warehouse_id': self.store.warehouse_id.id},
            {'store_id': self.store.id, 'code': 'shop', 'warehouse_id': shop.id}])
        job = self.store._connector_enqueue('_connector_job_mag_export_stock', {'full': True})
        with mock_magento({'POST inventory/source-items': []}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.bodies('POST inventory/source-items')[0]['sourceItems'], [
            {'sku': 'MUG-1', 'source_code': 'main', 'quantity': 5, 'status': 1},
            {'sku': 'MUG-1', 'source_code': 'shop', 'quantity': 2, 'status': 1}])

        def source_items(params, body):
            code = next(v for k, v in params.items() if k.endswith('[0][filters][0][value]'))
            return listing([{'sku': 'MUG-1', 'source_code': code, 'quantity': {'main': 8, 'shop': 3}[code]}])

        job = self.store._connector_enqueue('_connector_job_mag_import_stock')
        with mock_magento({'GET inventory/source-items': source_items}):
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(self.mug.with_context(warehouse_id=self.store.warehouse_id.id).qty_available, 8)
        self.assertEqual(self.mug.with_context(warehouse_id=shop.id).qty_available, 3)

    def test_bundle_order(self):
        cap = self.env['product.product'].create({'name': 'Cap', 'default_code': 'CAP-1', 'is_storable': True})
        bundle = dict(simple_product(60, 'KIT', 'Gift Kit', price=0), type_id='bundle', extension_attributes={
            'website_ids': [1], 'bundle_product_options': [
                {'option_id': 1, 'title': 'Mug', 'product_links': [{'sku': 'MUG-1', 'qty': 1}]},
                {'option_id': 2, 'title': 'Cap', 'product_links': [{'sku': 'CAP-1', 'qty': 1}]}]})
        head = item(1, 60, 'KIT-MUG-1-CAP-1', 1, 25.0, product_type='bundle')
        kids = [dict(item(2, 10, 'MUG-1', 1, 0.0), parent_item_id=1),
                dict(item(3, 11, 'CAP-1', 1, 0.0), parent_item_id=1)]
        routes = {'GET products': listing([{'sku': 'KIT'}]), 'GET products/KIT': bundle,
                  'GET products/MUG-1': simple_product(10, 'MUG-1'), 'GET products/CAP-1': simple_product(11, 'CAP-1')}
        sale = self._sync(order(items=[head, *kids], total=25.0), routes)
        kit = self.env['om.magento.product.template']._connector_find(self.store, 60)
        self.assertEqual(kit.mag_type, 'bundle')
        self.assertIn('CAP-1', kit.bundle_options)
        self.assertEqual(sale.order_line.mapped('product_id'), kit.product_tmpl_id.product_variant_id | self.mug | cap)
        self.assertEqual(sale.order_line.mapped('price_unit'), [25.0, 0.0, 0.0], "a fixed price on the bundle")
        self.assertEqual(sale.picking_ids.move_ids.product_id, self.mug | cap, "its products are delivered")
        self.assertAlmostEqual(sale.amount_total, 25.0)


@tagged('post_install', '-at_install')
class TestWebhook(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['om.magento.store'].create({
            'name': 'Demo', 'base_url': 'https://shop.example.com', 'access_token': 'tok', 'webhook_enabled': True})

    def jobs(self):
        return self.env['om.connector.job'].search([('backend_model', '=', 'om.magento.store'),
                                                    ('backend_id', '=', self.store.id)])

    def test_signed_and_token_webhooks(self):
        secret = self.store.sudo().webhook_secret
        body = json.dumps({'eventName': 'observer.sales_order_save_after',
                           'data': {'order': {'entity_id': 42, 'increment_id': '000000042'}}}).encode()
        signature = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
        url = f'/om_magento/webhook/{self.store.id}'
        response = self.url_open(url, data=body, headers={'X-Om-Webhook-Signature': signature})
        self.assertEqual((response.status_code, response.json()), (200, {'op': 'success'}))
        body = json.dumps({'data': {'creditmemo': {'entity_id': 9, 'order_id': 42}}}).encode()
        self.assertEqual(self.url_open(url, data=body, headers={'X-Om-Webhook-Token': secret}).status_code, 200)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 1, "the order and its credit memo: one job, the one of the polling")
        self.assertEqual((jobs.method_name, jobs.payload), ('_connector_job_mag_import_order', {'id': 42}))
        body = json.dumps({'product': {'sku': 'MUG-1'}}).encode()
        with self.assertLogs('odoo.addons.om_magento.controllers.webhook', 'WARNING'):
            self.assertEqual(self.url_open(url, data=body, headers={'X-Om-Webhook-Token': 'wrong'}).status_code, 401)
        self.assertEqual(len(self.jobs()), 1)

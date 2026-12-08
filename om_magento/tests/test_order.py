from odoo.tests import tagged

from .common import MagentoCase, filters_of, item, listing, mock_magento, order


class MagentoOrderCase(MagentoCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.state = 'connected'
        cls.mug = cls.env['product.product'].create({
            'name': 'Mug', 'default_code': 'MUG-1', 'list_price': 10.0, 'invoice_policy': 'order',
            'taxes_id': False, 'is_storable': True})
        template = cls.env['om.magento.product.template'].create({
            'store_id': cls.store.id, 'external_id': '10', 'product_tmpl_id': cls.mug.product_tmpl_id.id,
            'name': 'Mug', 'sku': 'MUG-1', 'mag_type': 'simple'})
        cls.mug_binding = cls.env['om.magento.product'].create({
            'store_id': cls.store.id, 'external_id': '10', 'product_id': cls.mug.id, 'sku': 'MUG-1',
            'template_binding_id': template.id, 'stock_item_id': '1010'})
        cls.SaleOrder = cls.env['sale.order']

    def _sync(self, data, routes=None):
        with mock_magento({f"GET orders/{data['entity_id']}": data, **(routes or {})}) as fake:
            result = self.SaleOrder._mag_sync_order(self.store, data['entity_id'])
        self.fake = fake
        return result


@tagged('post_install', '-at_install')
class TestOrderImport(MagentoOrderCase):

    def test_paid_order(self):
        # 2 mugs at 10 with a 4.00 discount and 10% tax, shipping 5 + 0.50 tax
        data = order(items=[item(1, 10, 'MUG-1', 2, 10.0, tax_percent=10.0, discount=4.0)], shipping=5.0,
                     shipping_tax=0.5, total=16 + 1.6 + 5.5, coupon_code='SAVE20', method='braintree')
        sale = self._sync(data)
        self.assertEqual(sale.client_order_ref, '#000000005')
        self.assertEqual(sale.partner_id.email, 'jane@example.com')
        self.assertEqual(sale.state, 'sale')
        line = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual((line.product_uom_qty, line.price_unit, line.mag_line_id), (2, 10.0, '1'))
        self.assertEqual(line.discount, 0.0, "the full price, the discount on a line of its own")
        discount = sale.order_line.filtered('connector_discounted_line_id')
        self.assertEqual((discount.product_id, discount.price_unit, discount.connector_discounted_line_id),
                         (self.store.discount_product_id, -4.0, line))
        self.assertEqual(discount.tax_ids, line.tax_ids)
        self.assertEqual(line.tax_ids.amount, 10.0, "a tax of the Magento rate")
        shipping = sale.order_line.filtered('is_delivery')
        self.assertEqual((shipping.price_unit, shipping.tax_ids.amount), (5.0, 10.0))
        self.assertAlmostEqual(sale.amount_total, 23.1)
        self.assertFalse(sale.message_ids.filtered(lambda m: 'is not the total' in (m.body or '')))
        self.assertIn('coupon:save20', sale.tag_ids.mapped('name'))
        self.assertEqual(sale.mag_payment_id.name, 'braintree')
        self.assertEqual(self.store.shipping_ids.name, 'flatrate_flatrate')
        self.assertEqual(sale.invoice_ids.state, 'posted')
        self.assertIn(sale.invoice_ids.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self._sync(data), sale, "imported once")

    def test_prices_including_taxes_and_configurable_item(self):
        self.store.tax_included = True
        parent = item(1, 50, 'MUG-1', 1, 18.18, tax_percent=10.0, product_type='configurable')
        parent['price_incl_tax'] = parent['row_total_incl_tax'] = 20.0
        parent['tax_amount'] = 1.82
        variant = dict(item(2, 10, 'MUG-1', 1, 0.0), parent_item_id=1)
        sale = self._sync(order(items=[parent, variant], total=20.0))
        line = sale.order_line
        self.assertEqual(len(line), 1, "the child item is the variant of its parent line")
        self.assertEqual(line.product_id, self.mug)
        self.assertAlmostEqual(line.price_unit, 20.0)
        self.assertTrue(line.tax_ids.price_include)
        self.assertAlmostEqual(sale.amount_total, 20.0)

    def test_pending_then_paid_then_complete(self):
        data = order(status='pending', state='new', paid=False, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10)
        sale = self._sync(data)
        self.assertEqual(sale.state, 'sale')
        self.assertFalse(sale.mag_paid)
        self.assertEqual(sale.invoice_ids.payment_state, 'not_paid', "a check not received yet")
        sale = self._sync(dict(data, status='processing', state='processing', total_paid=10))
        self.assertTrue(sale.mag_paid)
        self.assertIn(sale.invoice_ids.payment_state, ('paid', 'in_payment'))
        sale = self._sync(dict(data, status='complete', state='complete', total_paid=10))
        self.assertEqual(sale.picking_ids.state, 'done', "shipped in Magento: delivered in Odoo")
        self.assertFalse(self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_ship')]),
                         "and not shipped again in Magento")
        result = self._sync(order(entity_id=6, status='pending_payment', state='pending_payment', paid=False,
                                  items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10))
        self.assertIsInstance(result, str, "not paid yet: not imported")

    def test_cancel_both_ways(self):
        data = order(status='pending', state='new', paid=False, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10)
        sale = self._sync(data)
        sale = self._sync(dict(data, status='canceled', state='canceled'))
        self.assertEqual(sale.state, 'cancel')
        self.assertTrue(sale.mag_cancelled)
        self.assertFalse(self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_cancel')]),
                         "canceled by Magento: not canceled there again")
        other = self._sync(dict(data, entity_id=7, increment_id='000000007'))
        other.invoice_ids.button_draft()
        other._action_cancel()
        job = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_cancel')])
        with mock_magento({'POST orders/7/cancel': True}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(fake.paths(), ['POST orders/7/cancel'])
        self.assertTrue(other.mag_cancelled)

    def test_credit_memo(self):
        data = order(items=[item(1, 10, 'MUG-1', 2, 10.0, tax_percent=10.0)], total=22.0)
        sale = self._sync(data)
        memo = {'entity_id': 301, 'increment_id': '000000301', 'order_id': 5, 'grand_total': 11.0,
                'shipping_amount': 0, 'adjustment': 0, 'items': [{'order_item_id': 1, 'qty': 1, 'price': 10.0}]}
        routes = {'GET creditmemos': listing([memo])}
        sale = self._sync(dict(data, total_refunded=11.0), routes)
        self.assertEqual(filters_of(self.fake.params('GET creditmemos')[0])['order_id'], ('5', 'eq'))
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual((credit_note.state, credit_note.amount_total, credit_note.mag_creditmemo_id),
                         ('posted', 11.0, '301'))
        self.assertIn(credit_note.payment_state, ('paid', 'in_payment'))
        self.assertEqual(sale.order_line.product_uom_qty, 1, "the refunded mug leaves the order")
        sale = self._sync(dict(data, total_refunded=11.0), routes)
        self.assertEqual(len(sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')), 1, "imported once")


@tagged('post_install', '-at_install')
class TestPolling(MagentoOrderCase):

    def test_fetch_orders_pages_and_cursor(self):
        known = self._sync(order(entity_id=3, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10))
        pages = {
            1: [{'entity_id': 1, 'increment_id': '1', 'status': 'processing', 'updated_at': '2026-11-20 10:00:00'},
                {'entity_id': 2, 'increment_id': '2', 'status': 'pending_payment', 'updated_at': '2026-11-20 10:01:00'}],
            2: [{'entity_id': 3, 'increment_id': '3', 'status': 'canceled', 'updated_at': '2026-11-20 10:02:00'}],
        }

        def answer(params, body):
            # a page past the end gives the last page again, as Magento does
            page = min(int(params['searchCriteria[currentPage]']), 2)
            return listing(pages[page], total=3)

        self.store.order_cursor = '2026-11-20 09:00:00'
        job = self.store._connector_enqueue('_connector_job_mag_fetch_orders')
        with mock_magento({'GET orders': answer}) as fake:
            job.with_context(om_magento_page_size=2).action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        calls = fake.params('GET orders')
        self.assertEqual(len(calls), 2, "two pages, counted from total_count")
        self.assertEqual(filters_of(calls[0])['updated_at'], ('2026-11-20 09:00:00', 'gteq'))
        self.assertEqual(calls[0]['searchCriteria[sortOrders][0][field]'], 'updated_at')
        self.assertIn('total_count', calls[0]['fields'])
        queued = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_import_order')])
        self.assertEqual(sorted(j.payload['id'] for j in queued), [1, 3],
                         "the orders to import, and the canceled one imported before")
        self.assertEqual(str(self.store.order_cursor), '2026-11-20 10:02:00', "the newest change seen")
        self.assertTrue(known)
        # the next run starts from the cursor; an unchanged order is not queued again
        with mock_magento({'GET orders': lambda params, body: listing(pages[2], total=1)}):
            self.store._connector_enqueue('_connector_job_mag_fetch_orders').action_run_now()
        self.assertEqual(self.env['om.connector.job'].search_count(
            [('method_name', '=', '_connector_job_mag_import_order')]), 2)

    def test_customer_import(self):
        customer = {'id': 70, 'email': 'bob@example.com', 'firstname': 'Bob', 'lastname': 'Stone', 'website_id': 1,
                    'updated_at': '2026-11-20 08:00:00', 'addresses': [
                        {'id': 1, 'firstname': 'Bob', 'lastname': 'Stone', 'street': ['5 Elm Road', 'Unit 2'],
                         'city': 'Dallas', 'postcode': '75001', 'country_id': 'US',
                         'region': {'region_code': 'TX', 'region': 'Texas'}, 'telephone': '555-0101',
                         'default_billing': True},
                        {'id': 2, 'firstname': 'Bob', 'lastname': 'Stone', 'street': ['9 Dock St'], 'city': 'Houston',
                         'postcode': '77001', 'country_id': 'US', 'default_shipping': True}]}
        job = self.store._connector_enqueue('_connector_job_mag_fetch_customers', {'full': True})
        with mock_magento({'GET customers/search': listing([customer])}):
            job.action_run_now()
            self.env['om.connector.job'].search(
                [('method_name', '=', '_connector_job_mag_import_customer')]).action_run_now()
        partner = self.env['om.magento.customer']._connector_find(self.store, 70).partner_id
        self.assertEqual((partner.name, partner.street, partner.street2, partner.state_id.code),
                         ('Bob Stone', '5 Elm Road', 'Unit 2', 'TX'))
        self.assertEqual(partner.child_ids.filtered(lambda c: c.type == 'delivery').city, 'Houston')
        self.assertEqual(str(self.store.customer_cursor), '2026-11-20 08:00:00')
        # an order of this customer goes to the same contact
        sale = self._sync(order(entity_id=8, customer_id=70, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10))
        self.assertEqual(sale.partner_id, partner)

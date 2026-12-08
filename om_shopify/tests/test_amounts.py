from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.test_queue_upgrade import load_migration

from .common import ShopifyCase, line, mock_shopify, money, order

ORDER_GID = 'gid://shopify/Order/1001'


@tagged('post_install', '-at_install')
class TestShopifyAmounts(ShopifyCase):
    """ Discounts as lines of their own, refunds credited with their share of the discount on the invoice
    left to credit, the option to keep imported credit notes in draft. """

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
            'template_binding_id': template.id, 'inventory_item_gid': 'gid://shopify/InventoryItem/11',
            'tracked': True})

    def _sync(self, answer):
        with mock_shopify({'OmShopifyOrder': answer}):
            return self.env['sale.order']._shopify_sync_order(self.store, ORDER_GID)

    def discounted(self, **extra):
        # 2 mugs at 10, 4 off, 10% tax: 17.60
        return order(lines=[line(1, 11, 1, 2, 10, discount=4, taxes=[('State Tax', 0.1)])], total=17.6, **extra)

    def refund(self):
        return {'id': 'gid://shopify/Refund/1', 'createdAt': '2026-11-16T11:00:00Z', 'note': 'Broken',
                'totalRefundedSet': money(8.8),
                'refundLineItems': {'nodes': [{'quantity': 1, 'restockType': 'NO_RESTOCK',
                                               'lineItem': {'id': 'gid://shopify/LineItem/1'},
                                               'subtotalSet': money(8)}]},
                'refundShippingLines': {'nodes': []},
                'transactions': {'nodes': [{'kind': 'REFUND', 'status': 'SUCCESS', 'gateway': 'bogus',
                                            'amountSet': money(8.8)}]}}

    def refunded(self):
        data = self.discounted(financial='PARTIALLY_REFUNDED', refunds=[self.refund()])
        data['data']['order']['lineItems']['nodes'][0]['currentQuantity'] = 1
        return data

    def test_refund_with_its_share_of_the_discount(self):
        sale = self._sync(self.discounted())
        mug = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual((mug.price_unit, mug.discount), (10.0, 0.0))
        self.assertAlmostEqual(sale.amount_total, 17.6)
        self.assertEqual(sale.invoice_ids.state, 'posted')
        self._sync(self.refunded())
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual((credit_note.state, credit_note.reversed_entry_id), ('posted', sale.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')))
        self.assertAlmostEqual(credit_note.amount_total, 8.8)
        discount = credit_note.invoice_line_ids.filtered(lambda l: l.product_id == self.store.discount_product_id)
        self.assertEqual(discount.price_unit, -2.0, "half of the discount of the 2 mugs")
        self.assertEqual(discount.tax_ids, mug.tax_ids)
        self.assertFalse(credit_note.invoice_line_ids.filtered(
            lambda l: l.product_id == self.store.refund_adjustment_product_id), "no adjustment without taxes")

    def test_option_keeps_imported_credit_notes_in_draft(self):
        self.store.refund_post = False
        sale = self._sync(self.discounted())
        self._sync(self.refunded())
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(credit_note.state, 'draft')
        self.assertAlmostEqual(credit_note.amount_total, 8.8)

    def test_upgrade_gives_the_stores_the_discount_product(self):
        product = self.store.discount_product_id
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE om_shopify_store DROP COLUMN discount_product_id, DROP COLUMN refund_post")
        self.env['ir.model.data'].search([('module', '=', 'om_connector_base'),
                                          ('name', '=', 'product_connector_discount')]).unlink()
        migrate = load_migration('om_shopify', '1.0.6', 'pre-migrate')
        migrate(self.env.cr, '20.0.1.0.5')
        self.env.invalidate_all()
        query = "SELECT discount_product_id, refund_post FROM om_shopify_store WHERE id = %s"
        new_product = self.env.ref('om_connector_base.product_connector_discount')
        self.assertNotEqual(new_product, product)
        self.env.cr.execute(query, [self.store.id])
        self.assertEqual(self.env.cr.fetchone(), (new_product.id, True))
        self.assertEqual((new_product.type, new_product.sale_ok, new_product.taxes_id.ids), ('service', False, []))
        migrate(self.env.cr, '20.0.1.0.5')
        self.env.cr.execute(query, [self.store.id])
        self.assertEqual(self.env.cr.fetchone(), (new_product.id, True), "run again, nothing changes")

    def test_edits_change_the_discount_line(self):
        self.store.workflow_id.write({'create_invoice': False, 'register_payment': False})
        sale = self._sync(self.discounted(financial='PENDING'))
        edited = order(lines=[line(1, 11, 1, 3, 10, discount=6, taxes=[('State Tax', 0.1)])], total=17.6,
                       currentTotalPriceSet=money(26.4), financial='PENDING')
        self._sync(edited)
        mug = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        discount = sale.order_line.filtered('connector_discounted_line_id')
        self.assertEqual((mug.product_uom_qty, discount.price_unit), (3, -6.0))
        self.assertAlmostEqual(sale.amount_total, 26.4)
        self.assertFalse(sale.connector_total_mismatch, "checked against the total after the edit")

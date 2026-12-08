from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.test_queue_upgrade import load_migration

from .common import item, order, tax_line
from .test_order import WooOrderCase


@tagged('post_install', '-at_install')
class TestWooAmounts(WooOrderCase):
    """ Coupons as discount lines, refunds credited with their share of the discount on the invoice
    left to credit, the option to keep imported credit notes in draft. """

    def discounted(self, **extra):
        # 2 mugs at 10, a coupon of 4, 10% tax: 17.60
        return order(items=[item(1, 10, 2, 20, 16, taxes=[(1, 1.6)])], tax_lines=[tax_line(1, 10.0)], total=17.6,
                     **extra)

    def sync_refund(self):
        refund = {'id': 501, 'amount': '8.80', 'reason': 'Broken', 'shipping_lines': [],
                  'line_items': [{'id': 601, 'product_id': 10, 'variation_id': 0, 'quantity': -1, 'total': '-8.00',
                                  'subtotal': '-10.00', 'meta_data': [{'key': '_refunded_item_id', 'value': '1'}]}]}
        return self._sync(self.discounted(refunds=[{'id': 501, 'total': '-8.80'}]),
                          {'GET orders/1001/refunds/501': refund})

    def test_refund_with_its_share_of_the_discount(self):
        sale = self._sync(self.discounted())
        mug = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual((mug.price_unit, mug.discount), (10.0, 0.0))
        self.assertAlmostEqual(sale.amount_total, 17.6)
        self.sync_refund()
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        invoice = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual((credit_note.state, credit_note.reversed_entry_id), ('posted', invoice))
        self.assertAlmostEqual(credit_note.amount_total, 8.8)
        discount = credit_note.invoice_line_ids.filtered(lambda l: l.product_id == self.store.discount_product_id)
        self.assertEqual(discount.price_unit, -2.0, "half of the coupon of the 2 mugs")
        self.assertEqual(discount.tax_ids, mug.tax_ids)
        self.assertFalse(credit_note.invoice_line_ids.filtered(
            lambda l: l.product_id == self.store.refund_adjustment_product_id), "no adjustment without taxes")

    def test_option_keeps_imported_credit_notes_in_draft(self):
        self.store.refund_post = False
        sale = self._sync(self.discounted())
        self.sync_refund()
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(credit_note.state, 'draft')
        self.assertAlmostEqual(credit_note.amount_total, 8.8)

    def test_upgrade_gives_the_stores_the_discount_product(self):
        product = self.store.discount_product_id
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE om_woocommerce_store DROP COLUMN discount_product_id, "
                            "DROP COLUMN refund_post")
        self.env['ir.model.data'].search([('module', '=', 'om_connector_base'),
                                          ('name', '=', 'product_connector_discount')]).unlink()
        migrate = load_migration('om_woocommerce', '1.0.6', 'pre-migrate')
        migrate(self.env.cr, '20.0.1.0.5')
        self.env.invalidate_all()
        query = "SELECT discount_product_id, refund_post FROM om_woocommerce_store WHERE id = %s"
        new_product = self.env.ref('om_connector_base.product_connector_discount')
        self.assertNotEqual(new_product, product)
        self.env.cr.execute(query, [self.store.id])
        self.assertEqual(self.env.cr.fetchone(), (new_product.id, True))
        self.assertEqual((new_product.type, new_product.sale_ok, new_product.taxes_id.ids), ('service', False, []))
        migrate(self.env.cr, '20.0.1.0.5')
        self.env.cr.execute(query, [self.store.id])
        self.assertEqual(self.env.cr.fetchone(), (new_product.id, True), "run again, nothing changes")

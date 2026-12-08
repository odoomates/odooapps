from odoo import Command
from odoo.tests import tagged

from odoo.addons.om_connector_base.tests.test_queue_upgrade import load_migration

from .common import listing, mock_magento, order
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestMagentoAmounts(MagentoOrderCase):
    """ Discounts, invoices, credit memos and closed orders with the amounts of Magento: an order of 2
    tickets at 270 with taxes included (10%) and a discount of 16, for 524. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.write({'tax_included': True, 'invoice_push': True, 'refund_push': True,
                         'refund_return_stock': False})
        cls.mug.write({'name': 'Ticket', 'type': 'service', 'is_storable': False})

    def ticket_order(self, **extra):
        # as Magento 2.3 gives it: the row totals already discounted
        ticket = {'item_id': 1, 'product_id': 10, 'sku': 'MUG-1', 'name': 'Ticket', 'product_type': 'simple',
                  'qty_ordered': 2, 'qty_invoiced': 0, 'price': 245.45, 'price_incl_tax': 270.0,
                  'row_total': 474.91, 'row_total_incl_tax': 524.0, 'tax_percent': 10.0, 'tax_amount': 47.64,
                  'discount_amount': 16.0, 'discount_tax_compensation_amount': 1.45}
        return order(entity_id=5221, increment_id='100005180', items=[ticket], total=524.0, paid=False, **extra)

    def import_without_invoice(self):
        self.store.workflow_id.write({'create_invoice': False, 'register_payment': False})
        return self._sync(self.ticket_order())

    def two_invoices(self, sale):
        """ A first invoice of 1 ticket with all the discount, then one of the other ticket. """
        first = sale._create_invoices()
        ticket_line = first.invoice_line_ids.filtered(lambda l: l.product_id == self.mug)
        first.invoice_line_ids = [Command.update(ticket_line.id, {'quantity': 1})]
        first.action_post()
        second = sale._create_invoices()
        second.action_post()
        return first, second

    def run_invoice_jobs(self, sale, invoiced_after):
        """ Run the jobs of the invoices in Magento: ``invoiced_after[n]``, the quantity Magento has
        invoiced after the n-th invoice. """
        state = {'posted': 0}

        def read_order(params, body):
            data = self.ticket_order()
            done = invoiced_after[state['posted'] - 1] if state['posted'] else 0
            data['items'][0]['qty_invoiced'] = done
            data['total_invoiced'] = 524.0 if done == 2 else (262.0 * done or None)
            return data

        def invoice(params, body):
            state['posted'] += 1
            return 4867 + state['posted']

        jobs = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_invoice')], order='id')
        with mock_magento({'GET orders/5221': read_order, 'POST order/5221/invoice': invoice,
                           'GET invoices/4868': {'entity_id': 4868, 'increment_id': '100004796', 'grand_total': 262},
                           'GET invoices/4869': {'entity_id': 4869, 'increment_id': '100004797',
                                                 'grand_total': 262}}) as fake:
            for job in jobs:
                job.action_run_now()
                self.assertEqual(job.state, 'done', job.error)
        return jobs, fake

    def test_discount_is_an_amount_line(self):
        sale = self._sync(self.ticket_order())
        ticket = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual((ticket.product_uom_qty, ticket.price_unit, ticket.discount), (2, 270.0, 0.0))
        discount = sale.order_line - ticket
        self.assertEqual(discount.product_id, self.store.discount_product_id)
        self.assertEqual((discount.product_uom_qty, discount.price_unit), (1, -16.0))
        self.assertEqual(discount.tax_ids, ticket.tax_ids, "the discount has the taxes of its ticket")
        self.assertEqual(discount.name, 'Discount: Ticket')
        self.assertAlmostEqual(sale.amount_total, 524.0)
        self.assertAlmostEqual(sale.amount_tax, 47.64)
        self.assertFalse(sale.connector_total_mismatch)
        self.assertEqual(sale.invoice_ids.state, 'posted', "the totals match: the invoice is posted")
        self.assertAlmostEqual(sale.invoice_ids.amount_total, 524.0)

    def test_total_difference_keeps_the_invoice_in_draft(self):
        sale = self._sync(self.ticket_order(grand_total=523.0))
        self.assertTrue(sale.connector_total_mismatch)
        self.assertEqual(sale.invoice_ids.state, 'draft', "not posted while the totals differ")
        mismatch = self.env['om.connector.mismatch'].search([('order_id', '=', sale.id), ('kind', '=', 'total')])
        self.assertEqual(len(mismatch), 1)
        self.assertTrue(sale.message_ids.filtered(lambda m: 'stays in draft' in (m.body or '')))
        mismatch.action_mark_checked()
        self.assertFalse(sale.connector_total_mismatch, "a total difference checked is accepted")

    def test_one_magento_invoice_per_odoo_invoice(self):
        sale = self.import_without_invoice()
        first, second = self.two_invoices(sale)
        self.assertAlmostEqual(first.amount_total, 254.0)
        self.assertAlmostEqual(second.amount_total, 270.0)
        jobs, fake = self.run_invoice_jobs(sale, [1, 2])
        self.assertEqual(len(jobs), 2, "a job per Odoo invoice")
        self.assertEqual(fake.bodies('POST order/5221/invoice'), [
            {'capture': False, 'notify': False, 'items': [{'order_item_id': 1, 'qty': 1.0}]},
            {'capture': False, 'notify': False, 'items': [{'order_item_id': 1, 'qty': 1.0}]}])
        self.assertEqual((first.mag_invoice_id, second.mag_invoice_id), ('4868', '4869'))
        self.assertTrue(sale.mag_invoiced, "fully invoiced in Magento after the second invoice")
        mismatches = self.env['om.connector.mismatch'].search([('order_id', '=', sale.id), ('kind', '=', 'total')])
        self.assertEqual(len(mismatches), 2, "Magento invoiced 262 for each ticket, Odoo 254 then 270")
        self.assertIn('100004796', mismatches[-1].message)

    def test_credit_note_sent_with_the_adjustment_of_magento(self):
        sale = self.import_without_invoice()
        _first, second = self.two_invoices(sale)
        self.run_invoice_jobs(sale, [1, 2])
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=second.ids).create({'journal_id': second.journal_id.id})
        reversal.refund_moves()
        credit_note = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        credit_note.action_post()
        self.assertAlmostEqual(credit_note.amount_total, 270.0)
        job = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_mag_refund')])
        with mock_magento({'GET orders/5221': self.ticket_order(), 'POST order/5221/refund': 159,
                           'GET creditmemo/159': {'entity_id': 159, 'grand_total': 270.0}}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        body = fake.bodies('POST order/5221/refund')[0]
        self.assertEqual(body['items'], [{'order_item_id': 1, 'qty': 1.0}])
        self.assertEqual(body['arguments'], {'shipping_amount': 0.0, 'adjustment_positive': 8.0},
                         "Magento refunds 262 for the ticket: 8 more for the 270 of the credit note")
        ticket = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual(ticket.product_uom_qty, 1, "the ticket credited leaves the order")
        self.assertTrue(sale.message_ids.filtered(lambda m: 'ordered 2.0 → 1.0' in (m.body or '')))
        self.assertFalse(self.env['om.connector.mismatch'].search(
            [('order_id', '=', sale.id), ('message', 'ilike', 'credit memo')]), "the totals match")

    def test_credit_memo_on_the_invoice_left_with_its_amounts(self):
        sale = self.import_without_invoice()
        first, second = self.two_invoices(sale)
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=second.ids).create({'journal_id': second.journal_id.id})
        reversal.refund_moves()
        sale.invoice_ids.filtered(lambda m: m.move_type == 'out_refund').action_post()
        memo = {'entity_id': 160, 'increment_id': '100000169', 'order_id': 5221, 'invoice_id': None,
                'grand_total': 237.0, 'subtotal': 245.45, 'subtotal_incl_tax': 270.0, 'discount_amount': -7.99,
                'discount_tax_compensation_amount': 0.73, 'tax_amount': 23.81, 'shipping_amount': 0.0,
                'shipping_incl_tax': 0.0, 'adjustment_positive': 0.0, 'adjustment_negative': 25.0,
                'items': [{'order_item_id': 1, 'qty': 1, 'price': 245.45, 'price_incl_tax': 270.0,
                           'row_total': 245.45, 'row_total_incl_tax': 270.0, 'tax_amount': 23.81,
                           'discount_amount': 7.99, 'discount_tax_compensation_amount': 0.73}]}
        self._sync(self.ticket_order(state='closed', status='closed', total_refunded=237.0),
                   {'GET creditmemos': listing([memo]), 'GET invoices': listing([])})
        credit_note = sale.invoice_ids.filtered(lambda m: m.mag_creditmemo_id == '160')
        self.assertEqual(credit_note.reversed_entry_id, first, "the invoice that still has the ticket")
        self.assertEqual(credit_note.state, 'posted')
        self.assertAlmostEqual(credit_note.amount_total, 237.0)
        self.assertAlmostEqual(credit_note.amount_tax, 23.82, msg="Odoo's own taxes: Magento rounds them to 23.81")
        self.assertFalse(self.env['om.connector.mismatch'].search([('order_id', '=', sale.id),
                                                                    ('message', 'ilike', 'its taxes')]),
                         "a cent of rounding is not a difference")
        lines = credit_note.invoice_line_ids
        self.assertEqual(sorted(lines.mapped('price_unit')), [-25.0, -8.0, 270.0])
        fee = lines.filtered(lambda l: l.price_unit == -25.0)
        self.assertEqual((fee.name, fee.product_id, fee.tax_ids.ids),
                         ('Retained fee', self.store.refund_adjustment_product_id, []))
        discount = lines.filtered(lambda l: l.price_unit == -8.0)
        self.assertEqual(discount.product_id, self.store.discount_product_id)
        self.assertEqual(discount.tax_ids, sale.order_line.filtered(lambda l: l.product_id == self.mug).tax_ids)

    def test_credit_memo_of_an_unknown_invoice_stays_draft(self):
        self.store.refund_post = True
        sale = self.import_without_invoice()
        self.two_invoices(sale)
        memo = {'entity_id': 161, 'increment_id': '100000170', 'order_id': 5221, 'grand_total': 262.0,
                'items': [{'order_item_id': 1, 'qty': 1}]}
        self._sync(self.ticket_order(total_refunded=262.0),
                   {'GET creditmemos': listing([memo]), 'GET invoices': listing([])})
        credit_note = sale.invoice_ids.filtered(lambda m: m.mag_creditmemo_id == '161')
        self.assertEqual(credit_note.state, 'draft', "two invoices have the ticket: the user chooses")
        self.assertFalse(credit_note.reversed_entry_id)
        self.assertTrue(self.env['om.connector.mismatch'].search(
            [('order_id', '=', sale.id), ('message', 'ilike', 'several invoices')]))

    def test_option_keeps_imported_credit_notes_in_draft(self):
        self.store.refund_post = False
        sale = self._sync(self.ticket_order())
        memo = {'entity_id': 162, 'order_id': 5221, 'grand_total': 262.0, 'items': [{'order_item_id': 1, 'qty': 1}]}
        self._sync(self.ticket_order(total_refunded=262.0),
                   {'GET creditmemos': listing([memo]), 'GET invoices': listing([])})
        credit_note = sale.invoice_ids.filtered(lambda m: m.mag_creditmemo_id == '162')
        invoice = sale.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual((credit_note.state, credit_note.reversed_entry_id), ('draft', invoice))
        self.assertAlmostEqual(credit_note.amount_total, 262.0)

    def test_closed_order_is_not_to_invoice_and_locked(self):
        sale = self.import_without_invoice()
        first = sale._create_invoices()
        ticket_line = first.invoice_line_ids.filtered(lambda l: l.product_id == self.mug)
        first.invoice_line_ids = [Command.update(ticket_line.id, {'quantity': 1})]
        first.action_post()
        self.assertEqual(sale.invoice_status, 'to invoice')
        self._sync(self.ticket_order(state='closed', status='closed'), {'GET invoices': listing([])})
        ticket = sale.order_line.filtered(lambda l: l.product_id == self.mug)
        self.assertEqual(ticket.product_uom_qty, 1, "what was invoiced")
        self.assertEqual(sale.invoice_status, 'invoiced')
        self.assertTrue(sale.locked)
        self.assertEqual(first.state, 'posted', "the invoice is left as it is")
        self.assertTrue(sale.message_ids.filtered(lambda m: 'order closed in Magento' in (m.body or '')))

    def test_upgrade_gives_the_stores_the_discount_product(self):
        """ The migration on the stores of the previous version (without the columns). """
        sale = self._sync(self.ticket_order())
        lines = [(line.id, line.price_unit, line.product_uom_qty) for line in sale.order_line]
        product = self.store.discount_product_id
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE om_magento_store DROP COLUMN discount_product_id, DROP COLUMN refund_post")
        self.env['ir.model.data'].search([('module', '=', 'om_connector_base'),
                                          ('name', '=', 'product_connector_discount')]).unlink()
        migrate = load_migration('om_magento', '20.0.1.0.4', 'pre-migrate')
        migrate(self.env.cr, '20.0.1.0.3')
        self.env.invalidate_all()
        self.env.cr.execute("SELECT discount_product_id, refund_post FROM om_magento_store WHERE id = %s",
                            [self.store.id])
        product_id, refund_post = self.env.cr.fetchone()
        new_product = self.env.ref('om_connector_base.product_connector_discount')
        self.assertEqual(product_id, new_product.id)
        self.assertNotEqual(new_product, product, "made when the database has not got it")
        self.assertEqual((new_product.type, new_product.sale_ok, new_product.purchase_ok, new_product.taxes_id.ids,
                          new_product.invoice_policy), ('service', False, False, [], 'order'))
        self.assertTrue(refund_post, "the credit notes are posted as before")
        self.assertEqual([(line.id, line.price_unit, line.product_uom_qty) for line in sale.order_line], lines,
                         "the orders imported before are left as they are")
        self.env.cr.execute("UPDATE om_magento_store SET refund_post = FALSE WHERE id = %s", [self.store.id])
        migrate(self.env.cr, '20.0.1.0.3')
        self.env.cr.execute("SELECT discount_product_id, refund_post FROM om_magento_store WHERE id = %s",
                            [self.store.id])
        self.assertEqual(self.env.cr.fetchone(), (new_product.id, False), "run again, nothing changes")

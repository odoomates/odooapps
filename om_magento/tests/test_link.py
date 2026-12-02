from odoo import fields
from odoo.tests import tagged

from .common import filters_of, item, listing, mock_magento, order
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestLinkExistingRecords(MagentoOrderCase):
    """ Link Existing Records: a dry run that writes nothing, a confirmation that writes only the links
    of the connector, ambiguous matches never linked, and a second run that links nothing new. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.jane = Partner.create({'name': 'Jane Doe', 'email': 'Jane@Example.com'})
        cls.bob1 = Partner.create({'name': 'Bob One', 'email': 'bob@example.com'})
        cls.bob2 = Partner.create({'name': 'Bob Two', 'email': 'bob@example.com'})
        # an order of Magento made in Odoo before the connector: #000000005, invoiced, partly refunded
        cls.sale = cls.SaleOrder.create({
            'partner_id': cls.jane.id, 'client_order_ref': '#000000005',
            'order_line': [fields.Command.create({'product_id': cls.mug.id, 'product_uom_qty': 2,
                                                  'price_unit': 10.0, 'tax_ids': False})]})
        cls.sale.action_confirm()
        cls.invoice = cls.sale._create_invoices()
        cls.invoice.action_post()
        cls.credit_note = cls.sale._connector_credit_note([(cls.sale.order_line, 1)], 10.0, '100000001')
        cls.customers = [
            {'id': 21, 'email': 'jane@example.com', 'firstname': 'Jane', 'lastname': 'Doe',
             'created_at': '2025-01-01 10:00:00'},
            {'id': 22, 'email': 'bob@example.com', 'firstname': 'Bob', 'lastname': 'Stone',
             'created_at': '2025-01-02 10:00:00'},
            {'id': 23, 'email': 'nobody@example.com', 'firstname': 'No', 'lastname': 'Body',
             'created_at': '2025-01-03 10:00:00'},
        ]
        cls.orders = [
            {'entity_id': 5, 'increment_id': '000000005', 'created_at': '2025-02-01 10:00:00', 'grand_total': 20.0},
            {'entity_id': 6, 'increment_id': '000000006', 'created_at': '2025-02-02 10:00:00', 'grand_total': 9.0},
        ]
        cls.invoices = [{'entity_id': 41, 'increment_id': '000000041', 'order_id': 5, 'grand_total': 20.0,
                         'created_at': '2025-02-01 11:00:00'}]
        cls.memos = [{'entity_id': 51, 'increment_id': '100000001', 'order_id': 5, 'grand_total': 10.0,
                      'created_at': '2025-02-03 11:00:00'}]

    def _routes(self):
        return {
            'GET customers/search': listing(self.customers),
            'GET orders': listing(self.orders),
            'GET invoices': listing(self.invoices),
            'GET creditmemos': listing(self.memos),
        }

    def _wizard(self, **vals):
        action = self.store.action_connector_link_records()
        wizard = self.env['om.connector.link.wizard'].browse(action['res_id'])
        wizard.write(vals)
        return wizard

    def _dry_run(self, wizard=None):
        wizard = wizard or self._wizard()
        with mock_magento(self._routes()) as fake:
            wizard.action_dry_run()
        self.fake = fake
        return wizard

    def _snapshot(self):
        """ What the wizard must not write: the records of each model and the business fields of the
        records it matches. """
        counts = {model: self.env[model].with_context(active_test=False).search_count([]) for model in (
            'res.partner', 'sale.order', 'account.move', 'account.move.line', 'account.payment',
            'om.magento.customer', 'om.connector.job', 'mail.message')}
        values = {
            'partners': [(p.name, p.email, p.ref, p.category_id.ids) for p in self.jane | self.bob1 | self.bob2],
            'sale': (self.sale.name, self.sale.state, self.sale.amount_total, self.sale.partner_id.id,
                     self.sale.client_order_ref, self.sale.invoice_status),
            'moves': [(m.name, m.state, m.amount_total, m.payment_state, m.ref)
                      for m in self.invoice | self.credit_note],
        }
        links = (self.sale.mag_store_id.id, self.sale.mag_order_id, self.invoice.mag_invoice_id,
                 self.credit_note.mag_creditmemo_id)
        return counts, values, links

    def _status(self, wizard):
        return {(line.kind, line.external_id): line.status for line in wizard.line_ids}

    def test_dry_run_writes_nothing(self):
        before = self._snapshot()
        wizard = self._dry_run()
        self.assertEqual(self._snapshot(), before, "a dry run writes nothing")
        self.assertEqual(self._status(wizard), {
            ('customer', '21'): 'matched', ('customer', '22'): 'ambiguous', ('customer', '23'): 'not_found',
            ('order', '5'): 'matched', ('order', '6'): 'not_found',
            ('invoice', '41'): 'matched', ('refund', '51'): 'matched',
        })
        lines = {line.external_id: line for line in wizard.line_ids}
        self.assertIn('email jane@example.com', lines['21'].reason)
        self.assertEqual(lines['21'].record_name, self.jane.display_name)
        self.assertIn('Bob One', lines['22'].candidate_names)
        self.assertIn('customer reference #000000005', lines['5'].reason)
        self.assertIn('total', lines['41'].reason, "the only invoice of the order with this total")
        self.assertIn('number 100000001', lines['51'].reason)
        self.assertEqual(wizard.matched_count, 4)
        self.assertEqual(wizard.ambiguous_count, 1)
        self.assertEqual(wizard.not_found_count, 2)
        self.assertFalse([path for path in self.fake.paths() if not path.startswith('GET ')], "reads only")

    def test_confirm_links_only_and_second_run_links_nothing(self):
        counts, values, _links = self._snapshot()
        wizard = self._dry_run()
        wizard.action_confirm()
        self.assertEqual(wizard.done_count, 4)
        after_counts, after_values, links = self._snapshot()
        counts['om.magento.customer'] += 1  # the binding of Jane, the only record created
        self.assertEqual(after_counts, counts, "nothing created but the customer binding")
        self.assertEqual(after_values, values, "no contact, order or entry changed")
        self.assertEqual(links, (self.store.id, '5', '41', '51'))
        self.assertEqual(self.sale.mag_order_number, '000000005')
        Binding = self.env['om.magento.customer']
        self.assertEqual(Binding._connector_find(self.store, 21).partner_id, self.jane)
        self.assertFalse(Binding._connector_find(self.store, 22), "an ambiguous match is never linked")
        self.assertFalse(Binding._connector_find(self.store, 23))
        # a second run finds them linked and links nothing new
        wizard = self._dry_run()
        self.assertEqual(wizard.matched_count, 0)
        self.assertEqual(self._status(wizard), {
            ('customer', '21'): 'linked', ('customer', '22'): 'ambiguous', ('customer', '23'): 'not_found',
            ('order', '5'): 'linked', ('order', '6'): 'not_found', ('invoice', '41'): 'linked',
            ('refund', '51'): 'linked',
        })
        before = self._snapshot()
        wizard.action_confirm()
        self.assertEqual(self._snapshot(), before)

    def test_unticked_line_not_linked(self):
        wizard = self._dry_run()
        wizard.line_ids.filtered(lambda l: l.kind == 'order').to_link = False
        wizard.action_confirm()
        self.assertFalse(self.sale.mag_order_id)
        self.assertFalse(self.invoice.mag_invoice_id, "an invoice is linked with its order only")
        self.assertFalse(self.credit_note.mag_creditmemo_id)
        self.assertEqual(set(wizard.line_ids.filtered(lambda l: l.kind in ('invoice', 'refund')).mapped('status')),
                         {'skipped'})

    def test_sync_updates_linked_records(self):
        self._dry_run().action_confirm()
        count = self.SaleOrder.search_count([])
        data = order(entity_id=5, status='holded', state='holded', paid=False, customer_id=21,
                     items=[item(1, 10, 'MUG-1', 2, 10.0)], total=20.0)
        result = self._sync(data)
        self.assertEqual(result, self.sale, "the linked order is updated, not imported again")
        self.assertEqual(self.SaleOrder.search_count([]), count)
        self.assertEqual((self.sale.mag_status, self.sale.mag_state), ('holded', 'holded'))
        self.assertEqual(len(self.sale.invoice_ids), 2, "no new invoice nor credit note")
        partners = self.env['res.partner'].search_count([])
        customer = dict(self.customers[0], addresses=[])
        partner = self.env['om.magento.customer']._mag_import_customer(self.store, 21, data=customer)
        self.assertEqual(partner, self.jane, "the linked customer is updated, not created again")
        self.assertEqual(self.env['res.partner'].search_count([]), partners)

    def test_reference_prefix_order_prefix_and_conflicts(self):
        self.store.write({'partner_ref_prefix': 'MAG-', 'order_prefix': 'MG'})
        by_ref = self.env['res.partner'].create({'name': 'Ref Customer', 'email': 'other@example.com',
                                                 'ref': 'MAG-23'})
        named = self.SaleOrder.create({'partner_id': self.jane.id, 'name': 'MG000000006'})
        # Jane already linked to another Magento customer: not linked again
        self.env['om.magento.customer'].create({'store_id': self.store.id, 'external_id': '99',
                                                'partner_id': self.jane.id})
        wizard = self._dry_run(self._wizard(link_invoice=False, link_refund=False))
        lines = {line.external_id: line for line in wizard.line_ids}
        self.assertEqual((lines['23'].status, lines['23'].record_name), ('matched', by_ref.display_name))
        self.assertIn('reference MAG-23', lines['23'].reason)
        self.assertEqual(lines['21'].status, 'ambiguous', "already linked to customer 99")
        self.assertIn('99', lines['21'].reason)
        self.assertEqual((lines['6'].status, lines['6'].record_name), ('matched', 'MG000000006'))
        self.assertIn('order name MG000000006', lines['6'].reason)
        wizard.action_confirm()
        self.assertEqual(named.mag_order_id, '6')
        self.assertEqual(by_ref.ref, 'MAG-23', "unchanged")

    def test_same_record_for_two_shop_records_is_ambiguous(self):
        self.orders.append({'entity_id': 7, 'increment_id': '#000000005', 'created_at': '2025-02-03 10:00:00',
                            'grand_total': 20.0})
        try:
            wizard = self._dry_run(self._wizard(link_customer=False, link_invoice=False, link_refund=False))
        finally:
            self.orders.pop()
        self.assertEqual(self._status(wizard), {('order', '5'): 'ambiguous', ('order', '6'): 'not_found',
                                                ('order', '7'): 'ambiguous'})

    def test_pages_limit_period_and_background(self):
        pages = {1: self.orders[:1], 2: self.orders[1:]}

        def answer(params, body):
            return listing(pages[min(int(params['searchCriteria[currentPage]']), 2)], total=2)

        routes = {'GET orders': answer}
        wizard = self._wizard(link_customer=False, link_invoice=False, link_refund=False, limit=1,
                              date_from='2025-02-01', date_to='2025-02-28')
        with mock_magento(routes) as fake:
            wizard.with_context(om_magento_page_size=1, tz='UTC').action_dry_run()
        self.assertEqual(len(wizard.line_ids), 1, "at most the limit")
        self.assertIn('1 of 2', wizard.summary)
        params = fake.params('GET orders')[0]
        self.assertEqual(filters_of(params)['created_at'], ('2025-02-28 23:59:59', 'lteq'),
                         "the last filter on created_at: the end of the last day")
        self.assertEqual(params['searchCriteria[sortOrders][0][field]'], 'created_at')
        # in the background: every page, the matches linked
        wizard.action_link_in_background()
        job = self.env['om.connector.job'].search([('method_name', '=', '_connector_job_link_records')])
        self.assertEqual(len(job), 1)
        with mock_magento(routes) as fake:
            job.with_context(om_magento_page_size=1).action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(len(fake.params('GET orders')), 2, "two pages")
        self.assertIn('1 linked', job.result)
        self.assertEqual(self.sale.mag_order_id, '5')

    def _counts(self):
        return {model: self.env[model].search_count([]) for model in (
            'account.move', 'account.move.line', 'account.payment', 'stock.picking')}

    def test_linked_orders_update_only(self):
        """ A linked order is updated (status, notes) but its invoices, payments, refunds and deliveries are
        never made by the sync, even when Magento says it is paid, invoiced, complete and refunded. """
        draft = self.SaleOrder.create({
            'partner_id': self.jane.id, 'client_order_ref': '#000000006',
            'order_line': [fields.Command.create({'product_id': self.mug.id, 'product_uom_qty': 1,
                                                  'price_unit': 9.0, 'tax_ids': False})]})
        self._dry_run().action_confirm()
        self.assertTrue(self.sale.connector_update_only)
        self.assertTrue(draft.connector_update_only)
        self.assertEqual(draft.mag_order_id, '6')
        counts = self._counts()
        moves = [(m.id, m.state, m.payment_state, m.amount_residual) for m in self.sale.invoice_ids]
        self.assertTrue(self.store.workflow_id.register_payment, "the workflow pays the paid orders")
        memos = [dict(self.memos[0]), {'entity_id': 52, 'increment_id': '100000002', 'order_id': 5,
                                       'grand_total': 5.0, 'items': []}]
        complete = order(entity_id=5, status='complete', state='complete', paid=True, customer_id=21,
                         items=[item(1, 10, 'MUG-1', 2, 10.0)], total=20.0, refunded=15.0)
        self.assertEqual(self._sync(complete, {'GET creditmemos': listing(memos)}), self.sale)
        paid = order(entity_id=6, status='processing', state='processing', paid=True, customer_id=21,
                     items=[item(1, 10, 'MUG-1', 1, 9.0)], total=9.0)
        self.assertEqual(self._sync(paid), draft)
        self.assertEqual(self._counts(), counts, "no invoice, credit note, payment or delivery made")
        self.assertEqual([(m.id, m.state, m.payment_state, m.amount_residual) for m in self.sale.invoice_ids], moves)
        self.assertEqual(draft.state, 'draft', "not confirmed")
        self.assertFalse(self.sale.picking_ids.filtered(lambda p: p.state == 'done'), "not delivered")
        self.assertEqual((self.sale.mag_status, self.sale.mag_paid, draft.mag_status, draft.mag_paid),
                         ('complete', True, 'processing', True), "the status is updated")
        self.assertIn('100000002', self.sale.message_ids[0].body, "the new credit memo is noted")
        self.assertIn('52', self.sale.mag_creditmemo_ids.split())
        notes = len(self.sale.message_ids)
        self._sync(complete, {'GET creditmemos': listing(memos)})
        self.assertEqual(len(self.sale.message_ids), notes, "noted once")
        self.assertEqual(self._counts(), counts)

    def test_linked_order_canceled_in_magento(self):
        """ A linked order canceled in Magento: its posted invoice is never reset to draft; an order
        without a posted invoice is canceled. """
        invoiced = self.SaleOrder.create({
            'partner_id': self.jane.id, 'client_order_ref': '#000000006',
            'order_line': [fields.Command.create({'product_id': self.mug.id, 'product_uom_qty': 1,
                                                  'price_unit': 9.0, 'tax_ids': False})]})
        invoiced.action_confirm()
        invoice = invoiced._create_invoices()
        invoice.action_post()
        draft = self.SaleOrder.create({
            'partner_id': self.jane.id, 'client_order_ref': '#000000007',
            'order_line': [fields.Command.create({'product_id': self.mug.id, 'product_uom_qty': 1,
                                                  'price_unit': 9.0, 'tax_ids': False})]})
        self.orders.append({'entity_id': 7, 'increment_id': '000000007', 'created_at': '2025-02-03 10:00:00',
                            'grand_total': 9.0})
        try:
            self._dry_run(self._wizard(link_customer=False, link_invoice=False, link_refund=False)).action_confirm()
        finally:
            self.orders.pop()
        self.assertEqual((invoiced.mag_order_id, draft.mag_order_id), ('6', '7'))
        self._sync(order(entity_id=6, status='canceled', state='canceled', paid=False, customer_id=21, total=9.0))
        self.assertEqual(invoice.state, 'posted', "the posted invoice is never reset")
        self.assertEqual(invoiced.state, 'sale')
        self.assertTrue(invoiced.mag_cancelled)
        self._sync(order(entity_id=7, status='canceled', state='canceled', paid=False, customer_id=21, total=9.0))
        self.assertEqual(draft.state, 'cancel')

    def test_imported_order_keeps_its_workflow(self):
        """ The orders imported (not linked) still follow their workflow: invoiced, paid, delivered. """
        sale = self._sync(order(entity_id=8, status='complete', state='complete', paid=True,
                                items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0))
        self.assertFalse(sale.connector_update_only)
        self.assertEqual(sale.invoice_ids.state, 'posted')
        self.assertIn(sale.invoice_ids.payment_state, ('paid', 'in_payment'))
        self.assertEqual(set(sale.picking_ids.mapped('state')), {'done'})

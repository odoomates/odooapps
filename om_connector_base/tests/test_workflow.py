from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWorkflowInvoiceJournal(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Mug', 'list_price': 10.0, 'invoice_policy': 'order', 'taxes_id': False})
        cls.partner = cls.env['res.partner'].create({'name': 'Shop customer'})
        cls.default_journal = cls.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.shop_journal = cls.env['account.journal'].create({
            'name': 'Shop Invoices', 'code': 'SHOPI', 'type': 'sale', 'company_id': cls.env.company.id})
        cls.workflow = cls.env['om.connector.order.workflow'].create({
            'name': 'Paid online', 'register_payment': False})

    def _order(self):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 10.0})],
        })

    def test_default_sales_journal(self):
        invoices = self.workflow._connector_process(self._order())
        self.assertEqual(invoices.journal_id, self.default_journal, "no journal set: the default sales journal")

    def test_invoice_journal_of_the_workflow(self):
        self.workflow.invoice_journal_id = self.shop_journal
        order = self._order()
        invoices = self.workflow._connector_process(order)
        self.assertEqual(invoices.journal_id, self.shop_journal)
        self.assertEqual(invoices.state, 'posted')
        # an invoice made later for the order goes to the same journal
        order.order_line = [Command.create({'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 5.0})]
        self.assertEqual(order._create_invoices().journal_id, self.shop_journal)

    def test_journal_of_the_order_kept(self):
        self.workflow.invoice_journal_id = self.shop_journal
        other = self.env['account.journal'].create({'name': 'Other', 'code': 'OTHI', 'type': 'sale'})
        order = self._order()
        order.journal_id = other
        self.assertEqual(self.workflow._connector_process(order).journal_id, other)

    def test_invoice_on_the_order_date(self):
        """ Confirming the order does not move its date: the invoice is dated on the day of the shop. """
        self.workflow.invoice_date_is_order_date = True
        order = self._order()
        order.date_order = '2026-11-16 09:00:00'
        invoices = self.workflow._connector_process(order)
        self.assertEqual(str(order.date_order), '2026-11-16 09:00:00')
        self.assertEqual(str(invoices.invoice_date), '2026-11-16')


@tagged('post_install', '-at_install')
class TestDeliverShippedOrder(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.product = cls.env['product.product'].create({
            'name': 'Mug', 'list_price': 10.0, 'is_storable': True, 'taxes_id': False})
        cls.env['stock.quant']._update_available_quantity(cls.product, cls.warehouse.lot_stock_id, 10)
        cls.partner = cls.env['res.partner'].create({'name': 'Shop customer'})

    def _deliver(self, steps):
        self.warehouse.delivery_steps = steps
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'warehouse_id': self.warehouse.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 2, 'price_unit': 10.0})],
        })
        order.action_confirm()
        done = order._connector_deliver()
        self.assertEqual(order.order_line.qty_delivered, 2, "shipped by the shop: delivered to the customer")
        self.assertEqual(set(order.picking_ids.mapped('state')), {'done'}, "every step of the delivery is done")
        self.assertEqual(done, order.picking_ids)
        return order

    def test_deliver_in_one_step(self):
        self.assertEqual(len(self._deliver('ship_only').picking_ids), 1)

    def test_deliver_in_two_steps(self):
        self.assertEqual(len(self._deliver('pick_ship').picking_ids), 2)

    def test_deliver_in_three_steps(self):
        self.assertEqual(len(self._deliver('pick_pack_ship').picking_ids), 3)

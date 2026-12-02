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

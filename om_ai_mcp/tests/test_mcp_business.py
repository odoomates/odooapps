from odoo.tests import TransactionCase, tagged

from .common import McpCommon

BUSINESS_GROUPS = {
    'sale.order': 'sales_team.group_sale_salesman_all_leads',
    'stock.picking': 'stock.group_stock_user',
    'account.move': 'account.group_account_invoice',
    'crm.lead': 'sales_team.group_sale_salesman_all_leads',
    'project.task': 'project.group_project_user',
}


@tagged('post_install', '-at_install')
class TestMcpBusinessTools(McpCommon, TransactionCase):
    """The ready-made business tools, each when its app is installed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()
        for model_name, group in BUSINESS_GROUPS.items():
            if model_name in cls.env:
                cls.mcp_user.group_ids |= cls.env.ref(group)
        cls.business_tools = cls.env['om.ai.tool'].with_context(active_test=False).search([
            ('code', 'in', ('confirm_quotation', 'validate_delivery', 'post_invoice', 'register_payment',
                            'create_lead', 'create_task'))])

    def allow(self, model_name, **permissions):
        if model_name not in self.env:
            self.skipTest('%s is not installed' % model_name)
        self.business_tools.active = True
        return self.env['om.mcp.model.access'].create(dict(
            permissions, model_id=self.env['ir.model']._get_id(model_name)))

    def test_off_by_default_and_needs_permission(self):
        self.assertEqual(len(self.business_tools), 6)
        self.assertFalse(any(self.business_tools.mapped('active')))
        if 'sale.order' in self.env:
            self.env['om.mcp.model.access'].create({
                'model_id': self.env['ir.model']._get_id('sale.order'), 'perm_method': True})
            self.assertNotIn('confirm_quotation', self.tool_names())
            access = self.allow('product.product')
            self.assertIn('confirm_quotation', self.tool_names())
            access = self.env['om.mcp.model.access'].search([('model', '=', 'sale.order')])
            self.assertIn('confirm_quotation', self.tool_names())
            self.assertNotIn('confirm_quotation', self.tool_names(read_only=True))
            access.perm_method = False
            self.assertNotIn('confirm_quotation', self.tool_names())

    def _product(self):
        return self.env['product.product'].create({'name': 'MCP Product', 'list_price': 100, 'type': 'consu'})

    def test_confirm_quotation_and_delivery(self):
        self.allow('sale.order', perm_method=True)
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self._product().id, 'product_uom_qty': 2})],
        })
        error, data, _info, _result = self.call('confirm_quotation', {'order_ids': [order.id]})
        self.assertFalse(error, data)
        self.assertEqual(order.state, 'sale')
        error, data, _info, _result = self.call('confirm_quotation', {'order_ids': [order.id]})
        self.assertTrue(error)
        if 'stock.picking' not in self.env or not order.picking_ids:
            return
        self.allow('stock.picking', perm_method=True)
        picking = order.picking_ids[:1]
        error, data, _info, _result = self.call('validate_delivery', {'picking_id': picking.id})
        self.assertFalse(error, data)
        self.assertEqual(picking.state, 'done')

    def test_invoice_post_and_payment(self):
        self.allow('account.move', perm_method=True)
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner.id,
            'invoice_line_ids': [(0, 0, {'name': 'Service', 'quantity': 1, 'price_unit': 100, 'tax_ids': []})],
        })
        error, data, _info, _result = self.call('post_invoice', {'invoice_ids': [invoice.id]})
        self.assertFalse(error, data)
        self.assertEqual(invoice.state, 'posted')
        error, data, _info, _result = self.call('register_payment', {'invoice_id': invoice.id, 'amount': 40})
        self.assertFalse(error, data)
        payment = self.env['account.payment'].search([('partner_id', '=', self.partner.id)], order='id desc', limit=1)
        self.assertEqual(payment.amount, 40)
        self.assertNotEqual(payment.state, 'draft')
        if payment.move_id:
            # without an outstanding account the payment makes no journal entry and the invoice waits
            self.assertEqual(invoice.amount_residual, 60)

    def test_create_lead_and_task(self):
        self.allow('crm.lead', perm_create=True)
        error, data, _info, _result = self.call('create_lead', {
            'name': 'Big deal', 'email': 'buyer@example.com', 'expected_revenue': 5000})
        self.assertFalse(error, data)
        lead = self.env['crm.lead'].browse(data['created'][0]['id'])
        self.assertEqual((lead.name, lead.email_from), ('Big deal', 'buyer@example.com'))

    def test_create_task(self):
        self.allow('project.task', perm_create=True)
        project = self.env['project.project'].create({'name': 'MCP Project'})
        error, data, _info, _result = self.call('create_task', {
            'name': 'Call back', 'project': 'MCP Project', 'assignee': self.mcp_user.id})
        self.assertFalse(error, data)
        task = self.env['project.task'].browse(data['created'][0]['id'])
        self.assertEqual(task.project_id, project)
        self.assertEqual(task.user_ids, self.mcp_user)

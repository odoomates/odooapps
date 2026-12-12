from odoo import Command, fields

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class OmCommissionCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('sales_team.group_sale_manager')
        salesman = cls.env.ref('sales_team.group_sale_salesman')
        cls.seller_1 = cls._create_seller('seller_1', salesman)
        cls.seller_2 = cls._create_seller('seller_2', salesman)
        cls.leader = cls._create_seller('leader', salesman)
        cls.team = cls.env['crm.team'].create({
            'name': 'Commission Team',
            'user_id': cls.leader.id,
            'crm_team_member_ids': [Command.create({'user_id': cls.seller_1.id}),
                                    Command.create({'user_id': cls.seller_2.id})],
        })
        cls.reseller = cls.env['res.partner'].create({'name': 'Reseller'})
        cls.customer = cls.env['res.partner'].create({'name': 'Customer'})
        cls.chair = cls._create_product(name='Chair', list_price=100.0, standard_price=60.0, taxes_id=False)
        cls.desk = cls._create_product(name='Desk', list_price=500.0, standard_price=0.0, taxes_id=False)

    @classmethod
    def _create_seller(cls, login, group):
        return cls.env['res.users'].create({
            'name': login.replace('_', ' ').title(),
            'login': login,
            'group_ids': [Command.set(group.ids)],
            'company_id': cls.env.company.id,
            'company_ids': [Command.set(cls.env.company.ids)],
        })

    @classmethod
    def _create_plan(cls, **values):
        values.setdefault('name', 'Plan')
        if 'rule_ids' not in values and values.get('commission_type', 'rules') == 'rules':
            values['rule_ids'] = [Command.create({'applies_on': 'all', 'compute_type': 'revenue', 'rate': 10.0})]
        return cls.env['om.commission.plan'].create(values)

    def _order(self, lines, user=None, day='2026-01-10', partner=None, confirm=True, **values):
        order = self.env['sale.order'].create({
            'partner_id': (partner or self.customer).id,
            'user_id': (user or self.seller_1).id,
            'team_id': self.team.id,
            'order_line': [Command.create({'product_id': product.id, 'product_uom_qty': qty, 'tax_ids': False})
                           for product, qty in lines],
            **values,
        })
        if confirm:
            order.action_confirm()
            order.date_order = fields.Datetime.to_datetime(day).replace(hour=10)
        return order

    def _invoice_order(self, order, day):
        invoice = order._create_invoices()
        invoice.invoice_date = day
        invoice.action_post()
        return invoice

    def _invoice(self, lines, user=None, day='2026-01-15', currency=None, partner=None, move_type='out_invoice',
                 **values):
        invoice = self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': (partner or self.customer).id,
            'invoice_user_id': (user or self.seller_1).id,
            'team_id': self.team.id,
            'invoice_date': day,
            'currency_id': (currency or self.env.company.currency_id).id,
            'invoice_line_ids': [Command.create({'product_id': product.id, 'quantity': qty, 'price_unit': price,
                                                 'tax_ids': False})
                                 for product, qty, price in lines],
            **values,
        })
        invoice.action_post()
        return invoice

    def _refund(self, invoice, day, quantity=None):
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({
                'date': day, 'journal_id': invoice.journal_id.id, 'reason': 'Return'})
        refund = self.env['account.move'].browse(reversal.refund_moves()['res_id'])
        if quantity is not None:
            refund.invoice_line_ids.quantity = quantity
        refund.invoice_date = day
        refund.action_post()
        return refund

    def _pay(self, invoice, day, amount=None):
        values = {'payment_date': day}
        if amount is not None:
            values['amount'] = amount
        return self._register_payment(invoice, **values)

    def _compute(self, plans, date_from='2026-01-01', date_to='2026-03-31'):
        return plans._compute_commissions(fields.Date.to_date(date_from), fields.Date.to_date(date_to))

    def _lines(self, plan, **filters):
        domain = [('plan_id', '=', plan.id)] + [(key, '=', value) for key, value in filters.items()]
        return self.env['om.commission.line'].search(domain)

    def _total(self, plan, **filters):
        return round(sum(self._lines(plan, **filters).mapped('amount')), 2)

    def _settle(self, date_to, date_from='2026-01-01', payout_method='manual'):
        """Create and approve the statements of every commission not settled up to a date."""
        wizard = self.env['om.commission.statement.wizard'].create({
            'date_from': date_from, 'date_to': date_to, 'recompute': False, 'payout_method': payout_method})
        statements = self.env['om.commission.statement'].search(wizard.action_create()['domain'])
        statements.action_approve()
        return statements

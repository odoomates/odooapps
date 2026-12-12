from odoo import fields, models
from odoo.fields import Domain


class OmCommissionPlan(models.Model):
    _inherit = 'om.commission.plan'

    include_pos_orders = fields.Boolean(
        string='Include POS Orders', tracking=True,
        help='Also count the Point of Sale orders that are not invoiced, at the order date: they are paid at the '
             'till. Invoiced orders count with their invoice.')

    def _get_commission_sources(self, date_from, date_to):
        sources = super()._get_commission_sources(date_from, date_to)
        if self.base != 'order' and self.include_pos_orders:
            sources += self._get_pos_sources(date_from, date_to)
        return sources

    def _get_pos_sources(self, date_from, date_to):
        """Point of Sale lines of the period whose order is not invoiced."""
        self.ensure_one()
        sources = []
        domain = Domain('id', '<', 0) & self._get_sale_scope_domain()
        for row in self._get_sale_report_rows(date_from, date_to, domain):
            source = self._prepare_sale_report_source(row)
            if source and not source['pos_order'].account_move:
                sources.append(source)
        return sources

    def _get_sale_scope_domain(self):
        domain = super()._get_sale_scope_domain()
        if self.plan_type == 'user':
            # The salesperson of a POS order can be the user of its employee: checked on each order.
            domain |= Domain('id', '<', 0)
        return domain

    def _get_invoice_scope_domain(self):
        domain = super()._get_invoice_scope_domain()
        if self.plan_type == 'user':
            domain |= Domain('move_id.pos_order_ids', '!=', False)
        return domain

    def _prepare_invoice_source(self, line, date):
        source = super()._prepare_invoice_source(line, date)
        orders = line.move_id.sudo().pos_order_ids
        if orders:
            users = self.env['res.users'].union(order._om_commission_salesperson() for order in orders)
            source['user'] = users if len(users) <= 1 else source['user']
        return source

    def _prepare_sale_report_source(self, row):
        if row.id >= 0:
            return super()._prepare_sale_report_source(row)
        line = self.env['pos.order.line'].browse(-row.id)
        order = line.order_id
        partner = order.partner_id
        return {
            'key': f'posl,{line.id}',
            'date': row.date.date(),
            'name': f'{order.name} - {row.product_id.display_name or ""}'.strip(' -'),
            'user': order._om_commission_salesperson(),
            'team': row.team_id,
            'referrer': partner.om_referrer_id or partner.commercial_partner_id.om_referrer_id,
            'customer': row.commercial_partner_id,
            'product': row.product_id,
            'quantity': row.product_uom_qty,
            'revenue': row.price_subtotal,
            'cost': self._get_pos_row_cost(row, line),
            'move': self.env['account.move'],
            'order': self.env['sale.order'],
            'pos_order': order,
            'reversed_move': line.refunded_orderline_id.order_id,
        }

    def _get_pos_row_cost(self, row, line):
        """Cost of the line in the currency of the company: the cost the Point of Sale stored on the line, or the
        cost of the product while the session is open and the line has no cost yet."""
        if line.is_total_cost_computed:
            return row.price_subtotal - row.margin
        product = row.product_id
        return product.with_company(self.company_id).standard_price * row.product_uom_qty

    def _prepare_line_values(self, source, holder, user, partner, role, rate, amount, rule, start, end,
                             locked_documents):
        vals = super()._prepare_line_values(
            source, holder, user, partner, role, rate, amount, rule, start, end, locked_documents)
        if source.get('pos_order'):
            vals['pos_order_id'] = source['pos_order'].id
        return vals

    def _prepare_clawback_values(self, line, factor, today, start, end):
        vals = super()._prepare_clawback_values(line, factor, today, start, end)
        vals['pos_order_id'] = line.pos_order_id.id
        return vals

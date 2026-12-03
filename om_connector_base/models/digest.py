from odoo import fields, models
from odoo.fields import Domain

# the KPIs of the shops
SHOP_KPIS = [
    'kpi_om_connector_revenue',
    'kpi_om_connector_orders',
    'kpi_om_connector_average',
    'kpi_om_connector_shipped',
    'kpi_om_connector_ontime',
    'kpi_om_connector_late',
    'kpi_om_connector_cancelled',
    'kpi_om_connector_refunds',
]


class DigestDigest(models.Model):
    """ The orders of all the shops connected (Shopify, WooCommerce, Magento…) in the KPI digest. An
    order of a shop is one that a connector imported (see ``sale.order._connector_shop_order_domain``). """
    _inherit = 'digest.digest'

    kpi_om_connector_revenue = fields.Boolean(string='Shops: Revenue')
    kpi_om_connector_revenue_value = fields.Monetary(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_orders = fields.Boolean(string='Shops: Orders')
    kpi_om_connector_orders_value = fields.Integer(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_average = fields.Boolean(string='Shops: Average Order')
    kpi_om_connector_average_value = fields.Monetary(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_shipped = fields.Boolean(string='Shops: Deliveries Done')
    kpi_om_connector_shipped_value = fields.Integer(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_ontime = fields.Boolean(string='Shops: On-Time Deliveries (%)')
    kpi_om_connector_ontime_value = fields.Float(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_late = fields.Boolean(string='Shops: Late Deliveries')
    kpi_om_connector_late_value = fields.Integer(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_cancelled = fields.Boolean(string='Shops: Cancelled Orders')
    kpi_om_connector_cancelled_value = fields.Integer(compute='_compute_kpi_om_connector_values')
    kpi_om_connector_refunds = fields.Boolean(string='Shops: Refunds')
    kpi_om_connector_refunds_value = fields.Monetary(compute='_compute_kpi_om_connector_values')

    def _compute_kpi_om_connector_values(self):
        start, end, companies = self._get_kpi_compute_parameters()
        values = {company: self._connector_kpi_values(company, start, end) for company in companies}
        for digest in self:
            for name, value in values[digest.company_id or self.env.company].items():
                digest[f'{name}_value'] = value

    def _connector_kpi_values(self, company, start, end):
        """ ``{kpi: value}`` of the orders of the shops of ``company`` between ``start`` and ``end``:

        - revenue, orders, average order: the confirmed orders of the period (untaxed, in the currency
          of the company);
        - cancelled: the orders of the period cancelled since;
        - deliveries done: the deliveries of the orders of the shops done in the period; on time
          (%): those done by the date promised to the customer (the delivery date of the order, else
          its expected date);
        - late deliveries: the deliveries not done whose promised date is before the end of the period;
        - refunds: the credit notes of the orders of the shops posted in the period, untaxed. """
        SaleOrder = self.env['sale.order']
        shop = Domain(SaleOrder._connector_shop_order_domain())
        in_company = Domain('company_id', '=', company.id)
        period = Domain('date_order', '>=', start) & Domain('date_order', '<', end)
        orders = SaleOrder.search(shop & in_company & period & Domain('state', '=', 'sale'))
        revenue = sum(order.currency_id._convert(order.amount_untaxed, company.currency_id, company,
                                                 order.date_order.date()) for order in orders)
        cancelled = SaleOrder.search_count(shop & in_company & period & Domain('state', '=', 'cancel'))
        Picking = self.env['stock.picking']
        deliveries = Domain('picking_type_code', '=', 'outgoing') & Domain('company_id', '=', company.id) \
            & Domain('sale_id', 'any', shop)
        done = Picking.search(deliveries & Domain('state', '=', 'done') & Domain('date_done', '>=', start)
                              & Domain('date_done', '<', end))

        def promised(picking):
            order = picking.sale_id
            return order.commitment_date or order.expected_date

        on_time = done.filtered(lambda p: not promised(p) or p.date_done <= promised(p))
        end_date = fields.Datetime.to_datetime(end)
        open_deliveries = Picking.search(deliveries & Domain('state', 'not in', ('done', 'cancel')))
        late = open_deliveries.filtered(lambda p: promised(p) and promised(p) < end_date)
        refunds = self.env['account.move'].search(
            Domain('move_type', '=', 'out_refund') & Domain('state', '=', 'posted')
            & Domain('company_id', '=', company.id) & Domain('date', '>=', start) & Domain('date', '<', end)
            & Domain('line_ids.sale_line_ids.order_id', 'any', shop))
        return {
            'kpi_om_connector_revenue': company.currency_id.round(revenue),
            'kpi_om_connector_orders': len(orders),
            'kpi_om_connector_average': company.currency_id.round(revenue / len(orders)) if orders else 0.0,
            'kpi_om_connector_shipped': len(done),
            'kpi_om_connector_ontime': round(100.0 * len(on_time) / len(done), 2) if done else 0.0,
            'kpi_om_connector_late': len(late),
            'kpi_om_connector_cancelled': cancelled,
            'kpi_om_connector_refunds': company.currency_id.round(-sum(refunds.mapped('amount_untaxed_signed'))),
        }

    def _connector_kpi_orders(self, field_name, domain):
        """ For a connector's own KPI: the confirmed orders of ``domain`` in the period in ``field_name``. """
        self._calculate_company_based_kpi('sale.order', field_name, date_field='date_order',
                                          additional_domain=[*domain, ('state', '=', 'sale')])

    def _compute_kpis_actions(self, company, user):
        res = super()._compute_kpis_actions(company, user)
        for kpi in SHOP_KPIS:
            res[kpi] = 'sale.action_orders'
        return res

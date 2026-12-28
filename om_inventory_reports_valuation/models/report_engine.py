from collections import defaultdict

from odoo import api, fields, models


class OmInventoryReport(models.AbstractModel):
    _inherit = 'om.inventory.report'

    @api.model
    def _om_unit_costs(self, product_ids, at, options=None):
        """{(company id, product id): unit cost at ``at``, in the report currency}.

        The cost is Odoo's own valuation (standard, average or FIFO) on that
        date, as on the product: its stock value divided by its quantity. The
        key (False, product id) is the cost over the companies of the report,
        for the rows that do not tell their location.
        """
        costs = {}
        product_ids = list(set(product_ids))
        if not product_ids:
            return costs
        target = self.env.company.currency_id
        today = fields.Date.context_today(self)
        scope = self._om_cost_companies(options or {})
        stock = defaultdict(lambda: [0.0, 0.0])
        for company in self.env.companies:
            products = self.env['product.product'].with_company(company).with_context(
                allowed_company_ids=company.ids, active_test=False)
            # up to now, whatever the time zone: the current valuation, as on the product
            dated = bool(at and at < fields.Datetime.now())
            if dated:
                products = products.with_context(to_date=at)
            products = products.browse(product_ids)
            # standard cost: the price of the date, as Odoo values it, in one query;
            # average and FIFO: Odoo's own valuation of the date
            standard = products.filtered(lambda p: p.cost_method == 'standard' and not p.lot_valuated)
            unit_costs = {p.id: p.standard_price for p in standard}
            if dated and standard:
                # the cost a product was created with is not a cost of the date for Odoo
                dated_values = standard.with_context(exclude_min_valuation_date=True)._get_last_product_value(at)
                for product, product_value in dated_values.items():
                    unit_costs[product.id] = product_value.value
            valued = products - standard
            for product, stocked in zip(valued, valued._with_valuation_context(), strict=True):
                # from the value itself: the average cost is rounded to the currency
                quantity = stocked.qty_available
                unit_costs[product.id] = product.total_value / quantity if quantity else product.avg_cost
            rate = company.currency_id._convert(1.0, target, self.env.company, today, round=False)
            for product_id, cost in unit_costs.items():
                costs[company.id, product_id] = cost * rate
            if len(scope) > 1 and company in scope:
                for product in products._with_valuation_context():
                    stock[product.id][0] += product.qty_available
                    stock[product.id][1] += product.qty_available * costs[company.id, product.id]
        first = self.env.company if self.env.company in scope else scope[:1]
        for product in self.env['product.product'].browse(product_ids):
            quantity, value = stock[product.id]
            costs[False, product.id] = costs[first.id, product.id] if product.uom_id.is_zero(quantity) \
                else value / quantity
        return costs

    @api.model
    def _om_cost_companies(self, options):
        """The companies whose stock the report covers."""
        if len(self.env.companies) > 1 and (options.get('warehouse_ids') or options.get('location_ids')):
            locations = self.env['stock.location'].browse(self._om_location_ids(options))
            return locations.company_id & self.env.companies or self.env.companies
        return self.env.companies

    @api.model
    def _om_product_costs(self, product_ids, options):
        # Odoo's own valuation at the end of the period, in place of the product cost
        end = self._om_datetime_end(fields.Date.to_date(options['date_to'])) if options.get('date_to') else None
        costs = self._om_unit_costs(product_ids, end, options)
        return {product_id: costs.get((False, product_id), 0.0) for product_id in set(product_ids)}

    @api.model
    def _om_row_companies(self, rows):
        """{location id: company id} of the rows' locations."""
        location_ids = {r['location_id'] for r in rows if r.get('location_id')}
        locations = self.env['stock.location'].with_context(active_test=False).browse(location_ids)
        return {loc.id: loc.company_id.id for loc in locations}

    @api.model
    def _om_set_values(self, rows, at, pairs, options=None):
        """For each (quantity key, value key) of ``pairs``, the value of the
        quantity at the unit cost of ``at``."""
        if not rows:
            return rows
        chosen = (options or {}).get('columns')
        if chosen and not any(value_key in chosen or value_key + '_cmp' in chosen for _q, value_key in pairs):
            # the value columns are hidden: no valuation to compute
            for row in rows:
                for _quantity_key, value_key in pairs:
                    row[value_key] = 0.0
            return rows
        costs = self._om_unit_costs([r['product_id'] for r in rows if r.get('product_id')], at, options)
        companies = self._om_row_companies(rows)
        for row in rows:
            company_id = companies.get(row.get('location_id'), False)
            cost = costs.get((company_id, row.get('product_id')), 0.0)
            row.setdefault('unit_cost', cost)
            for quantity_key, value_key in pairs:
                row[value_key] = (row.get(quantity_key) or 0.0) * cost
        return rows

    @api.model
    def _om_unit_cost_node(self, node, quantity_key, value_key):
        quantity = node['values'].get(quantity_key) or 0.0
        if len({r.get('product_id') for r in node['rows']}) == 1 and quantity:
            node['values']['unit_cost'] = node['values'].get(value_key, 0.0) / quantity
        else:
            node['values']['unit_cost'] = False

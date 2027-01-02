from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from odoo import api, fields, models
from odoo.tools import float_round, format_date

# the options that narrow a report down, by dimension of its lines
FILTER_OPTIONS = {
    'product': 'product_ids',
    'category': 'category_ids',
    'order': 'order_ids',
    'component': 'component_ids',
    'workcenter': 'workcenter_ids',
}
# below this an amount is a zero
PRECISION = 0.005


class OmMrpCostReport(models.AbstractModel):
    """What the cost reports share: the planned and the actual cost of the manufacturing orders done in a period.

    The actual cost is the one Odoo values the finished product with: the value of the components consumed, the cost
    of the work orders and the extra cost, less the share of the by-products. The planned cost is the plan kept when
    the order was confirmed (om.mrp.cost.plan) for the quantity really produced.

    Everything is read with the access rights of the user, and nothing is written.
    """
    _name = 'om.mrp.cost.report'
    _inherit = 'om.report'
    _description = 'Manufacturing Cost Report'

    _report_app = 'mrp_cost'
    _report_section = 'cost'
    _report_group = 'mrp.group_mrp_manager'
    _report_default_preset = 'this_month'
    _report_filters = ('product', 'category', 'order')

    @api.model
    def _om_sections(self):
        return {'cost': self.env._("Production Costs")}

    # ------------------------------------------------------------------
    # Options and dimensions
    # ------------------------------------------------------------------

    @api.model
    def _om_dimensions(self):
        return {
            'product': {'label': self.env._("Product"), 'model': 'product.product', 'icon': 'package_2'},
            'category': {'label': self.env._("Product Category"), 'model': 'product.category', 'icon': 'sell'},
            'order': {'label': self.env._("Manufacturing Order"), 'model': 'mrp.production', 'icon': 'build'},
            'month': {'label': self.env._("Month"), 'icon': 'calendar_today'},
            'company': {'label': self.env._("Company"), 'model': 'res.company', 'icon': 'business'},
            'component': {'label': self.env._("Component"), 'model': 'product.product', 'icon': 'inventory_2'},
            'workcenter': {'label': self.env._("Work Center"), 'model': 'mrp.workcenter', 'icon': 'factory'},
        }

    @api.model
    def _om_filters(self):
        companies = self.env.companies.ids
        dimensions = self._om_dimensions()
        domains = {
            'order': [('state', '=', 'done'), ('company_id', 'in', companies)],
            'workcenter': [('company_id', 'in', companies + [False])],
        }
        return [{'key': FILTER_OPTIONS[key], 'label': dimensions[key]['label'], 'model': dimensions[key]['model'],
                 'icon': dimensions[key]['icon'], 'domain': domains.get(key, [])} for key in self._report_filters]

    @api.model
    def _om_names(self, dim, ids):
        if dim == 'month':
            return {key: format_date(self.env, datetime(key // 100, key % 100, 1), date_format='MMMM yyyy')
                    for key in ids}
        return super()._om_names(dim, ids)

    @api.model
    def _om_empty_name(self, dim):
        if dim == 'workcenter':
            return self.env._("No work center")
        return super()._om_empty_name(dim)

    @api.model
    def _om_sort_nodes(self, nodes, options):
        res = super()._om_sort_nodes(nodes, options)
        sort = options.get('sort') or {}
        if nodes and nodes[0]['dim'] == 'month' and sort.get('key', 'name') == 'name':
            # the months in the order of the calendar, not of their names
            nodes.sort(key=lambda node: node['res_id'], reverse=sort.get('dir') == 'desc')
        return res

    @api.model
    def _om_digits(self):
        return self.env['decimal.precision'].precision_get('Product Unit')

    # ------------------------------------------------------------------
    # The orders and their costs
    # ------------------------------------------------------------------

    @api.model
    def _om_timezone(self):
        try:
            return ZoneInfo(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        except (ZoneInfoNotFoundError, ValueError):
            return UTC

    @api.model
    def _om_day_start(self, day):
        """The first instant of ``day`` in the time zone of the user, as a naive UTC datetime."""
        local = datetime.combine(fields.Date.to_date(day), time.min).replace(tzinfo=self._om_timezone())
        return local.astimezone(UTC).replace(tzinfo=None)

    @api.model
    def _om_order_domain(self, options):
        """The orders done in the period. The subcontracted ones are left out (see _om_has_cost_analysis)."""
        domain = [
            ('state', '=', 'done'),
            ('company_id', 'in', self.env.companies.ids),
            ('date_finished', '>=', self._om_day_start(options['date_from'])),
            ('date_finished', '<', self._om_day_start(
                fields.Date.to_date(options['date_to']) + timedelta(days=1))),
            '|', ('bom_id', '=', False), ('bom_id.type', '=', 'normal'),
        ]
        if options.get('product_ids'):
            domain.append(('product_id', 'in', options['product_ids']))
        if options.get('category_ids'):
            domain.append(('product_id.categ_id', 'child_of', options['category_ids']))
        if options.get('order_ids'):
            domain.append(('id', 'in', options['order_ids']))
        return domain

    @api.model
    def _om_orders(self, options):
        """The orders of the period with their costs (see _om_order_costs)."""
        productions = self.env['mrp.production'].with_context(active_test=False).search(
            self._om_order_domain(options), order='date_finished, id')
        return self._om_order_costs(productions)

    @api.model
    def _om_grouped_moves(self, domain, production_field):
        """{production id: {product: [quantity in the unit of the product, value]}} of the moves."""
        result = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
        for production, product, uom, quantity, value in self.env['stock.move']._read_group(
                domain, [production_field, 'product_id', 'uom_id'], ['quantity:sum', 'value:sum']):
            cell = result[production.id][product]
            cell[0] += uom._compute_quantity(quantity, product.uom_id, round=False)
            cell[1] += value
        return result

    @api.model
    def _om_order_costs(self, productions):
        """The costs of the orders, a dict each, in the currency of the current company at the rate of the day
        the order was done. Plain values only: the engine keeps them for the next requests."""
        if not productions:
            return []
        Move = self.env['stock.move']
        done = [('state', '=', 'done')]
        raw = self._om_grouped_moves(
            done + [('raw_material_production_id', 'in', productions.ids), ('is_scrap', '=', False)],
            'raw_material_production_id')
        finished = self._om_grouped_moves(
            done + [('production_id', 'in', productions.ids), ('is_scrap', '=', False)], 'production_id')
        shares = defaultdict(lambda: defaultdict(float))
        for production, product, share in Move._read_group(
                done + [('production_id', 'in', productions.ids), ('is_scrap', '=', False), ('quantity', '!=', 0)],
                ['production_id', 'product_id'], ['cost_share:sum']):
            shares[production.id][product] += share
        scraps = defaultdict(Move.browse)
        for move in Move.search(done + [('is_scrap', '=', True), '|', ('production_id', 'in', productions.ids),
                                        ('raw_material_production_id', 'in', productions.ids)]):
            scraps[(move.raw_material_production_id or move.production_id).id] += move
        plans = self._om_plans(productions, raw)
        rates, target = {}, self.env.company.currency_id
        tz = self._om_timezone()
        result = []
        for production in productions:
            company = production.company_id
            day = production.date_finished.replace(tzinfo=UTC).astimezone(tz).date()
            rate = 1.0
            if company.currency_id != target:
                if (company, day) not in rates:
                    rates[company, day] = company.currency_id._get_conversion_rate(
                        company.currency_id, target, self.env.company, day)
                rate = rates[company, day]
            result.append(self._om_order_cost(
                production, day, rate, plans[production.id], raw[production.id], finished[production.id],
                shares[production.id], scraps[production.id]))
        return result

    @api.model
    def _om_order_cost(self, production, day, rate, plan, raw, finished, shares, scraps):
        product = production.product_id
        made, stock_value = finished.get(product, (0.0, 0.0))
        ratio = made / plan['quantity'] if plan['quantity'] > 0 else 0.0

        components = []
        for component in raw.keys() | plan['components'].keys():
            actual_qty, value = raw.get(component, (0.0, 0.0))
            planned_qty, planned_price = plan['components'].get(component, (0.0, None))
            components.append(self._om_cost_line(
                planned_qty * ratio, planned_price, actual_qty, -value * rate, rate,
                planned=component in plan['components'], **self._om_product_values(component)))
        components.sort(key=lambda line: line['component_id'])

        operations = self._om_operation_lines(production, made, plan, rate)
        extra_planned = plan['extra_cost'] * made * rate
        extra_actual = production.extra_cost * made * rate

        planned_total = sum(line['planned_cost'] for line in components + operations) + extra_planned
        actual_total = sum(line['actual_cost'] for line in components + operations) + extra_actual
        byproducts, planned_share, actual_share = [], 0.0, 0.0
        for byproduct in (finished.keys() | plan['byproducts'].keys()) - {product}:
            quantity, value = finished.get(byproduct, (0.0, 0.0))
            planned_qty, share = plan['byproducts'].get(byproduct, (0.0, 0.0))
            done_share = shares.get(byproduct, 0.0)
            planned_share += share
            actual_share += done_share
            byproducts.append({
                **self._om_product_values(byproduct), 'planned_qty': planned_qty * ratio, 'actual_qty': quantity,
                'planned_share': share, 'actual_share': done_share, 'planned_cost': planned_total * share / 100,
                'actual_cost': actual_total * done_share / 100, 'stock_value': value * rate,
            })
        byproducts.sort(key=lambda line: line['component_id'])
        # rounded as Odoo rounds the share left for the product
        planned_cost = planned_total * float_round(1 - planned_share / 100, precision_rounding=0.0001)
        actual_cost = actual_total * float_round(1 - actual_share / 100, precision_rounding=0.0001)

        def total(lines, key):
            return sum(line[key] for line in lines)

        return {
            'order_id': production.id,
            'order_name': production.name,
            'product_id': product.id,
            'category_id': product.categ_id.id,
            'company_id': production.company_id.id,
            'month_id': day.year * 100 + day.month,
            'day': day,
            'basis': plan['basis'],
            'produced': made,
            'components': components,
            'operations': operations,
            'byproducts': byproducts,
            'scraps': [{
                'move_id': move.id, 'quantity': move.quantity, 'value': -move.value * rate,
                'reason': ', '.join(move.scrap_reason_tag_ids.mapped('name')),
                'is_component': bool(move.raw_material_production_id), **self._om_product_values(move.product_id),
                'uom': move.uom_id.display_name,
                'product_qty': move.uom_id._compute_quantity(
                    move.quantity, move.product_id.uom_id, round=False),
            } for move in scraps],
            'planned_cost': planned_cost,
            'actual_cost': actual_cost,
            'variance': actual_cost - planned_cost,
            'price_var': total(components, 'price_var'),
            'qty_var': total(components, 'qty_var'),
            'rate_var': total(operations, 'price_var'),
            'time_var': total(operations, 'qty_var'),
            'extra_var': extra_actual - extra_planned,
            # what the by-products take off the cost of the product, more or less than planned
            'byproduct_var': (planned_total - planned_cost) - (actual_total - actual_cost),
            'material_planned': total(components, 'planned_cost'),
            'material_actual': total(components, 'actual_cost'),
            'time_planned': total(operations, 'planned_cost'),
            'time_actual': total(operations, 'actual_cost'),
            'extra_planned': extra_planned,
            'extra_actual': extra_actual,
            'byproduct_planned': planned_cost - planned_total,
            'byproduct_actual': actual_cost - actual_total,
            'stock_value': stock_value * rate,
            'stock_diff': actual_cost - stock_value * rate,
            'scrap': sum(-move.value * rate for move in scraps),
        }

    @api.model
    def _om_product_values(self, product):
        return {'component_id': product.id, 'name': product.display_name, 'uom': product.uom_id.display_name,
                'component_category_id': product.categ_id.id}

    @api.model
    def _om_cost_line(self, planned_qty, planned_price, actual_qty, actual_cost, rate, **extra):
        """A quantity at a price, planned and actual, and the two parts of their difference, which add up to it:
        the price on what was really used, the quantity at the planned price. Without a planned price there is
        nothing to compare the price with: the actual one counts as planned."""
        actual_price = actual_cost / actual_qty if actual_qty else 0.0
        planned_price = actual_price if planned_price is None else planned_price * rate
        planned_cost = planned_qty * planned_price
        price_var = actual_cost - actual_qty * planned_price
        return {
            'planned_qty': planned_qty, 'planned_price': planned_price, 'planned_cost': planned_cost,
            'actual_qty': actual_qty, 'actual_price': actual_price, 'actual_cost': actual_cost,
            'price_var': price_var, 'qty_var': (actual_qty - planned_qty) * planned_price,
            'variance': actual_cost - planned_cost, **extra,
        }

    @api.model
    def _om_operation_lines(self, production, made, plan, rate):
        """The work orders, the hours and the cost as Odoo counts them in the cost of the product."""
        done = defaultdict(lambda: {'hours': 0.0, 'cost': 0.0, 'workorders': self.env['mrp.workorder']})
        for workorder in production.workorder_ids:
            cost = workorder._cal_cost()
            hours = (workorder.duration_expected / 60 if workorder._should_estimate_cost()
                     else workorder._get_actual_duration())
            cell = done[self._om_operation_key(workorder)]
            cell['hours'] += hours
            cell['cost'] += cost
            cell['workorders'] |= workorder
        lines = []
        for key in dict.fromkeys([*plan['operations'], *done]):
            planned = plan['operations'].get(key)
            planned_hours, planned_rate = self._om_planned_time(planned, made) if planned else (0.0, None)
            cell = done.get(key)
            workorders = cell['workorders'] if cell else self.env['mrp.workorder']
            workcenter = workorders.workcenter_id[:1] or planned['workcenter']
            lines.append(self._om_cost_line(
                planned_hours, planned_rate,
                cell['hours'] if cell else 0.0, (cell['cost'] if cell else 0.0) * rate, rate,
                name=workorders[:1].name or planned['name'],
                workcenter_id=workcenter.id, workcenter_name=workcenter.display_name or '',
                workorder_id=workorders[:1].id, planned=bool(planned)))
        return lines

    @api.model
    def _om_operation_key(self, record):
        """What tells which planned operation a work order is: the operation, or its name without one."""
        return record.operation_id.id or record.name or ''

    # ------------------------------------------------------------------
    # The plans
    # ------------------------------------------------------------------

    @api.model
    def _om_plans(self, productions, raw):
        """{production id: {'basis', 'quantity', 'extra_cost', 'components': {product: (quantity, price)},
        'byproducts': {product: (quantity, share)}, 'operations': {key: {'name', 'workcenter', 'parts':
        [(function giving the minutes for the quantity made, rate)]}}}}"""
        result = {}
        kept = self.env['om.mrp.cost.plan'].search([('production_id', 'in', productions.ids)])
        for plan in kept:
            values = {'basis': plan.basis, 'quantity': plan.quantity, 'extra_cost': plan.extra_cost,
                      'components': {}, 'byproducts': {}, 'operations': {}}
            for line in plan.line_ids:
                if line.kind == 'component':
                    values['components'][line.product_id] = (line.quantity, line.unit_cost)
                elif line.kind == 'byproduct':
                    values['byproducts'][line.product_id] = (line.quantity, line.cost_share)
                else:
                    self._om_add_operation(
                        values['operations'], self._om_operation_key(line), line.name, line.workcenter_id,
                        line.unit_cost, lambda made, line=line, total=plan.quantity: line._om_minutes_for(made, total))
            result[plan.production_id.id] = values
        result.update(self._om_rebuilt_plans(productions - kept.production_id, raw))
        return result

    @api.model
    def _om_add_operation(self, operations, key, name, workcenter, rate, minutes):
        """Two work orders of the same operation, or of the same name, are one line: each part keeps its rate."""
        operation = operations.setdefault(key, {'name': name, 'workcenter': workcenter, 'parts': []})
        operation['parts'].append((minutes, rate))

    @api.model
    def _om_planned_time(self, operation, made):
        """(planned hours, planned hourly cost) to make a quantity; the rates are weighted by their hours."""
        parts = [(minutes(made) / 60, rate) for minutes, rate in operation['parts']]
        hours = sum(part_hours for part_hours, _rate in parts)
        if not hours:
            return 0.0, sum(rate for _hours, rate in parts) / len(parts)
        return hours, sum(part_hours * rate for part_hours, rate in parts) / hours

    @api.model
    def _om_rebuilt_plans(self, productions, raw):
        """The plan of the orders done before the app was installed, from what the orders themselves still hold:
        the demand of the moves and the expected duration of the work orders, never the bill of materials of
        today. The price of a component at standard cost is the one of the day the order was created; Odoo keeps
        no other price and no rate, the actual ones count as planned."""
        if not productions:
            return {}
        demands = {field: defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
                   for field in ('raw_material_production_id', 'production_id')}
        for field, result in demands.items():
            # a component that was not consumed at all is a cancelled move, which keeps its demand
            for production, product, uom, demand, share in self.env['stock.move']._read_group(
                    [(field, 'in', productions.ids), ('is_scrap', '=', False)],
                    [field, 'product_id', 'uom_id'], ['product_uom_qty:sum', 'cost_share:sum']):
                cell = result[production.id][product]
                cell[0] += uom._compute_quantity(demand, product.uom_id, round=False)
                cell[1] += share
        prices = self._om_price_history(productions, demands['raw_material_production_id'])
        plans = {}
        for production in productions:
            quantity = production.uom_id._compute_quantity(
                production.product_qty, production.product_id.uom_id, round=False)
            components = {}
            for component, (demand, _share) in demands['raw_material_production_id'][production.id].items():
                price = prices(production, component)
                if price is None and not raw[production.id].get(component, (0.0, 0.0))[0]:
                    price = component.with_company(production.company_id).standard_price
                components[component] = (demand, price)
            operations = {}
            for workorder in production.workorder_ids.filtered(lambda w: w.state != 'cancel'):
                rate = workorder.costs_hour or workorder.workcenter_id.costs_hour
                self._om_add_operation(
                    operations, self._om_operation_key(workorder), workorder.name, workorder.workcenter_id, rate,
                    lambda made, minutes=workorder.duration_expected, total=quantity:
                        minutes * made / total if total else 0.0)
            plans[production.id] = {
                'basis': 'rebuilt', 'quantity': quantity, 'extra_cost': production.extra_cost,
                'components': components, 'operations': operations,
                'byproducts': {product: tuple(values) for product, values
                               in demands['production_id'][production.id].items()
                               if product != production.product_id},
            }
        return plans

    @api.model
    def _om_price_history(self, productions, demands):
        """A function giving the price of a component at standard cost when an order was created, None when Odoo
        did not keep it."""
        products = self.env['product.product'].browse(
            {product.id for components in demands.values() for product in components})
        history = defaultdict(lambda: ([], []))
        # the price changes are for the stock managers only, the cost of a product is not
        for value in self.env['product.value'].sudo().search([
            ('product_id', 'in', products.ids), ('move_id', '=', False), ('lot_id', '=', False),
            ('company_id', 'in', productions.company_id.ids),
        ], order='date, id'):
            dates, prices = history[value.product_id.id, value.company_id.id]
            dates.append(value.date)
            prices.append(value.value)
        standard = {company: set(products.with_company(company).filtered(
            lambda product: product.cost_method == 'standard').ids) for company in productions.company_id}

        def price(production, product):
            if product.id not in standard[production.company_id]:
                return None
            dates, prices = history[product.id, production.company_id.id]
            index = bisect_right(dates, production.create_date)
            return prices[index - 1] if index else None

        return price

    # ------------------------------------------------------------------
    # Rows and lines
    # ------------------------------------------------------------------

    @api.model
    def _om_order_dimensions(self, cost):
        return {key: cost[key] for key in (
            'order_id', 'order_name', 'product_id', 'category_id', 'company_id', 'month_id', 'day', 'basis')}

    @api.model
    def _om_compare_match_keys(self, options):
        return [dim + '_id' for dim in options['group_by']]

    @api.model
    def _om_set_tones(self, values, keys):
        """A cost above the plan in red, below it in green."""
        for key in keys:
            value = values.get(key) or 0.0
            if abs(value) >= (0.05 if key.endswith('_pct') else PRECISION):
                values[key + '_tone'] = 'danger' if value > 0 else 'success'

    @api.model
    def _om_set_unit(self, node, dimension, keys):
        """The quantities of several products do not add up: a group of them shows none."""
        records = {row[dimension] for row in node['rows']}
        if len(records) == 1:
            node['values']['uom'] = self.env['product.product'].with_context(active_test=False).browse(
                records).uom_id.display_name
            return True
        for key in keys:
            node['values'][key] = False
        return False

    @api.model
    def _om_percent(self, value, base):
        return value / abs(base) * 100 if abs(base or 0.0) >= PRECISION else False

    @api.model
    def _om_detail(self, node, index, name, values, open_record=False):
        return self._om_line('%s|d-%s' % (node['id'], index), name, values, parent_id=node['id'],
                             level=node['level'] + 1, kind='detail', open_record=open_record, dim=False)

    @api.model
    def _om_order_label(self, row):
        return '%s - %s' % (row['order_name'], format_date(self.env, row['day']))

    @api.model
    def _om_node_links(self, node, options):
        """The same product, order or category in the other cost reports."""
        filters = {}
        for part in node['id'].split('|'):
            dim, _sep, res_id = part.partition('-')
            if dim in ('product', 'category', 'order') and res_id.isdigit() and int(res_id):
                filters[FILTER_OPTIONS[dim]] = [int(res_id)]
        if not filters:
            return []
        dates = {key: options[key] for key in ('date_preset', 'date_from', 'date_to')}
        reports = [self.env[name] for name in self.env.registry.descendants(['om.mrp.cost.report'], '_inherit')
                   if name not in ('om.mrp.cost.report', self._name)]
        return [self._om_link(report._name, self.env._("Open %s", report._om_report_title()), {**dates, **filters})
                for report in sorted(reports, key=lambda report: report._report_sequence)]

    @api.model
    def _om_notice(self, options):
        """How many of the orders shown have a plan that was not kept at their confirmation."""
        rows = self._om_compute_cached(options)['all_rows']
        by_basis = defaultdict(set)
        for row in rows:
            by_basis[row['basis']].add(row['order_id'])
        notices = []
        if by_basis['rebuilt']:
            notices.append(self.env._(
                "%s orders were done before this app was installed: their plan is rebuilt from the order, "
                "prices and rates Odoo did not keep show no price variance.", len(by_basis['rebuilt'])))
        if by_basis['installed']:
            notices.append(self.env._(
                "%s orders were running when this app was installed: their plan has the prices of that day.",
                len(by_basis['installed'])))
        return ' '.join(notices)

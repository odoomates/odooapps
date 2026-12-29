from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from graphlib import CycleError, TopologicalSorter
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import float_compare, float_round
from odoo.tools.misc import format_date, get_lang

from .mps_tools import LATE, Timeline, period_start, period_stop, round_up, spread

OPEN_STATES = ('waiting', 'confirmed', 'assigned', 'partially_available')


class Link:
    """ What one production or transfer of a product takes from, or gives to, another product. """
    __slots__ = ('delay', 'key', 'line_ratio', 'mode', 'per_run')

    def __init__(self, key, per_run, line_ratio=1.0, mode='stock', delay=0):
        self.key = key
        # quantity for one run of the bill of materials, in the unit of the line
        self.per_run = per_run
        # from the unit of the line to the unit of the product
        self.line_ratio = line_ratio
        # stock: taken from stock; mto: ordered by Odoo with the parent; mtso: the same for what is not in stock
        self.mode = mode
        # days between leaving the warehouse and the start of the production, when that is elsewhere
        self.delay = delay


class Node:
    """ One product in one warehouse. """

    def __init__(self, product, warehouse):
        self.product = product
        self.warehouse = warehouse
        self.key = (product.id, warehouse.id)
        # settings
        self.item = None
        self.orderpoint = None
        self.safety = self.min_qty = self.multiple = self.batch = 0.0
        self.loss = 0.0
        # supply
        self.kind = 'none'
        self.source = ''
        self.bom = None
        # vendor, delay and unit, as ``product.supplierinfo._get_seller_info``
        self.seller = {}
        self.rules = None
        self.final_rule = None
        self.pull_delay = 0
        # days between the transfer into the warehouse and the arrival it is planned for, as Odoo dates it
        self.early = 0
        # ordered by an automatic reordering rule: days it looks ahead, and quantity above its minimum
        self.by_rule = False
        self.rule_horizon = 0
        self.rule_extra = 0.0
        # days from the order to the arrival, days to prepare the order before, days from the need of the
        # components to the arrival
        self.lead = self.prepare = self.offset = 0
        self.components = []
        self.byproducts = []
        self.problem = ''
        self.notes = []
        self.level = 0
        # quantities by day, counted from today
        self.stock = 0.0
        self.customer = defaultdict(float)
        self.customer_days = defaultdict(float)
        self.other_out = defaultdict(float)
        self.component_out = defaultdict(float)
        self.ordered_with_parent = defaultdict(float)
        self.receipts = defaultdict(float)
        self.receipts_for = defaultdict(float)
        self.requests = []
        self.planned_out = []
        self.planned_in = []
        self.forecasts = []
        self.forecast_left = defaultdict(float)
        self.typed = {}
        # result
        self.orders = []
        self.projected = []
        self.dips = {}


class Plan:
    """ The plan of one company: its periods and its products, components first last. """

    def __init__(self, company, period, today, tz, digits):
        self.company = company
        self.period = period
        self.today = today
        self.tz = tz
        self.digits = digits
        self.step = 10 ** -digits
        self.buckets = []
        self.nodes = {}
        self.sequence = []
        self.loops = []
        self.cache = {}

    def day(self, date):
        """ Days from today; everything before today is late. """
        return max((date - self.today).days, LATE)

    def date(self, day):
        return self.today + timedelta(days=day)

    def bucket_of(self, day):
        """ Index of the period of a day, None after the last one. """
        if day > self.buckets[-1]['last']:
            return None
        return bisect_right(self.firsts, day) - 1

    def is_zero(self, quantity):
        return abs(quantity) < self.step and float_compare(quantity, 0.0, precision_digits=self.digits) == 0

    def below(self, quantity, level):
        difference = quantity - level
        if abs(difference) > self.step:
            # clear without rounding, which is slow
            return difference < 0
        return float_compare(quantity, level, precision_digits=self.digits) < 0


class OmMpsEngine(models.AbstractModel):
    """ Computes the material plan. It only reads: the orders are made by om.mps.order.

    Steps, each one a method to extend: the products and how they are supplied (``_resolve_<action>`` for each
    action of the stock rules), what is in stock, ordered and expected (``_load_<source>``), the net
    requirements from the finished products down to the last component, and ``_after_compute``.
    """
    _name = 'om.mps.engine'
    _description = 'Material Plan Computation'

    # ------------------------------------------------------------------
    # Plan
    # ------------------------------------------------------------------

    @api.model
    def _compute_plan(self, company, period='week', count=12):
        self = self.sudo().with_company(company).with_context(
            allowed_company_ids=company.ids, tz=self._get_timezone(company), active_test=True,
            bypass_global_horizon_days=True)
        plan = self._init_plan(company, period, count)
        self._load_products(plan)
        self._sort_products(plan)
        for warehouse, nodes in self._nodes_by_warehouse(plan).items():
            self._load_stock(plan, warehouse, nodes)
            self._load_moves(plan, warehouse, nodes)
            self._load_requests(plan, warehouse, nodes)
        self._load_forecasts(plan)
        self._load_typed_quantities(plan)
        for key in plan.sequence:
            self._net_product(plan, plan.nodes[key])
        self._after_compute(plan)
        return plan

    @api.model
    def _get_timezone(self, company):
        return company.partner_id.tz or 'UTC'

    @api.model
    def _init_plan(self, company, period, count):
        tz = self._get_timezone(company)
        today = datetime.now(ZoneInfo(tz)).date()
        digits = self.env['decimal.precision'].precision_get('Product Unit')
        plan = Plan(company, period, today, tz, digits)
        plan.buckets = [{
            'key': 'late', 'start': False, 'stop': today - timedelta(days=1), 'first': LATE, 'last': LATE,
            'label': self.env._("Late"), 'title': self.env._("Before today"),
        }]
        week_start = int(get_lang(self.env, company.partner_id.lang).week_start)
        start = period_start(today, period, week_start)
        for _index in range(count):
            stop = period_stop(start, period)
            plan.buckets.append({
                'key': fields.Date.to_string(start), 'start': start, 'stop': stop,
                'first': max((start - today).days, 0), 'last': (stop - today).days,
                'label': self._get_period_label(start, stop, period),
                'title': f'{format_date(self.env, start)} - {format_date(self.env, stop)}',
            })
            start = stop + timedelta(days=1)
        plan.firsts = [bucket['first'] for bucket in plan.buckets]
        return plan

    @api.model
    def _get_period_label(self, start, stop, period):
        if period == 'month':
            return format_date(self.env, start, date_format='MMM yyyy')
        if period == 'week':
            return ' - '.join(format_date(self.env, date, date_format='d MMM') for date in (start, stop))
        return format_date(self.env, start, date_format='EEE d MMM')

    @api.model
    def _nodes_by_warehouse(self, plan):
        result = defaultdict(dict)
        for node in plan.nodes.values():
            result[node.warehouse][node.product.id] = node
        return result

    def _after_compute(self, plan):
        """ Hook for other apps, such as the capacity of the work centers: every planned order has its bill of
        materials, quantity, start and arrival. """

    # ------------------------------------------------------------------
    # Products and how they are supplied
    # ------------------------------------------------------------------

    @api.model
    def _load_products(self, plan):
        warehouses = self.env['stock.warehouse'].search([('company_id', '=', plan.company.id)])
        in_plan = Domain('warehouse_id', 'in', warehouses.ids) & Domain('product_id.active', '=', True)
        items = self.env['om.mps.item'].search(in_plan)
        plan.items = {(item.product_id.id, item.warehouse_id.id): item for item in items}
        plan.forecast_lines = self.env['om.mps.forecast'].search(in_plan & Domain('date_to', '>=', plan.today))
        locations = {warehouse.lot_stock_id.id: warehouse.id for warehouse in warehouses}
        plan.orderpoints = {
            (orderpoint.product_id.id, locations[orderpoint.location_id.id]): orderpoint
            for orderpoint in self.env['stock.warehouse.orderpoint'].search([('location_id', 'in', list(locations))])
        }
        roots = dict.fromkeys(plan.items)
        roots.update(dict.fromkeys((line.product_id.id, line.warehouse_id.id) for line in plan.forecast_lines))
        frontier = self._add_nodes(plan, roots)
        while frontier:
            self._resolve(plan, frontier)
            frontier = self._add_nodes(plan, dict.fromkeys(
                link.key for node in frontier for link in node.components))

    @api.model
    def _add_nodes(self, plan, keys):
        new_keys = [key for key in keys if key not in plan.nodes]
        products = self.env['product.product'].browse({key[0] for key in new_keys})
        warehouses = self.env['stock.warehouse'].browse({key[1] for key in new_keys})
        nodes = []
        for product_id, warehouse_id in new_keys:
            node = Node(
                products.browse(product_id).with_prefetch(products.ids),
                warehouses.browse(warehouse_id).with_prefetch(warehouses.ids),
            )
            node.item = plan.items.get(node.key)
            node.orderpoint = plan.orderpoints.get(node.key)
            if node.orderpoint:
                node.safety = node.orderpoint.product_min_qty
            if node.orderpoint and node.orderpoint.trigger == 'auto':
                self._set_reordering_rule(plan, node)
            elif node.item:
                node.safety = node.item.safety_stock or node.safety
                node.min_qty = node.item.min_qty
                node.multiple = node.item.multiple_qty
            plan.nodes[node.key] = node
            nodes.append(node)
        return nodes

    @api.model
    def _set_reordering_rule(self, plan, node):
        """ The plan foresees what an automatic reordering rule orders: up to its maximum, as soon as it sees
        the need. """
        rule = node.orderpoint
        node.by_rule = True
        node.rule_horizon = int(plan.company.horizon_days)
        node.rule_extra = max(rule.product_max_qty - rule.product_min_qty, 0.0)
        if rule.replenishment_uom_id:
            node.multiple = rule.replenishment_uom_id._compute_quantity(1, node.product.uom_id, round=False)

    @api.model
    def _resolve(self, plan, nodes):
        """ Find how products are supplied, as Odoo itself does when a need is confirmed. """
        products = self.env['product.product'].union(node.product for node in nodes)
        kits = self.env['mrp.bom']._bom_find(products, company_id=plan.company.id, bom_type='phantom')
        by_action = defaultdict(list)
        for node in nodes:
            if kit := kits.get(node.product):
                node.kind = 'kit'
                node.bom = kit
                continue
            if not self._find_supply(plan, node):
                continue
            action = 'pull' if node.final_rule.action == 'pull_push' else node.final_rule.action
            by_action[action].append(node)
        self._load_kits(plan, [node.bom for node in nodes if node.kind == 'kit'])
        for node in nodes:
            if node.kind == 'kit':
                self._set_components(plan, node, node.warehouse.lot_stock_id, trace=False)
        for action, action_nodes in by_action.items():
            resolver = getattr(self, f'_resolve_{action}', None)
            if resolver:
                resolver(plan, action_nodes)
            else:
                for node in action_nodes:
                    node.problem = self.env._(
                        "The plan does not handle the rule %s.", node.final_rule.display_name)

    @api.model
    def _find_rule(self, plan, product, location, warehouse, routes=None):
        """ ``stock.rule._get_rule``, once for all products that have the same routes. """
        StockRule = self.env['stock.rule']
        routes = routes or self.env['stock.route']
        warehouse_routes = warehouse.route_ids.filtered(
            lambda route: self._is_route_possible(plan, product, warehouse, route))
        key = ('rule', location, warehouse, routes, warehouse_routes, *self._get_own_routes(product))
        if key not in plan.cache:
            plan.cache[key] = StockRule._get_rule(product, location, {
                'route_ids': routes, 'warehouse_id': warehouse, 'company_id': plan.company})
        return plan.cache[key]

    @api.model
    def _is_route_possible(self, plan, product, warehouse, route):
        return self.env['stock.rule']._filter_warehouse_routes(product, warehouse, route)

    @api.model
    def _get_own_routes(self, product):
        return product.route_ids._ids, product.categ_id.total_route_ids._ids

    @api.model
    def _find_supply(self, plan, node):
        """ Follow the rules that bring the product to the stock, up to the one that takes from a stock or makes
        an order. """
        rules = self.env['stock.rule']
        location, warehouse = node.warehouse.lot_stock_id, node.warehouse
        while True:
            rule = self._find_rule(
                plan, node.product, location, warehouse, node.orderpoint and node.orderpoint.route_id)
            if not rule:
                node.problem = self.env._(
                    "No rule supplies this product: check its routes, bill of materials and vendors.")
                return False
            if rule in rules:
                node.problem = self.env._("The rule %s causes an endless loop.", rule.display_name)
                return False
            rules |= rule
            if rule.action not in ('pull', 'pull_push'):
                break
            node.pull_delay += rule.delay
            if location.warehouse_id == node.warehouse:
                node.early = node.pull_delay
            if rule.procure_method == 'make_to_stock':
                break
            location = rule.location_src_id
            # between two warehouses, the next rule is one of the warehouse that sends
            warehouse = location.warehouse_id or rule.route_id.supplier_wh_id or warehouse
        node.rules = rules
        node.final_rule = rule
        return True

    @api.model
    def _set_lead_times(self, plan, node, prepare=0, **values):
        """ Days from the order to the arrival, from the same method as the reordering rules. """
        bom, price = values.get('bom'), values.get('supplierinfo')
        key = ('lead', node.rules, node.warehouse, node.kind, bom and (bom.produce_delay, bom.days_to_prepare_mo),
               price and price.delay, node.seller.get('delay'), node.bom and node.bom.produce_delay)
        if key not in plan.cache:
            delays, _description = node.rules._get_lead_days(node.product, bypass_delay_description=True, **values)
            plan.cache[key] = int(delays['total_delay'])
        node.prepare = prepare
        node.lead = max(plan.cache[key] - prepare, 0)

    @api.model
    def _resolve_manufacture(self, plan, nodes):
        Bom = self.env['mrp.bom']
        by_type = defaultdict(list)
        for node in nodes:
            by_type[node.final_rule.picking_type_id].append(node)
        for picking_type, type_nodes in by_type.items():
            products = self.env['product.product'].union(node.product for node in type_nodes)
            boms = Bom._bom_find(products, picking_type=picking_type, company_id=plan.company.id, bom_type='normal')
            others = products.filtered(lambda product, boms=boms: not boms.get(product))
            boms_any_type = Bom._bom_find(others, company_id=plan.company.id, bom_type='normal')
            for node in type_nodes:
                node.kind = 'manufacture'
                node.bom = (
                    (node.orderpoint and node.orderpoint.bom_id)
                    or boms.get(node.product) or boms_any_type.get(node.product))
        self._load_kits(plan, [node.bom for node in nodes if node.bom])
        for node in nodes:
            bom = node.bom
            if not bom:
                node.kind = 'none'
                node.problem = self.env._("This product is manufactured, but it has no bill of materials.")
                continue
            self._set_lead_times(plan, node, prepare=bom.days_to_prepare_mo, bom=bom)
            node.offset = node.pull_delay + bom.produce_delay
            if bom.enable_batch_size and bom.batch_size > 0:
                node.batch = bom.uom_id._compute_quantity(bom.batch_size, node.product.uom_id)
            if not node.multiple:
                # whole units of the bill of materials, as the reordering rules
                node.multiple = bom.uom_id._compute_quantity(1, node.product.uom_id, round=False)
            if node.item:
                node.loss = node.item.loss_percent / 100
            picking_type = bom.picking_type_id or node.final_rule.picking_type_id
            self._set_components(plan, node, picking_type.default_location_src_id)

    @api.model
    def _resolve_pull(self, plan, nodes):
        for node in nodes:
            source = node.final_rule.location_src_id
            origin = source.warehouse_id
            node.kind = 'transfer'
            node.source = origin.name or source.display_name
            if origin == node.warehouse:
                node.kind = 'none'
                node.problem = self.env._("The rule takes this product from the same warehouse: nothing to order.")
                continue
            self._set_lead_times(plan, node)
            node.offset = node.pull_delay
            if origin.company_id == plan.company and source.usage == 'internal':
                node.components = [Link((node.product.id, origin.id), 1.0)]

    # ------------------------------------------------------------------
    # Bills of materials
    # ------------------------------------------------------------------

    @api.model
    def _kit_key(self, bom, product):
        return 'kit', bom.picking_type_id, bom.company_id, product

    @api.model
    def _load_kits(self, plan, boms):
        """ Search at once the kits among the components of bills of materials. """
        to_search = defaultdict(lambda: self.env['product.product'])
        for bom in boms:
            for product in bom.bom_line_ids.product_id:
                if self._kit_key(bom, product) not in plan.cache:
                    to_search[bom.picking_type_id, bom.company_id] |= product
        for (picking_type, company), products in to_search.items():
            kits = self.env['mrp.bom']._bom_find(
                products, picking_type=picking_type, company_id=company.id, bom_type='phantom')
            for product in products:
                plan.cache['kit', picking_type, company, product] = kits.get(product, self.env['mrp.bom'])

    @api.model
    def _explode(self, plan, bom, product):
        """ The components for one run of a bill of materials, kits replaced by what they contain.

        Same result as ``mrp.bom.explode`` before its rounding: a quantity per run can then be used for every
        planned order.

        :return: ``([(line, quantity)], names of the kits that contain themselves)``
        """
        lines, loop = [], []
        to_do = [(line, product, 1.0, ()) for line in reversed(bom.bom_line_ids)]
        while to_do:
            line, parent, runs, path = to_do.pop()
            if line._skip_bom_line(parent):
                continue
            quantity = runs * line.product_qty
            key = self._kit_key(bom, line.product_id)
            if key not in plan.cache:
                plan.cache[key] = self.env['mrp.bom']._bom_find(
                    line.product_id, picking_type=bom.picking_type_id, company_id=bom.company_id.id,
                    bom_type='phantom').get(line.product_id, self.env['mrp.bom'])
            kit = plan.cache[key]
            if not kit:
                lines.append((line, quantity))
            elif kit in path:
                loop = [line.product_id.display_name, *loop]
            else:
                kit_runs = line.uom_id._compute_quantity(quantity / kit.product_qty, kit.uom_id, round=False)
                to_do += [(sub, line.product_id, kit_runs, (*path, kit)) for sub in reversed(kit.bom_line_ids)]
        return lines, loop

    @api.model
    def _set_components(self, plan, node, location, trace=True):
        """ Links to the components taken from a location, and to the by-products.

        :param trace: look where the components come from; not for a kit, which is never made itself
        """
        lines, loop = self._explode(plan, node.bom, node.product)
        if loop:
            self._add_loop(plan, [node], loop + loop[:1])
        for line, quantity in lines:
            component = line.product_id
            if not component.is_storable or not quantity:
                continue
            warehouse, mode, delay = node.warehouse, 'stock', 0
            if trace:
                warehouse, mode, delay = self._trace_component(plan, component, location, node.warehouse)
            if not warehouse or warehouse.company_id != plan.company:
                node.notes.append(self.env._(
                    "%s does not come from a warehouse of the company.", component.display_name))
                continue
            ratio = line.uom_id._compute_quantity(1.0, component.uom_id, round=False)
            node.components.append(Link((component.id, warehouse.id), quantity, ratio, mode, delay))
        if node.kind == 'kit':
            return
        for byproduct in node.bom.byproduct_ids:
            if byproduct.product_id.is_storable and not byproduct._skip_byproduct_line(node.product):
                ratio = byproduct.uom_id._compute_quantity(1.0, byproduct.product_id.uom_id, round=False)
                node.byproducts.append(
                    Link((byproduct.product_id.id, node.warehouse.id), byproduct.product_qty, ratio))

    @api.model
    def _trace_component(self, plan, product, location, warehouse):
        """ Where a production at a location takes a component from.

        :return: ``(warehouse, mode, delay)``, see ``Link``; no warehouse when the component does not come from one
        """
        production = product.with_company(plan.company).property_stock_production
        key = ('production', location, warehouse, production, *self._get_own_routes(product))
        if key not in plan.cache:
            plan.cache[key] = self._find_production_rule(product, location, production, warehouse)
        rule = plan.cache[key]
        outside = location.warehouse_id != warehouse
        if not rule or rule.procure_method == 'make_to_stock':
            return location.warehouse_id, 'stock', 0
        mode = 'mtso' if rule.procure_method == 'mts_else_mto' else 'mto'
        delay = 0
        seen = self.env['stock.rule']
        while True:
            rule = self._find_rule(plan, product, location, warehouse)
            if not rule or rule in seen or rule.action not in ('pull', 'pull_push'):
                # bought or manufactured for the production itself
                return location.warehouse_id, mode if rule else 'stock', delay
            seen |= rule
            location = rule.location_src_id
            if outside:
                delay += rule.delay
            if rule.procure_method == 'make_to_stock':
                return location.warehouse_id, 'stock', delay
            if rule.procure_method == 'mts_else_mto':
                mode = 'mtso'

    @api.model
    def _find_production_rule(self, product, location, production, warehouse):
        """ The rule a component of a production gets, as ``stock.move._adjust_procure_method``. """
        rule = StockRule = self.env['stock.rule']
        while location and not rule:
            domain = [
                ('location_src_id', '=', location.id), ('location_dest_id', '=', production.id),
                ('action', '!=', 'push')]
            rule = StockRule._search_rule(
                False, False, product, warehouse, [*domain, ('picking_type_id.code', '=', 'mrp_operation')])
            rule = rule or StockRule._search_rule(False, False, product, warehouse, domain)
            location = location.location_id
        return rule

    @api.model
    def _add_loop(self, plan, nodes, names):
        message = self.env._("Loop in the bills of materials or in the routes: %s", ' → '.join(names))
        plan.loops.append(message)
        for node in nodes:
            node.problem = message
            node.components = []
            node.byproducts = []

    @api.model
    def _sort_products(self, plan):
        """ Products before their components. Products that need themselves are taken out of the calculation. """
        while True:
            parents = {key: set() for key in plan.nodes}
            for key, node in plan.nodes.items():
                for link in (*node.components, *node.byproducts):
                    if link.key in parents:
                        parents[link.key].add(key)
            try:
                plan.sequence = list(TopologicalSorter(parents).static_order())
                break
            except CycleError as error:
                self._open_cycle(plan, [plan.nodes[key] for key in error.args[1]])
        for key in plan.sequence:
            node = plan.nodes[key]
            for link in node.components:
                child = plan.nodes[link.key]
                child.level = max(child.level, node.level + 1)

    @api.model
    def _open_cycle(self, plan, cycle):
        """ A circle closed by a by-product is no loop: the planned quantity of that by-product is just left out. """
        for node, following in zip(cycle, cycle[1:], strict=False):
            if following.key not in {link.key for link in node.components}:
                node.byproducts = [link for link in node.byproducts if link.key != following.key]
                following.notes.append(self.env._(
                    "Productions of %s also give this product, but their quantity depends on it: what they give is "
                    "counted once they are ordered.", node.product.display_name))
                return
        self._add_loop(plan, cycle, [node.product.display_name for node in cycle])

    # ------------------------------------------------------------------
    # Stock and existing orders
    # ------------------------------------------------------------------

    @api.model
    def _load_stock(self, plan, warehouse, nodes):
        domain = self.env['product.product']._get_domain_locations_new(warehouse.view_location_id.ids)[0]
        for product, quantity in self.env['stock.quant']._read_group(
                domain & Domain('product_id', 'in', list(nodes)), ['product_id'], ['quantity:sum']):
            nodes[product.id].stock = quantity

    @api.model
    def _get_move_domains(self, warehouse):
        """ Open moves into and out of a warehouse. Draft manufacturing orders count: they are orders already. """
        _quants, move_in, move_out, __, done_out = self.env['product.product']._get_domain_locations_new(
            warehouse.view_location_id.ids)
        draft_order = Domain('state', '=', 'draft') & (
            Domain('production_id.state', '=', 'draft') | Domain('raw_material_production_id.state', '=', 'draft'))
        is_open = Domain('state', 'in', OPEN_STATES) | draft_order
        return is_open & move_in, is_open & move_out, Domain('state', '=', 'done') & done_out

    @api.model
    def _get_customer_domain(self):
        return (
            Domain('location_dest_id.usage', '=', 'customer')
            | Domain('forecasted_location_id.usage', '=', 'customer'))

    @api.model
    def _load_moves(self, plan, warehouse, nodes):
        Move = self.env['stock.move'].with_context(active_test=False)
        in_plan = Domain('product_id', 'in', list(nodes))
        move_in, move_out, done_out = self._get_move_domains(warehouse)
        to_customer = self._get_customer_domain()
        is_component = Domain('raw_material_production_id', '!=', False)

        for product, date, state, quantity in Move._read_group(
                in_plan & move_out & is_component, ['product_id', 'date:day', 'state'], ['product_qty:sum']):
            node = nodes[product.id]
            day = plan.day(date.date())
            node.component_out[day] += quantity
            if state == 'draft' and self._trace_component(
                    plan, node.product, warehouse.manu_type_id.default_location_src_id, warehouse)[1] == 'mto':
                # Odoo orders it when the manufacturing order is confirmed
                node.ordered_with_parent[day] += quantity
        for product, date, quantity in Move._read_group(
                in_plan & move_out & ~is_component & to_customer, ['product_id', 'date:day'], ['product_qty:sum']):
            nodes[product.id].customer[plan.day(date.date())] += quantity
            nodes[product.id].customer_days[date.date()] += quantity
        for product, date, quantity in Move._read_group(
                in_plan & move_out & ~is_component & ~to_customer, ['product_id', 'date:day'], ['product_qty:sum']):
            nodes[product.id].other_out[plan.day(date.date())] += quantity

        for product, date, production, byproduct, order, quantity in Move._read_group(
                in_plan & move_in, ['product_id', 'date:day', 'production_id', 'byproduct_id', 'om_mps_order_id'],
                ['product_qty:sum']):
            node = nodes[product.id]
            if production and not byproduct and production.product_id == product:
                quantity *= 1 - node.loss
            self._add_receipt(plan, node, date.date(), quantity, order.date_needed)

        if plan.forecast_lines:
            first_day = min(plan.forecast_lines.mapped('date_from'))
            since = datetime.combine(first_day, time.min, tzinfo=ZoneInfo(plan.tz)).astimezone(UTC).replace(tzinfo=None)
            for product, date, quantity in Move._read_group(
                    in_plan & done_out & to_customer & Domain('date', '>=', since),
                    ['product_id', 'date:day'], ['product_qty:sum']):
                nodes[product.id].customer_days[date.date()] += quantity

    @api.model
    def _add_receipt(self, plan, node, date, quantity, date_needed=False):
        """ :param date_needed: the day the plan ordered it for: a later arrival is shown, but not ordered again """
        day = plan.day(date)
        node.receipts[day] += quantity
        node.receipts_for[min(day, plan.day(date_needed)) if date_needed else day] += quantity

    def _load_requests(self, plan, warehouse, nodes):
        """ Hook for orders that have no stock move yet, such as requests for quotation. """

    # ------------------------------------------------------------------
    # Forecast
    # ------------------------------------------------------------------

    @api.model
    def _load_typed_quantities(self, plan):
        """ Quantities to order typed by the planner, in the period of their date. """
        for line in self.env['om.mps.quantity'].search([
            ('company_id', '=', plan.company.id), ('date', '>=', plan.buckets[1]['start']),
        ]):
            node = plan.nodes.get((line.product_id.id, line.warehouse_id.id))
            index = plan.bucket_of(max(plan.day(line.date), 0))
            if node and index:
                node.typed[index] = node.typed.get(index, 0.0) + line.quantity

    @api.model
    def _load_forecasts(self, plan):
        """ Forecasts by product, those of kits on what they contain, and what is left of them.

        Deliveries to customers between the two dates of a forecast, done or to do, use it up. What is left is
        spread over the remaining days.
        """
        lines = defaultdict(list)
        for line in plan.forecast_lines:
            node = plan.nodes[line.product_id.id, line.warehouse_id.id]
            node.forecasts.append((line.date_from, line.date_to, line.quantity))
            if node.kind == 'kit':
                in_bom_unit = node.product.uom_id._compute_quantity(line.quantity, node.bom.uom_id, round=False)
                runs = in_bom_unit / node.bom.product_qty
                for link in node.components:
                    quantity = float_round(runs * link.per_run * link.line_ratio, precision_digits=plan.digits)
                    lines[link.key].append((line.date_from, line.date_to, quantity))
            else:
                lines[node.key].append((line.date_from, line.date_to, line.quantity))
        for key, node_lines in lines.items():
            node = plan.nodes[key]
            delivered = dict(node.customer_days)
            for date_from, date_to, quantity in sorted(node_lines, key=lambda line: (line[1], line[0])):
                for date in sorted(delivered):
                    if date_from <= date <= date_to:
                        used = min(quantity, delivered[date])
                        quantity -= used
                        delivered[date] -= used
                first_day = max(date_from, plan.today)
                if plan.is_zero(quantity):
                    continue
                for bucket in plan.buckets[1:]:
                    left = spread(quantity, first_day, date_to, bucket['start'], bucket['stop'], plan.digits)
                    if left:
                        node.forecast_left[max(plan.day(first_day), bucket['first'])] += left

    # ------------------------------------------------------------------
    # Net requirements
    # ------------------------------------------------------------------

    @api.model
    def _get_order_quantity(self, plan, node, quantity):
        """ What to order for a need: loss in production, minimum, multiple and batch size. """
        quantity += node.rule_extra
        quantity = max(quantity / (1 - node.loss), node.min_qty)
        if node.multiple:
            quantity = round_up(quantity, node.multiple)
        return self._get_batch_quantity(plan, node, quantity)

    @api.model
    def _get_batch_quantity(self, plan, node, quantity):
        if node.batch:
            quantity = round_up(quantity, node.batch)
        return float_round(quantity, precision_digits=plan.digits, rounding_method='UP')

    @api.model
    def _get_arrival(self, plan, node, day):
        """ The day a new order arrives: when it is needed, or as soon as the lead time allows. """
        if node.by_rule:
            return max(day - node.rule_horizon, node.lead + node.prepare)
        return max(day, node.lead)

    @api.model
    def _net_product(self, plan, node):
        """ Suggest orders where the stock does not reach, period by period.

        Two balances are kept. The expected one has every order on the day it really arrives: it is what the plan
        shows. The other one decides what to order: an order made by the plan counts from the day it was needed,
        and a need waits for a receipt that comes before a new order could.
        """
        if node.kind == 'kit':
            node.projected = [None] * len(plan.buckets)
            return
        expected, covered = self._get_balances(node)
        if node.kind != 'none':
            if_missing = self._plan_with_parent(plan, node, expected, covered)
            for index in range(len(plan.buckets)):
                self._plan_period(plan, node, expected, covered, index, if_missing[index])
        self._set_projection(plan, node, expected)
        for order in node.orders:
            self._push_order(plan, node, order)

    @api.model
    def _get_balances(self, node):
        """ ``(expected, covered)``, see ``_net_product``, before anything is ordered """
        expected, covered = Timeline(node.stock), Timeline(node.stock)
        for balance, receipts in ((expected, node.receipts), (covered, node.receipts_for)):
            for out in (node.customer, node.other_out, node.component_out, node.forecast_left):
                for day, quantity in out.items():
                    balance.add(day, -quantity)
            for day, quantity, _mode, _parent in node.planned_out:
                balance.add(day, -quantity)
            for day, quantity, _parent in node.planned_in:
                balance.add(day, quantity)
            for day, quantity in receipts.items():
                balance.add(day, quantity)
        return expected, covered

    @api.model
    def _plan_order(self, plan, node, expected, covered, index, day, quantity, **values):
        day = max(day, 0)
        arrival = self._get_arrival(plan, node, day)
        received, received_on = quantity * (1 - node.loss), arrival - node.early
        node.orders.append({
            'bucket': index, 'needed': day, 'arrival': arrival, 'start': arrival - node.offset,
            'order_by': day - node.lead - node.prepare, 'quantity': quantity,
            'received': received, 'received_on': received_on,
            'with_parent': False, 'typed': False, **values,
        })
        covered.add(min(day, received_on), received)
        expected.add(received_on, received)

    @api.model
    def _plan_with_parent(self, plan, node, expected, covered):
        """ What Odoo orders by itself with the order that needs it.

        :return: by period, what it orders with the parent only when the stock does not reach
        """
        with_parent, if_missing = defaultdict(float, node.ordered_with_parent), defaultdict(float)
        for day, quantity, mode, _parent in node.planned_out:
            if mode == 'mto':
                with_parent[day] += quantity
            elif mode == 'mtso':
                if_missing[plan.bucket_of(day)] += quantity
        for day, quantity in with_parent.items():
            if (index := plan.bucket_of(day)) is not None:
                quantity = self._get_batch_quantity(plan, node, quantity)
                self._plan_order(plan, node, expected, covered, index, day, quantity, with_parent=True)
        return if_missing

    @api.model
    def _plan_period(self, plan, node, expected, covered, index, if_missing):
        first, last = plan.buckets[index]['first'], plan.buckets[index]['last']
        # needs before today first, the safety stock is a matter of the first period
        level = node.safety if index else min(node.safety, 0.0)

        def get_missing():
            quantity = level - covered.highest(last, max(last, node.lead))
            return 0.0 if plan.is_zero(quantity) else max(quantity, 0.0)

        def plan_order(quantity, **values):
            day = first if covered.at(last) >= level else covered.short_since(first, last, level)
            self._plan_order(plan, node, expected, covered, index, day, quantity, **values)

        missing = get_missing()
        if missing and if_missing:
            plan_order(self._get_batch_quantity(plan, node, min(missing, if_missing)), with_parent=True)
            missing = get_missing()
        if index in node.typed:
            quantity = self._get_batch_quantity(plan, node, node.typed[index])
            if missing or not plan.is_zero(quantity):
                plan_order(quantity, typed=True, suggested=missing)
        elif missing:
            plan_order(self._get_order_quantity(plan, node, missing))

    @api.model
    def _set_projection(self, plan, node, expected):
        """ The stock at the end of each period, and the first day it is short during a period that ends well. """
        for index, bucket in enumerate(plan.buckets):
            node.projected.append(expected.at(bucket['last']))
            if plan.below(node.projected[index], 0.0):
                continue
            for day in expected.days_between(bucket['first'], bucket['last']):
                if plan.below(expected.at(day), 0.0):
                    node.dips[index] = day
                    break

    @api.model
    def _get_runs(self, plan, node, quantity):
        """ The runs of the bill of materials of each order made for a quantity. """
        if not node.bom:
            return [quantity]
        count = 1
        if node.batch and node.kind == 'manufacture':
            count = max(round(quantity / node.batch), 1)
        in_bom_unit = node.product.uom_id._compute_quantity(quantity / count, node.bom.uom_id)
        return [in_bom_unit / node.bom.product_qty] * count

    @api.model
    def _push_order(self, plan, node, order):
        """ Needs of components, and receipts of by-products, of a planned order. """
        if not (node.components or node.byproducts) or plan.is_zero(order['quantity']):
            return
        runs = self._get_runs(plan, node, order['quantity'])
        for link in node.components:
            # each order takes whole units of its components, as Odoo does
            quantity = sum(float_round(
                run * link.per_run, precision_digits=plan.digits, rounding_method='UP') for run in runs)
            quantity = float_round(quantity * link.line_ratio, precision_digits=plan.digits)
            day = max(order['start'] - link.delay, 0)
            plan.nodes[link.key].planned_out.append((day, quantity, link.mode, (node, order)))
        for link in node.byproducts:
            if child := plan.nodes.get(link.key):
                quantity = float_round(sum(runs) * link.per_run * link.line_ratio, precision_digits=plan.digits)
                child.planned_in.append((order['received_on'], quantity, (node, order)))

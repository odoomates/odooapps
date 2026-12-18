from datetime import UTC
from zoneinfo import ZoneInfo

from odoo import api, models
from odoo.fields import Domain
from odoo.tools import float_round


class OmMpsEngine(models.AbstractModel):
    _inherit = 'om.mps.engine'

    @api.model
    def _load_products(self, plan):
        # one query instead of one per product without vendor price
        plan.cache['purchased'] = {product.id for [product] in self.env['purchase.order.line']._read_group(
            Domain('state', '=', 'purchase') & Domain('company_id', '=', plan.company.id)
            & Domain('product_id', '!=', False), ['product_id'])}
        return super()._load_products(plan)

    @api.model
    def _is_route_possible(self, plan, product, warehouse, route):
        if 'buy' in route.rule_ids.mapped('action') and not (
                product.seller_ids or product.id in plan.cache['purchased']):
            return False
        return super()._is_route_possible(plan, product, warehouse, route)

    @api.model
    def _find_seller(self, plan, node):
        """ Vendor, delay and unit, as Odoo finds them when it orders: the vendor prices, or the last purchase. """
        if node.orderpoint and node.orderpoint.supplier_id:
            return node.orderpoint.supplier_id._get_seller_info()
        # alone, or Odoo would join the long list of products of the plan to each vendor price
        return self.env['stock.rule']._pick_supplier(plan.company, node.product.with_prefetch())

    @api.model
    def _resolve_buy(self, plan, nodes):
        subcontracted = []
        products = self.env['product.product'].union(node.product for node in nodes)
        products.seller_ids.fetch(['partner_id', 'min_qty', 'delay', 'price', 'uom_id', 'product_id', 'sequence'])
        for node in nodes:
            node.seller = self._find_seller(plan, node)
            if not node.seller:
                node.problem = self.env._("This product is purchased, but it has no vendor.")
                continue
            vendor = node.seller['partner_id']
            node.kind = 'buy'
            node.source = vendor.display_name
            node.bom = self._get_subcontract_bom(plan, node)
            if node.bom:
                node.kind = 'subcontract'
                subcontracted.append(node)
            self._set_lead_times(
                plan, node, prepare=plan.company.days_to_purchase, supplierinfo=node.seller['supplierinfo'])
            unit = node.product.uom_id
            if not node.multiple:
                # whole units of the vendor, as the reordering rules
                node.multiple = node.seller['uom_id']._compute_quantity(1, unit, round=False)
            if not node.min_qty and not node.by_rule:
                node.min_qty = min((
                    price.uom_id._compute_quantity(price.min_qty, unit)
                    for price in node.product.with_company(plan.company)._prepare_sellers()
                    if price.partner_id == vendor), default=0.0)
        self._load_kits(plan, [node.bom for node in subcontracted])
        for node in subcontracted:
            node.offset = node.pull_delay + node.bom.produce_delay
            partner = node.seller['partner_id'].with_company(plan.company)
            self._set_components(
                plan, node, partner.property_stock_subcontractor or plan.company.subcontracting_location_id)

    @api.model
    def _get_subcontract_bom(self, plan, node):
        Bom = self.env['mrp.bom']
        # only with the subcontracting app
        if not hasattr(Bom, '_bom_subcontract_find') or 'subcontract' not in node.product.bom_ids.mapped('type'):
            return None
        return Bom._bom_subcontract_find(
            node.product, picking_type=node.final_rule.picking_type_id, company_id=plan.company.id,
            bom_type='subcontract', subcontractor=node.seller['partner_id']) or None

    @api.model
    def _get_arrival(self, plan, node, day):
        """ Vendors that deliver on one day of the week: the last such day before the need. """
        arrival = super()._get_arrival(plan, node, day)
        vendor = node.seller.get('partner_id')
        if not vendor or node.by_rule or vendor.group_rfq != 'week' or vendor.group_on == 'default':
            return arrival
        too_late = (plan.date(arrival).isoweekday() - int(vendor.group_on)) % 7
        return arrival - too_late if arrival - too_late >= node.lead else arrival - too_late + 7

    @api.model
    def _get_request_lines(self, warehouse, product_ids):
        """ Lines of requests for quotation: ordered, but without a receipt yet. """
        return self.env['purchase.order.line'].search(
            Domain('state', 'in', ('draft', 'sent', 'to approve'))
            & Domain('product_id', 'in', product_ids)
            & Domain('order_id.picking_type_id.warehouse_id', '=', warehouse.id)
            & Domain('order_id.picking_type_id.code', '=', 'incoming')
            & Domain('move_ids', '=', False))

    @api.model
    def _get_request_date(self, plan, line):
        date = line.date_planned or line.order_id.date_planned or line.order_id.date_order
        return date.replace(tzinfo=UTC).astimezone(ZoneInfo(plan.tz)).date()

    @api.model
    def _get_request_quantity(self, line):
        return line.uom_id._compute_quantity(line.product_qty, line.product_id.uom_id, round=False)

    @api.model
    def _load_requests(self, plan, warehouse, nodes):
        result = super()._load_requests(plan, warehouse, nodes)
        for line in self._get_request_lines(warehouse, list(nodes)):
            node = nodes[line.product_id.id]
            date, quantity = self._get_request_date(plan, line), self._get_request_quantity(line)
            self._add_receipt(plan, node, date, quantity, line.om_mps_order_id.date_needed)
            if node.kind == 'subcontract' and line.partner_id.commercial_partner_id == (
                    node.seller['partner_id'].commercial_partner_id):
                self._load_request_components(plan, node, line, plan.day(date), quantity)
        return result

    @api.model
    def _load_request_components(self, plan, node, line, arrival, quantity):
        """ What the subcontractor will need from the warehouse when the request is confirmed. """
        [runs] = self._get_runs(plan, node, quantity)
        for link in node.components:
            needed = float_round(runs * link.per_run, precision_digits=plan.digits, rounding_method='UP')
            needed = float_round(needed * link.line_ratio, precision_digits=plan.digits)
            day = max(arrival - node.offset - link.delay, -1)
            child = plan.nodes[link.key]
            child.component_out[day] += needed
            child.requests.append((day, needed, line))
            if link.mode == 'mto':
                child.ordered_with_parent[day] += needed

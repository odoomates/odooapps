from collections import defaultdict
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import format_date

from .mps_tools import spread


class OmMpsPlan(models.AbstractModel):
    """ What the screen of the material plan reads and does. """
    _name = 'om.mps.plan'
    _description = 'Material Plan'

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------

    @api.model
    def _get_warehouse(self, warehouse_id, operation='read'):
        """ The warehouse, after checking that the user may read or change its plan. """
        self.env['om.mps.item'].check_access(operation)
        warehouse = self.env['stock.warehouse'].search([
            ('id', '=', warehouse_id), ('company_id', 'in', self.env.companies.ids)])
        if not warehouse:
            raise UserError(self.env._("This warehouse does not exist, or it belongs to another company."))
        return warehouse

    @api.model
    def _get_product(self, product_id):
        product = self.env['product.product'].browse(product_id).exists()
        product.check_access('read')
        return product

    @api.model
    def _get_period(self, company, period):
        return period if period in ('day', 'week', 'month') else company.om_mps_period

    @api.model
    def _compute(self, company, period=None):
        period = self._get_period(company, period)
        return self.env['om.mps.engine']._compute_plan(company, period, company.sudo().om_mps_period_count)

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------

    @api.model
    def get_plan(self, warehouse_id=None, period=None):
        self.env['om.mps.item'].check_access('read')
        warehouses = self.env['stock.warehouse'].search([('company_id', 'in', self.env.companies.ids)])
        warehouse = warehouses.filtered(lambda warehouse: warehouse.id == warehouse_id)
        warehouse = warehouse or self.env.user._get_default_warehouse_id() or warehouses[:1]
        if not warehouse:
            raise UserError(self.env._("Create a warehouse first."))
        company = warehouse.company_id
        plan = self._compute(company, period)
        nodes = [plan.nodes[key] for key in plan.sequence if key[1] == warehouse.id]
        nodes.sort(key=lambda node: (
            node.level, not node.item, node.item.sequence if node.item else 0, node.product.display_name or ''))
        return {
            'warehouses': [{'id': record.id, 'name': record.name} for record in warehouses],
            'warehouse_id': warehouse.id,
            'period': plan.period,
            'today': fields.Date.to_string(plan.today),
            'periods': [{
                'key': bucket['key'], 'label': bucket['label'], 'title': bucket['title'],
            } for bucket in plan.buckets],
            'rows': [self._get_row(plan, node) for node in nodes],
            'loops': plan.loops,
            'can_edit': self.env['om.mps.item'].has_access('write'),
        }

    @api.model
    def _get_kind_label(self, node):
        return {
            'manufacture': self.env._("Manufacture"),
            'transfer': self.env._("From %s", node.source),
            'kit': self.env._("Kit"),
        }.get(node.kind, '')

    @api.model
    def _get_row(self, plan, node):
        size = len(plan.buckets)

        def by_period(days):
            values = [0.0] * size
            for day, quantity in days:
                if (index := plan.bucket_of(day)) is not None:
                    values[index] += quantity
            return [round(value, plan.digits) for value in values] if any(values) else False

        forecast = [0.0] * size
        for date_from, date_to, quantity in node.forecasts:
            for index, share in self._spread_forecast(plan, date_from, date_to, quantity):
                forecast[index] += share
        return {
            'id': f'{node.product.id}-{node.warehouse.id}',
            'product_id': node.product.id,
            'warehouse_id': node.warehouse.id,
            'name': node.product.display_name,
            'unit': node.product.uom_id.display_name,
            'kind': node.kind,
            'kind_label': self._get_kind_label(node),
            'item_id': node.item.id if node.item else False,
            'level': node.level,
            'lead': node.lead + node.prepare,
            'stock': round(node.stock, plan.digits),
            'safety': node.safety,
            'problem': node.problem,
            'notes': node.notes,
            'rule': node.orderpoint.display_name if node.by_rule else False,
            'forecast': [round(value, plan.digits) for value in forecast] if any(forecast) else False,
            'forecast_left': by_period(node.forecast_left.items()),
            'customer': by_period(node.customer.items()),
            'other': by_period(node.other_out.items()),
            'components': by_period(node.component_out.items()),
            'planned_components': by_period((day, quantity) for day, quantity, *__ in node.planned_out),
            'incoming': by_period(node.receipts.items()),
            'planned_byproducts': by_period((day, quantity) for day, quantity, _parent in node.planned_in),
            'projected': [value if value is None else round(value, plan.digits) + 0.0 for value in node.projected],
            'dips': {index: self._format_day(plan, day) for index, day in node.dips.items()},
            'next_receipt': self._get_next_receipts(plan, node),
            'typed': dict(node.typed),
            'orders': [self._get_order_row(plan, node, order) for order in node.orders],
        }

    @api.model
    def _spread_forecast(self, plan, date_from, date_to, quantity):
        """ The typed forecast of each period, days already passed included. """
        for index, bucket in enumerate(plan.buckets[1:], 1):
            share = spread(quantity, date_from, date_to, bucket['start'], bucket['stop'], plan.digits)
            if share:
                yield index, share

    @api.model
    def _format_day(self, plan, day):
        key = ('format_day', day)
        if key not in plan.cache:
            plan.cache[key] = format_date(self.env, plan.date(day))
        return plan.cache[key]

    @api.model
    def _get_next_receipts(self, plan, node):
        """ For the periods with a negative stock and nothing to order: when the next receipt comes. """
        result = {}
        ordered = {order['bucket'] for order in node.orders}
        for index, value in enumerate(node.projected):
            if value is not None and plan.below(value, 0.0) and index not in ordered:
                last = plan.buckets[index]['last']
                days = [day for day, quantity in node.receipts.items() if day > last and quantity > 0]
                days += [order['received_on'] for order in node.orders if order['received_on'] > last]
                if days:
                    result[index] = self._format_day(plan, min(days))
        return result

    @api.model
    def _get_order_row(self, plan, node, order):
        return {
            'bucket': order['bucket'],
            'quantity': order['quantity'],
            'typed': order['typed'],
            'with_parent': order['with_parent'],
            'late': order['order_by'] < 0,
            'due': order['order_by'] <= plan.buckets[1]['last'],
            'needed': self._format_day(plan, order['needed']),
            'arrival': self._format_day(plan, order['received_on']),
            'arrives_late': order['received_on'] > order['needed'],
            'order_by': self._format_day(plan, order['order_by']),
            'can_order': self._can_order(plan, node, order),
        }

    @api.model
    def _can_order(self, plan, node, order):
        return not (node.problem or node.by_rule or order['with_parent'] or plan.is_zero(order['quantity']))

    # ------------------------------------------------------------------
    # Where a number comes from
    # ------------------------------------------------------------------

    @api.model
    def get_details(self, warehouse_id, product_id, key, period=None):
        """ The orders, forecasts and planned orders behind the numbers of one period. """
        warehouse = self._get_warehouse(warehouse_id)
        plan = self._compute(warehouse.company_id, period)
        node = plan.nodes.get((product_id, warehouse.id))
        index = next((index for index, bucket in enumerate(plan.buckets) if bucket['key'] == key), None)
        if not node or index is None:
            return {'demand': [], 'supply': []}
        bucket = plan.buckets[index]
        demand, supply = self._get_move_details(plan, node, bucket)
        for day, quantity in node.forecast_left.items():
            if bucket['first'] <= day <= bucket['last']:
                demand.append(self._get_detail(plan, self.env._("Forecast not ordered yet"), day, quantity))
        for day, quantity, _mode, (parent, order) in node.planned_out:
            if bucket['first'] <= day <= bucket['last']:
                demand.append(self._get_detail(
                    plan, self._get_planned_label(plan, parent, order), day, quantity))
        for day, quantity, (parent, order) in node.planned_in:
            if bucket['first'] <= day <= bucket['last']:
                supply.append(self._get_detail(
                    plan, self.env._("By-product: %s", self._get_planned_label(plan, parent, order)), day, quantity))
        for result, details in zip((demand, supply), self._get_request_details(plan, node, bucket), strict=True):
            result += details
        return {'demand': demand, 'supply': supply}

    @api.model
    def _get_detail(self, plan, name, day, quantity, record=None):
        return {
            'name': name, 'date': self._format_day(plan, day), 'quantity': round(quantity, plan.digits),
            'model': record._name if record else False, 'res_id': record.id if record else False,
        }

    @api.model
    def _get_planned_label(self, plan, node, order):
        quantity = f"{order['quantity']:.{plan.digits}f}"
        values = {
            'product': node.product.display_name,
            'quantity': quantity.rstrip('0').rstrip('.') if '.' in quantity else quantity,
            'unit': node.product.uom_id.name,
            'warehouse': node.warehouse.name,
        }
        if node.kind == 'transfer':
            return self.env._("To order for %(warehouse)s: %(quantity)s %(unit)s %(product)s", **values)
        return self.env._("To order: %(quantity)s %(unit)s %(product)s", **values)

    @api.model
    def _get_utc(self, plan, date):
        return datetime.combine(date, time.min, tzinfo=ZoneInfo(plan.tz)).astimezone(UTC).replace(tzinfo=None)

    @api.model
    def _get_date_domain(self, plan, bucket, field='date'):
        """ The dates of a period: from today on for the current one, all the past for the late one. """
        domain = Domain(field, '<', self._get_utc(plan, plan.date(bucket['last'] + 1)))
        if bucket['start']:
            domain &= Domain(field, '>=', self._get_utc(plan, plan.date(bucket['first'])))
        return domain

    @api.model
    def _get_move_details(self, plan, node, bucket):
        move_in, move_out, _done = self.env['om.mps.engine']._get_move_domains(node.warehouse)
        in_period = self._get_date_domain(plan, bucket) & Domain('product_id', '=', node.product.id)
        result = []
        for domain in (move_out, move_in):
            by_document = defaultdict(lambda: self.env['stock.move'])
            for move in self.env['stock.move'].sudo().search(domain & in_period, order='date, id'):
                document = move.raw_material_production_id or move.production_id or move.picking_id or move
                by_document[document] |= move
            result.append([self._get_detail(
                plan, self._get_document_label(document, moves), plan.day(self._to_local(plan, moves[0].date)),
                sum(moves.mapped('product_qty')), document,
            ) for document, moves in by_document.items()])
        return result

    @api.model
    def _to_local(self, plan, date):
        return date.replace(tzinfo=UTC).astimezone(ZoneInfo(plan.tz)).date()

    @api.model
    def _get_document_label(self, document, moves):
        if document._name == 'mrp.production':
            return f'{document.name} - {document.product_id.display_name}'
        origin = document.origin
        partner = moves.partner_id[:1].display_name
        return ' - '.join(part for part in (document.display_name, origin, partner) if part)

    def _get_request_details(self, plan, node, bucket):
        """ Hook for orders that have no stock move yet, see ``om.mps.engine._load_requests``: ``(demand, supply)``. """
        return [], []

    # ------------------------------------------------------------------
    # Planning
    # ------------------------------------------------------------------

    @api.model
    def add_products(self, warehouse_id, product_ids):
        """ Plan products in a warehouse; their components follow by themselves. """
        warehouse = self._get_warehouse(warehouse_id, 'create')
        warehouse._om_mps_lock()
        Item = self.env['om.mps.item']
        planned = Item.search([('warehouse_id', '=', warehouse.id), ('product_id', 'in', product_ids)]).product_id
        products = self.env['product.product'].search([('id', 'in', product_ids)]) - planned
        return Item.create([{'product_id': product.id, 'warehouse_id': warehouse.id} for product in products]).ids

    @api.model
    def _get_typing_period(self, warehouse, key, period):
        company = warehouse.company_id
        plan = self.env['om.mps.engine'].sudo()._init_plan(
            company, self._get_period(company, period), company.om_mps_period_count)
        for bucket in plan.buckets[1:]:
            if bucket['key'] == key:
                return bucket
        raise UserError(self.env._("This period is over. Refresh the plan."))

    @api.model
    def set_forecast(self, warehouse_id, product_id, key, quantity, period=None):
        warehouse = self._get_warehouse(warehouse_id, 'write')
        bucket = self._get_typing_period(warehouse, key, period)
        self.env['om.mps.forecast']._set_forecast(
            self._get_product(product_id), warehouse, bucket['start'], bucket['stop'],
            self._check_quantity(quantity or 0))

    @api.model
    def set_quantity(self, warehouse_id, product_id, key, quantity, period=None):
        """ :param quantity: None or False for the quantity suggested by the plan """
        warehouse = self._get_warehouse(warehouse_id, 'write')
        bucket = self._get_typing_period(warehouse, key, period)
        if quantity is False:
            quantity = None
        self.env['om.mps.quantity']._set_quantity(
            self._get_product(product_id), warehouse, bucket['start'], bucket['stop'], self._check_quantity(quantity))

    @api.model
    def _check_quantity(self, quantity):
        if quantity is not None and quantity < 0:
            raise UserError(self.env._("A quantity cannot be negative."))
        return quantity

    @api.model
    def create_orders(self, warehouse_id, lines, period=None):
        """ Order lines of the plan.

        The plan is computed again first. When a quantity is not the one the user has seen, because of another
        planner, a second click or an order made meanwhile, nothing at all is ordered.

        :param list lines: ``{'product_id', 'key', 'quantity'}``, ``key`` being the period
        """
        warehouse = self._get_warehouse(warehouse_id, 'write')
        company = warehouse.company_id
        self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)])._om_mps_lock()
        plan = self._compute(company, period)
        suggested = {
            (node.product.id, plan.buckets[order['bucket']]['key']): (node, order)
            for node in plan.nodes.values() if node.warehouse == warehouse
            for order in node.orders if self._can_order(plan, node, order)
        }
        confirmed = {(line['product_id'], line['key']): line['quantity'] for line in lines}
        for key, quantity in confirmed.items():
            if key not in suggested or not plan.is_zero(suggested[key][1]['quantity'] - quantity):
                return {'changed': True, 'created': [], 'failed': []}

        created, failed = [], []
        rank = {key: index for index, key in enumerate(plan.sequence)}
        # components first
        to_order = sorted((suggested[key] for key in confirmed), key=lambda line: -rank[line[0].key])
        for node, order in to_order:
            result = self.env['om.mps.order']._order_from_plan(plan, node, order)
            if isinstance(result, str):
                failed.append({'product': node.product.display_name, 'reason': result})
                continue
            created.append({
                'id': result.id, 'product': node.product.display_name, 'documents': result.documents})
            if order['typed']:
                self._close_typed_quantity(plan, node, order)
        return {'changed': False, 'created': created, 'failed': failed}

    @api.model
    def _close_typed_quantity(self, plan, node, order):
        """ The typed quantity is ordered. Where the planner chose less than suggested, the period stays at zero:
        the rest is for the following periods, as it was before the order. """
        bucket = plan.buckets[order['bucket']]
        rest = plan.below(order['received'], order['suggested'])
        self.env['om.mps.quantity']._set_quantity(
            node.product, node.warehouse, bucket['start'], bucket['stop'], 0.0 if rest else None)

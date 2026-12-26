from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

VARIANCES = ('price_var', 'qty_var', 'time_var', 'rate_var', 'extra_var', 'byproduct_var')
PARTS = ('material', 'time', 'extra', 'byproduct')
# the figures of an order that add up
SUMS = ('produced', 'planned_cost', 'actual_cost', 'variance', *VARIANCES, 'stock_value', 'stock_diff', 'scrap',
        *('%s_%s' % (part, kind) for part in PARTS for kind in ('planned', 'actual')))


class OmMrpCostReportOrders(models.AbstractModel):
    _name = 'om.mrp.cost.report.orders'
    _inherit = 'om.mrp.cost.report'
    _description = 'Production Cost Analysis'

    _report_name = _lt('Cost Analysis')
    _report_description = _lt('Planned against actual cost of the orders done, and where the difference comes from.')
    _report_icon = 'payments'
    _report_sequence = 10
    _report_overview = 1
    _report_rounding = True
    _report_group_by = ('category', 'product', 'order', 'month', 'company')
    _report_default_group_by = ('product', 'order')
    _report_has_details = True
    _report_compare_keys = ('actual_cost',)

    @api.model
    def _om_get_columns(self, options):
        cost, cause, unit = self.env._("Cost"), self.env._("Where the Variance Comes From"), self.env._("Unit Cost")
        parts = self.env._("Parts of the Cost")

        def amount(key, label, **extra):
            return {'key': key, 'label': label, 'type': 'monetary', 'aggregate': 'sum', **extra}

        return [
            {'key': 'planned_qty', 'label': self.env._("Planned Quantity"), 'type': 'float', 'detail_only': True,
             'visible': False, 'digits': self._om_digits(),
             'help': self.env._("Of a component, or the hours of an operation, for the quantity produced.")},
            {'key': 'actual_qty', 'label': self.env._("Actual Quantity"), 'type': 'float', 'detail_only': True,
             'visible': False, 'digits': self._om_digits()},
            {'key': 'produced', 'label': self.env._("Produced"), 'type': 'float', 'aggregate': 'sum',
             'digits': self._om_digits()},
            {'key': 'uom', 'label': self.env._("Unit"), 'type': 'char'},
            amount('planned_cost', self.env._("Planned"), group=cost, help=self.env._(
                "The plan kept when the order was confirmed, for the quantity really produced.")),
            amount('actual_cost', self.env._("Actual"), group=cost, optional=False, help=self.env._(
                "Components consumed, work center time and extra cost, less the share of the by-products.")),
            amount('variance', self.env._("Variance"), group=cost, optional=False, help=self.env._(
                "Actual less planned: positive when it cost more than planned.")),
            {'key': 'variance_pct', 'label': self.env._("Variance %"), 'type': 'percent', 'group': cost},
            amount('price_var', self.env._("Material Price"), group=cause, help=self.env._(
                "The price of the components against the planned one, on the quantity used.")),
            amount('qty_var', self.env._("Material Quantity"), group=cause, help=self.env._(
                "The quantity of the components against the planned one, at the planned price.")),
            amount('time_var', self.env._("Time"), group=cause, help=self.env._(
                "The hours against the planned ones, at the planned hourly cost.")),
            amount('rate_var', self.env._("Hourly Cost"), group=cause, help=self.env._(
                "The hourly cost of the work centers against the planned one, on the hours spent.")),
            amount('extra_var', self.env._("Extra Cost"), group=cause, visible=False),
            amount('byproduct_var', self.env._("By-products"), group=cause, help=self.env._(
                "What the by-products take off the cost of the product, against what was planned.")),
            {'key': 'planned_unit', 'label': self.env._("Planned Unit Cost"), 'type': 'monetary', 'group': unit},
            {'key': 'actual_unit', 'label': self.env._("Actual Unit Cost"), 'type': 'monetary', 'group': unit},
            amount('material_planned', self.env._("Material Planned"), group=parts, visible=False),
            amount('material_actual', self.env._("Material Actual"), group=parts, visible=False),
            amount('time_planned', self.env._("Work Centers Planned"), group=parts, visible=False),
            amount('time_actual', self.env._("Work Centers Actual"), group=parts, visible=False),
            amount('extra_planned', self.env._("Extra Cost Planned"), group=parts, visible=False),
            amount('extra_actual', self.env._("Extra Cost Actual"), group=parts, visible=False),
            amount('byproduct_planned', self.env._("By-products Planned"), group=parts, visible=False),
            amount('byproduct_actual', self.env._("By-products Actual"), group=parts, visible=False),
            amount('scrap', self.env._("Scrap"), help=self.env._(
                "What was scrapped from the order. Odoo does not count it in the cost of the product.")),
            amount('stock_value', self.env._("Value in Stock"), visible=False, help=self.env._(
                "What Odoo valued the finished product at when it entered the stock.")),
            amount('stock_diff', self.env._("Not in Stock Value"), visible=False, help=self.env._(
                "The actual cost less the value in stock. A product at standard cost enters the stock at its "
                "standard price whatever it cost.")),
            {'key': 'basis_label', 'label': self.env._("Plan"), 'type': 'char', 'visible': False},
        ]

    @api.model
    def _om_get_rows(self, options):
        return [{**self._om_order_dimensions(cost), **{key: cost[key] for key in SUMS}, 'cost': cost}
                for cost in self._om_orders(options)]

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        single = self._om_set_unit(node, 'product_id', ('produced',))
        values['variance_pct'] = self._om_percent(values['variance'], values['planned_cost'])
        values['planned_unit'] = values['actual_unit'] = False
        if single and values['produced']:
            values['planned_unit'] = values['planned_cost'] / values['produced']
            values['actual_unit'] = values['actual_cost'] / values['produced']
        if len({row['basis'] for row in node['rows']}) == 1:
            values['basis_label'] = {
                'confirmed': self.env._("Kept at confirmation"),
                'installed': self.env._("Kept at installation"),
                'rebuilt': self.env._("Rebuilt"),
            }[node['rows'][0]['basis']]
        self._om_set_tones(values, ('variance', 'variance_pct', *VARIANCES))

    @api.model
    def _om_detail_lines(self, node, options):
        if node['dim'] != 'order' and len({row['order_id'] for row in node['rows']}) > 1:
            return [self._om_order_line(node, row) for row in sorted(
                node['rows'], key=lambda row: (row['day'], row['order_id']), reverse=True)]
        return [line for row in node['rows'] for line in self._om_cost_lines(node, row['cost'])]

    @api.model
    def _om_order_line(self, node, row):
        detail = {'rows': [row], 'values': {key: row[key] for key in SUMS}}
        self._om_finalize_node(detail, {})
        return self._om_detail(node, row['order_id'], self._om_order_label(row), detail['values'],
                               ('mrp.production', row['order_id']))

    @api.model
    def _om_cost_lines(self, node, cost):
        """What an order is made of: its components, operations, extra cost, by-products and scrap."""
        lines = []
        keys = ('planned_qty', 'actual_qty', 'planned_cost', 'actual_cost', 'variance')

        def add(index, name, values, variances, open_record):
            values['variance_pct'] = self._om_percent(values['variance'], values['planned_cost'])
            self._om_set_tones(values, ('variance', 'variance_pct', *variances))
            lines.append(self._om_detail(node, '%s-%s' % (cost['order_id'], index), name, values, open_record))

        for line in cost['components']:
            add('c%s' % line['component_id'], line['name'], {
                **{key: line[key] for key in keys}, 'price_var': line['price_var'], 'qty_var': line['qty_var'],
                'planned_unit': line['planned_price'], 'actual_unit': line['actual_price'],
                'uom': line['uom'],
            }, ('price_var', 'qty_var'), ('product.product', line['component_id']))
        for index, line in enumerate(cost['operations']):
            add('o%s' % index, '%s (%s)' % (line['name'], line['workcenter_name']), {
                **{key: line[key] for key in keys}, 'rate_var': line['price_var'], 'time_var': line['qty_var'],
                'planned_unit': line['planned_price'], 'actual_unit': line['actual_price'],
                'uom': self.env._("Hours"),
            }, ('rate_var', 'time_var'), line['workorder_id'] and ('mrp.workorder', line['workorder_id']))
        if cost['extra_planned'] or cost['extra_actual']:
            add('extra', self.env._("Extra cost"), {
                'planned_cost': cost['extra_planned'], 'actual_cost': cost['extra_actual'],
                'variance': cost['extra_var'], 'extra_var': cost['extra_var'],
            }, ('extra_var',), False)
        for line in cost['byproducts']:
            variance = line['planned_cost'] - line['actual_cost']
            add('b%s' % line['component_id'], self.env._("By-product: %s", line['name']), {
                'planned_qty': line['planned_qty'], 'actual_qty': line['actual_qty'],
                'planned_cost': -line['planned_cost'], 'actual_cost': -line['actual_cost'],
                'variance': variance, 'byproduct_var': variance, 'uom': line['uom'],
            }, ('byproduct_var',), ('product.product', line['component_id']))
        for line in cost['scraps']:
            lines.append(self._om_detail(
                node, 's%s' % line['move_id'], self.env._("Scrap: %s", line['name']),
                {'actual_qty': line['quantity'], 'uom': line['uom'], 'scrap': line['value']},
                ('stock.move', line['move_id'])))
        return lines

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        planned, actual = (sum(row[key] for row in rows) for key in ('planned_cost', 'actual_cost'))
        over = [row for row in rows if row['variance'] >= 0.005]
        variance = actual - planned
        return [
            {'key': 'actual_cost', 'label': self.env._("Actual cost"), 'value': actual, 'type': 'monetary',
             'icon': 'payments'},
            {'key': 'planned_cost', 'label': self.env._("Planned cost"), 'value': planned, 'type': 'monetary',
             'icon': 'calendar_today'},
            {'key': 'variance', 'label': self.env._("Variance"), 'value': variance, 'type': 'monetary',
             'icon': 'sync_alt', 'tone': 'danger' if variance > 0 else 'success'},
            {'key': 'over', 'label': self.env._("Orders over the plan"), 'value': len(over), 'type': 'int',
             'icon': 'warning', 'tone': 'warning' if over else 'success', 'filter': 'over'},
            {'key': 'orders', 'label': self.env._("Orders done"), 'value': len(rows), 'type': 'int', 'icon': 'build'},
            {'key': 'scrap', 'label': self.env._("Scrap"), 'value': sum(row['scrap'] for row in rows),
             'type': 'monetary', 'icon': 'delete', 'filter': 'scrap'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        if kpi == 'over':
            return [row for row in rows if row['variance'] >= 0.005]
        if kpi == 'scrap':
            return [row for row in rows if row['cost']['scraps']]
        return rows

    @api.model
    def _om_get_chart(self, data, options):
        """The causes of the variance, the largest first."""
        labels = {
            'price_var': (self.env._("Material price: over"), self.env._("Material price: under")),
            'qty_var': (self.env._("Material quantity: over"), self.env._("Material quantity: under")),
            'time_var': (self.env._("Time: over"), self.env._("Time: under")),
            'rate_var': (self.env._("Hourly cost: over"), self.env._("Hourly cost: under")),
            'extra_var': (self.env._("Extra cost: over"), self.env._("Extra cost: under")),
            'byproduct_var': (self.env._("By-products: over"), self.env._("By-products: under")),
        }
        items = []
        for key, (over, under) in labels.items():
            value = sum(row[key] for row in data['rows'])
            if abs(value) >= 0.005:
                items.append({'key': key, 'label': over if value > 0 else under, 'value': abs(value),
                              'tone': 'danger' if value > 0 else 'success'})
        if not items:
            return None
        return {'type': 'bar', 'title': self.env._("Where the variance comes from"), 'value_type': 'monetary',
                'items': sorted(items, key=lambda item: -item['value'])}

from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

SUMS = ('planned_qty', 'actual_qty', 'planned_cost', 'actual_cost', 'variance', 'stock_value')


class OmMrpCostReportByproducts(models.AbstractModel):
    _name = 'om.mrp.cost.report.byproducts'
    _inherit = 'om.mrp.cost.report'
    _description = 'By-product Costs'

    _report_name = _lt('By-products')
    _report_description = _lt('What the by-products took of the cost of the orders, against what was planned.')
    _report_icon = 'recycling'
    _report_sequence = 40
    _report_rounding = True
    _report_filters = ('component', 'product', 'category', 'order')
    _report_group_by = ('component', 'product', 'category', 'order', 'month', 'company')
    _report_default_group_by = ('component', 'product')
    _report_has_details = True
    _report_compare_keys = ('actual_cost',)

    @api.model
    def _om_dimensions(self):
        dimensions = super()._om_dimensions()
        dimensions['component'] = {**dimensions['component'], 'label': self.env._("By-product"), 'icon': 'recycling'}
        return dimensions

    @api.model
    def _om_get_columns(self, options):
        quantity, share, cost = self.env._("Quantity"), self.env._("Cost Share"), self.env._("Cost")
        digits = {'type': 'float', 'digits': self._om_digits()}
        return [
            {'key': 'planned_qty', 'label': self.env._("Planned"), 'group': quantity, 'aggregate': 'sum', **digits},
            {'key': 'actual_qty', 'label': self.env._("Produced"), 'group': quantity, 'aggregate': 'sum', **digits},
            {'key': 'uom', 'label': self.env._("Unit"), 'group': quantity, 'type': 'char'},
            {'key': 'planned_share', 'label': self.env._("Planned Share"), 'group': share, 'type': 'percent'},
            {'key': 'actual_share', 'label': self.env._("Actual Share"), 'group': share, 'type': 'percent',
             'help': self.env._("A by-product that was not produced takes no share of the cost.")},
            {'key': 'planned_cost', 'label': self.env._("Planned Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum'},
            {'key': 'actual_cost', 'label': self.env._("Actual Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum', 'optional': False},
            {'key': 'variance', 'label': self.env._("Difference"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum', 'help': self.env._("More than planned lowers the cost of the main product.")},
            {'key': 'actual_unit', 'label': self.env._("Unit Cost"), 'type': 'monetary'},
            {'key': 'stock_value', 'label': self.env._("Value in Stock"), 'type': 'monetary', 'aggregate': 'sum',
             'help': self.env._("What Odoo valued the by-product at when it entered the stock: a product at "
                                "standard cost enters at its standard price.")},
        ]

    @api.model
    def _om_get_rows(self, options):
        chosen = set(options.get('component_ids') or [])
        return [{**self._om_order_dimensions(cost), 'component_id': line['component_id'],
                 **{key: line[key] for key in SUMS if key != 'variance'},
                 'variance': line['actual_cost'] - line['planned_cost'],
                 'planned_share': line['planned_share'], 'actual_share': line['actual_share']}
                for cost in self._om_orders(options) for line in cost['byproducts']
                if not chosen or line['component_id'] in chosen]

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        values['actual_unit'] = False
        if self._om_set_unit(node, 'component_id', ('planned_qty', 'actual_qty')) and values['actual_qty']:
            values['actual_unit'] = values['actual_cost'] / values['actual_qty']
        for key in ('planned_share', 'actual_share'):
            shares = {round(row[key], 4) for row in node['rows']}
            # one share for all, or none to show
            values[key] = shares.pop() if len(shares) == 1 and values['uom'] else False

    @api.model
    def _om_detail_lines(self, node, options):
        names = self._om_names('component', list({row['component_id'] for row in node['rows']}))
        lines = []
        for row in sorted(node['rows'], key=lambda row: (row['day'], row['order_id']), reverse=True):
            detail = {'rows': [row], 'values': {key: row[key] for key in SUMS}}
            self._om_finalize_node(detail, options)
            name = self._om_order_label(row)
            if len(names) > 1:
                name = '%s - %s' % (names.get(row['component_id'], ''), name)
            lines.append(self._om_detail(node, '%s-%s' % (row['order_id'], row['component_id']), name,
                                         detail['values'], ('mrp.production', row['order_id'])))
        return lines

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        missing = [row for row in rows if not row['actual_qty']]
        return [
            {'key': 'actual_cost', 'label': self.env._("Cost of the by-products"), 'type': 'monetary',
             'value': sum(row['actual_cost'] for row in rows), 'icon': 'recycling'},
            {'key': 'planned_cost', 'label': self.env._("Planned"), 'type': 'monetary',
             'value': sum(row['planned_cost'] for row in rows), 'icon': 'calendar_today'},
            {'key': 'missing', 'label': self.env._("Planned, not produced"), 'type': 'int', 'value': len(missing),
             'icon': 'warning', 'tone': 'warning' if missing else 'success', 'filter': 'missing'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        if kpi == 'missing':
            return [row for row in rows if not row['actual_qty']]
        return rows

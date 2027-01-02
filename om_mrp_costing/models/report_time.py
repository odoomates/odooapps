from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

SUMS = ('planned_hours', 'actual_hours', 'planned_cost', 'actual_cost', 'variance', 'time_var', 'rate_var')


class OmMrpCostReportTime(models.AbstractModel):
    _name = 'om.mrp.cost.report.time'
    _inherit = 'om.mrp.cost.report'
    _description = 'Work Center Time Cost'

    _report_name = _lt('Work Center Time')
    _report_description = _lt('Planned and actual hours of the work orders, and what the difference cost.')
    _report_icon = 'hourglass_bottom'
    _report_sequence = 30
    _report_overview = 3
    _report_rounding = True
    _report_filters = ('workcenter', 'product', 'category', 'order')
    _report_group_by = ('workcenter', 'operation', 'product', 'category', 'order', 'month', 'company')
    _report_default_group_by = ('workcenter', 'operation')
    _report_has_details = True
    _report_compare_keys = ('actual_hours', 'actual_cost')

    @api.model
    def _om_dimensions(self):
        # the operations are told apart by their name, which the same work of several products shares
        return {**super()._om_dimensions(), 'operation': {'label': self.env._("Operation"), 'icon': 'build'}}

    @api.model
    def _om_names(self, dim, ids):
        if dim == 'operation':
            return {name: name for name in ids}
        return super()._om_names(dim, ids)

    @api.model
    def _om_get_columns(self, options):
        hours, rate, cost = self.env._("Hours"), self.env._("Hourly Cost"), self.env._("Cost")
        return [
            {'key': 'planned_hours', 'label': self.env._("Planned"), 'group': hours, 'type': 'float', 'digits': 2,
             'aggregate': 'sum', 'help': self.env._("The expected time for the quantity really produced.")},
            {'key': 'actual_hours', 'label': self.env._("Actual"), 'group': hours, 'type': 'float', 'digits': 2,
             'aggregate': 'sum', 'optional': False},
            {'key': 'efficiency', 'label': self.env._("Efficiency"), 'group': hours, 'type': 'percent',
             'help': self.env._("Planned hours over actual hours: above 100 % is faster than planned.")},
            {'key': 'planned_rate', 'label': self.env._("Planned Rate"), 'group': rate, 'type': 'monetary'},
            {'key': 'actual_rate', 'label': self.env._("Actual Rate"), 'group': rate, 'type': 'monetary'},
            {'key': 'planned_cost', 'label': self.env._("Planned Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum'},
            {'key': 'actual_cost', 'label': self.env._("Actual Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum', 'optional': False},
            {'key': 'time_var', 'label': self.env._("Time Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'help': self.env._("(Actual hours - planned hours) x planned hourly cost.")},
            {'key': 'rate_var', 'label': self.env._("Rate Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'help': self.env._("(Actual hourly cost - planned hourly cost) x actual hours.")},
            {'key': 'variance', 'label': self.env._("Total Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'optional': False},
        ]

    @api.model
    def _om_get_rows(self, options):
        chosen = set(options.get('workcenter_ids') or [])
        return [{
            **self._om_order_dimensions(cost),
            'index': index,
            'workcenter_id': line['workcenter_id'],
            'operation_id': line['name'],
            'workorder': line['workorder_id'],
            'planned_hours': line['planned_qty'],
            'actual_hours': line['actual_qty'],
            'planned_cost': line['planned_cost'],
            'actual_cost': line['actual_cost'],
            'time_var': line['qty_var'],
            'rate_var': line['price_var'],
            'variance': line['variance'],
        } for cost in self._om_orders(options) for index, line in enumerate(cost['operations'])
            if not chosen or line['workcenter_id'] in chosen]

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        planned, actual = values['planned_hours'], values['actual_hours']
        values['efficiency'] = planned / actual * 100 if actual else False
        values['planned_rate'] = values['planned_cost'] / planned if planned else False
        values['actual_rate'] = values['actual_cost'] / actual if actual else False
        self._om_set_tones(values, ('time_var', 'rate_var', 'variance'))

    @api.model
    def _om_detail_lines(self, node, options):
        lines = []
        for row in sorted(node['rows'], key=lambda row: (row['day'], row['order_id'], -row['index']), reverse=True):
            detail = {'rows': [row], 'values': {key: row[key] for key in SUMS}}
            self._om_finalize_node(detail, options)
            name = self._om_order_label(row)
            if node['dim'] != 'operation':
                name = '%s - %s' % (name, row['operation_id'])
            lines.append(self._om_detail(
                node, '%s-%s' % (row['order_id'], row['index']), name, detail['values'],
                ('mrp.workorder', row['workorder']) if row['workorder'] else ('mrp.production', row['order_id'])))
        return lines

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        planned, actual, cost, variance = (sum(row[key] for row in rows) for key in (
            'planned_hours', 'actual_hours', 'actual_cost', 'variance'))
        efficiency = planned / actual * 100 if actual else 0.0
        slow = [row for row in rows if row['actual_hours'] - row['planned_hours'] >= 0.01]
        return [
            {'key': 'actual_hours', 'label': self.env._("Hours spent"), 'value': actual, 'type': 'float',
             'icon': 'hourglass_bottom'},
            {'key': 'efficiency', 'label': self.env._("Efficiency"), 'value': efficiency, 'type': 'percent',
             'icon': 'speed', 'tone': 'success' if efficiency >= 100 else 'warning'},
            {'key': 'actual_cost', 'label': self.env._("Time cost"), 'value': cost, 'type': 'monetary',
             'icon': 'factory'},
            {'key': 'variance', 'label': self.env._("Variance"), 'value': variance, 'type': 'monetary',
             'icon': 'sync_alt', 'tone': 'danger' if variance >= 0.005 else 'success'},
            {'key': 'slow', 'label': self.env._("Longer than planned"), 'value': len(slow), 'type': 'int',
             'icon': 'warning', 'tone': 'warning' if slow else 'success', 'filter': 'slow'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        if kpi == 'slow':
            return [row for row in rows if row['actual_hours'] - row['planned_hours'] >= 0.01]
        return rows

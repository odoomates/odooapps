from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

SUMS = ('planned_qty', 'actual_qty', 'planned_cost', 'actual_cost', 'variance', 'price_var', 'qty_var')


class OmMrpCostReportMaterials(models.AbstractModel):
    _name = 'om.mrp.cost.report.materials'
    _inherit = 'om.mrp.cost.report'
    _description = 'Material Variance'

    _report_name = _lt('Material Variance')
    _report_description = _lt('Planned and actual quantity and price of each component, and what the difference cost.')
    _report_icon = 'inventory_2'
    _report_sequence = 20
    _report_overview = 2
    _report_rounding = True
    _report_filters = ('component', 'product', 'category', 'order')
    _report_group_by = ('component', 'product', 'category', 'order', 'month', 'company')
    _report_default_group_by = ('component',)
    _report_has_details = True
    _report_compare_keys = ('actual_cost',)

    @api.model
    def _om_get_columns(self, options):
        quantity, price, cost = self.env._("Quantity"), self.env._("Unit Price"), self.env._("Cost")
        digits = {'type': 'float', 'digits': self._om_digits()}
        return [
            {'key': 'planned_qty', 'label': self.env._("Planned"), 'group': quantity, 'aggregate': 'sum', **digits,
             'help': self.env._("The planned quantity for what was really produced.")},
            {'key': 'actual_qty', 'label': self.env._("Used"), 'group': quantity, 'aggregate': 'sum', **digits},
            {'key': 'qty_pct', 'label': self.env._("Over Use %"), 'group': quantity, 'type': 'percent'},
            {'key': 'uom', 'label': self.env._("Unit"), 'group': quantity, 'type': 'char'},
            {'key': 'planned_price', 'label': self.env._("Planned Price"), 'group': price, 'type': 'monetary'},
            {'key': 'actual_price', 'label': self.env._("Actual Price"), 'group': price, 'type': 'monetary'},
            {'key': 'planned_cost', 'label': self.env._("Planned Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum'},
            {'key': 'actual_cost', 'label': self.env._("Actual Cost"), 'group': cost, 'type': 'monetary',
             'aggregate': 'sum', 'optional': False},
            {'key': 'price_var', 'label': self.env._("Price Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'help': self.env._("(Actual price - planned price) x quantity used.")},
            {'key': 'qty_var', 'label': self.env._("Quantity Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'help': self.env._("(Quantity used - planned quantity) x planned price. A component that was not "
                                "planned is all here.")},
            {'key': 'variance', 'label': self.env._("Total Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'optional': False},
        ]

    @api.model
    def _om_get_rows(self, options):
        chosen = set(options.get('component_ids') or [])
        return [{**self._om_order_dimensions(cost), 'component_id': line['component_id'], 'planned': line['planned'],
                 **{key: line[key] for key in SUMS}}
                for cost in self._om_orders(options) for line in cost['components']
                if not chosen or line['component_id'] in chosen]

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        values['qty_pct'] = values['planned_price'] = values['actual_price'] = False
        if self._om_set_unit(node, 'component_id', ('planned_qty', 'actual_qty')):
            planned, actual = values['planned_qty'], values['actual_qty']
            values['qty_pct'] = (actual - planned) / planned * 100 if planned else False
            values['planned_price'] = values['planned_cost'] / planned if planned else False
            values['actual_price'] = values['actual_cost'] / actual if actual else False
        self._om_set_tones(values, ('qty_pct', 'price_var', 'qty_var', 'variance'))

    @api.model
    def _om_detail_lines(self, node, options):
        names = self._om_names('component', list({row['component_id'] for row in node['rows']}))
        several = len(names) > 1
        lines = []
        for row in sorted(node['rows'], key=lambda row: (row['day'], row['order_id']), reverse=True):
            detail = {'rows': [row], 'values': {key: row[key] for key in SUMS}}
            self._om_finalize_node(detail, options)
            name = self._om_order_label(row)
            if several:
                name = '%s - %s' % (names.get(row['component_id'], ''), name)
            if not row['planned']:
                name = self.env._("%s (not planned)", name)
            lines.append(self._om_detail(node, '%s-%s' % (row['order_id'], row['component_id']), name,
                                         detail['values'], ('mrp.production', row['order_id'])))
        return lines

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']

        def total(key):
            return sum(row[key] for row in rows)

        def tone(value):
            return 'danger' if value >= 0.005 else 'success'

        unplanned = [row for row in rows if not row['planned']]
        return [
            {'key': 'actual_cost', 'label': self.env._("Material cost"), 'value': total('actual_cost'),
             'type': 'monetary', 'icon': 'inventory_2'},
            {'key': 'price_var', 'label': self.env._("Price variance"), 'value': total('price_var'),
             'type': 'monetary', 'icon': 'sell', 'tone': tone(total('price_var')), 'filter': 'price'},
            {'key': 'qty_var', 'label': self.env._("Quantity variance"), 'value': total('qty_var'),
             'type': 'monetary', 'icon': 'package_2', 'tone': tone(total('qty_var')), 'filter': 'quantity'},
            {'key': 'unplanned', 'label': self.env._("Not planned"), 'type': 'monetary', 'icon': 'warning',
             'value': sum(row['actual_cost'] for row in unplanned), 'tone': 'warning' if unplanned else 'success',
             'filter': 'unplanned'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        if kpi == 'price':
            return [row for row in rows if abs(row['price_var']) >= 0.005]
        if kpi == 'quantity':
            return [row for row in rows if abs(row['qty_var']) >= 0.005]
        if kpi == 'unplanned':
            return [row for row in rows if not row['planned']]
        return rows

    @api.model
    def _om_get_chart(self, data, options):
        items = self._om_top_items(data['rows'], 'variance', 'component_id', limit=8, tone='danger')
        if not items:
            return None
        return {'type': 'bar', 'title': self.env._("Components that cost the most over the plan"),
                'value_type': 'monetary', 'items': items}

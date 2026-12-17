from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_date
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the months of a column, by interval
INTERVALS = {'month': 1, 'quarter': 3, 'year': 12}
# more columns than this do not fit: the interval becomes a longer one
MAX_PERIODS = 24


class OmMrpCostReportTrend(models.AbstractModel):
    _name = 'om.mrp.cost.report.trend'
    _inherit = 'om.mrp.cost.report'
    _description = 'Unit Cost Trend'

    _report_name = _lt('Unit Cost Trend')
    _report_description = _lt('The unit cost of each product, period by period.')
    _report_icon = 'show_chart'
    _report_sequence = 60
    _report_default_preset = 'this_year'
    _report_group_by = ('category', 'product')
    _report_default_group_by = ('product',)
    _report_has_details = True

    @api.model
    def _om_choices(self):
        return [
            {'key': 'measure', 'label': self.env._("Unit Cost"), 'default': 'actual', 'icon': 'show_chart',
             'menu': 'bar', 'choices': [('actual', self.env._("Actual unit cost")),
                                        ('planned', self.env._("Planned unit cost"))]},
            {'key': 'interval', 'label': self.env._("Columns"), 'default': 'month', 'icon': 'calendar_today',
             'menu': 'bar', 'choices': [('month', self.env._("By month")), ('quarter', self.env._("By quarter")),
                                        ('year', self.env._("By year"))]},
        ]

    @api.model
    def _om_clean_options(self, options):
        for interval in list(INTERVALS)[list(INTERVALS).index(options['interval']):]:
            options['interval'] = interval
            if len(self._om_trend_periods(options)) <= MAX_PERIODS:
                break
        return options

    @api.model
    def _om_trend_start(self, day, interval):
        months = INTERVALS[interval]
        return day.replace(month=(day.month - 1) // months * months + 1, day=1)

    @api.model
    def _om_trend_periods(self, options):
        """The first day of each period."""
        start = self._om_trend_start(fields.Date.to_date(options['date_from']), options['interval'])
        end = fields.Date.to_date(options['date_to'])
        periods = []
        while start <= end:
            periods.append(start)
            start += relativedelta(months=INTERVALS[options['interval']])
        return periods

    @api.model
    def _om_period_key(self, start):
        return 'p_%s' % (start.year * 100 + start.month)

    @api.model
    def _om_period_name(self, start, interval):
        if interval == 'year':
            return str(start.year)
        if interval == 'quarter':
            return self.env._("Q%(quarter)s %(year)s", quarter=(start.month + 2) // 3, year=start.year)
        return format_date(self.env, start, date_format='MMM yyyy')

    @api.model
    def _om_get_columns(self, options):
        periods = [{'key': self._om_period_key(start), 'label': self._om_period_name(start, options['interval']),
                    'type': 'monetary'} for start in self._om_trend_periods(options)]
        return [
            {'key': 'produced', 'label': self.env._("Produced"), 'type': 'float', 'aggregate': 'sum',
             'digits': self._om_digits()},
            {'key': 'uom', 'label': self.env._("Unit"), 'type': 'char'},
            {'key': 'average', 'label': self.env._("Average"), 'type': 'monetary', 'optional': False,
             'help': self.env._("The cost of the whole period over the quantity produced.")},
            {'key': 'change', 'label': self.env._("Change"), 'type': 'monetary',
             'help': self.env._("From the first to the last period with production.")},
            {'key': 'change_pct', 'label': self.env._("Change %"), 'type': 'percent'},
            *periods,
        ]

    @api.model
    def _om_get_rows(self, options):
        cost_key = options['measure'] + '_cost'
        return [{
            **self._om_order_dimensions(cost),
            'period': self._om_period_key(self._om_trend_start(cost['day'], options['interval'])),
            'produced': cost['produced'],
            'cost': cost[cost_key],
        } for cost in self._om_orders(options)]

    @api.model
    def _om_unit_costs(self, rows):
        """{period key: unit cost} of the rows of one product, the periods in order."""
        sums = {}
        for row in sorted(rows, key=lambda row: row['day']):
            cell = sums.setdefault(row['period'], [0.0, 0.0])
            cell[0] += row['cost']
            cell[1] += row['produced']
        return {key: cost / quantity for key, (cost, quantity) in sums.items() if quantity}

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        values['average'] = values['change'] = values['change_pct'] = False
        if not self._om_set_unit(node, 'product_id', ('produced',)):
            return
        units = self._om_unit_costs(node['rows'])
        values.update(units)
        if values['produced']:
            values['average'] = sum(row['cost'] for row in node['rows']) / values['produced']
        costs = list(units.values())
        if len(costs) > 1:
            values['change'] = costs[-1] - costs[0]
            values['change_pct'] = self._om_percent(values['change'], costs[0])
            self._om_set_tones(values, ('change', 'change_pct'))

    @api.model
    def _om_total(self, data, options):
        """The unit costs of several products have no total."""
        if len({row['product_id'] for row in data['rows']}) != 1:
            return False
        return super()._om_total(data, options)

    @api.model
    def _om_detail_lines(self, node, options):
        lines = []
        for row in sorted(node['rows'], key=lambda row: (row['day'], row['order_id']), reverse=True):
            detail = {'rows': [row], 'values': {'produced': row['produced']}}
            self._om_finalize_node(detail, options)
            lines.append(self._om_detail(node, row['order_id'], self._om_order_label(row), detail['values'],
                                         ('mrp.production', row['order_id'])))
        return lines

    @api.model
    def _om_product_changes(self, rows):
        """{product id: change in % from its first to its last period}"""
        by_product = {}
        for row in rows:
            by_product.setdefault(row['product_id'], []).append(row)
        changes = {}
        for product_id, product_rows in by_product.items():
            costs = list(self._om_unit_costs(product_rows).values())
            if len(costs) > 1 and abs(costs[0]) >= 0.005:
                changes[product_id] = (costs[-1] - costs[0]) / abs(costs[0]) * 100
        return changes

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        changes = self._om_product_changes(rows)
        up, down = ([p for p, change in changes.items() if change * sign >= 0.05] for sign in (1, -1))
        return [
            {'key': 'products', 'label': self.env._("Products made"), 'type': 'int', 'icon': 'package_2',
             'value': len({row['product_id'] for row in rows})},
            {'key': 'up', 'label': self.env._("Cost went up"), 'type': 'int', 'icon': 'arrow_upward',
             'value': len(up), 'tone': 'danger' if up else 'success', 'filter': 'up'},
            {'key': 'down', 'label': self.env._("Cost went down"), 'type': 'int', 'icon': 'arrow_downward',
             'value': len(down), 'tone': 'success', 'filter': 'down'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        sign = {'up': 1, 'down': -1}.get(kpi)
        if not sign:
            return rows
        changes = self._om_product_changes(rows)
        return [row for row in rows if changes.get(row['product_id'], 0.0) * sign >= 0.05]

    @api.model
    def _om_get_chart(self, data, options):
        """The periods of the only product shown, or the products whose cost went up the most."""
        rows = data['rows']
        if len({row['product_id'] for row in rows}) == 1:
            units = self._om_unit_costs(rows)
            names = {self._om_period_key(start): self._om_period_name(start, options['interval'])
                     for start in self._om_trend_periods(options)}
            return {'type': 'bar', 'title': self.env._("Unit cost by period"), 'value_type': 'monetary',
                    'items': [{'key': key, 'label': names.get(key, ''), 'value': value}
                              for key, value in units.items()]}
        top = sorted(((change, product_id) for product_id, change in self._om_product_changes(rows).items()
                      if change >= 0.05), reverse=True)[:8]
        if not top:
            return None
        names = self._om_names('product', [product_id for _change, product_id in top])
        return {'type': 'bar', 'title': self.env._("Unit costs that went up the most"), 'value_type': 'percent',
                'items': [{'key': str(product_id), 'label': names.get(product_id, ''), 'value': change,
                           'tone': 'danger'} for change, product_id in top]}

from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class OmMrpCostReportScrap(models.AbstractModel):
    _name = 'om.mrp.cost.report.scrap'
    _inherit = 'om.mrp.cost.report'
    _description = 'Manufacturing Scrap Cost'

    _report_name = _lt('Scrap Cost')
    _report_description = _lt('What was scrapped from the orders done, at the value it left the stock with.')
    _report_icon = 'delete'
    _report_sequence = 50
    _report_overview = 4
    _report_rounding = True
    _report_filters = ('component', 'product', 'category', 'order')
    _report_group_by = ('component', 'kind', 'product', 'category', 'order', 'month', 'company')
    _report_default_group_by = ('component',)
    _report_has_details = True
    _report_compare_keys = ('value',)

    @api.model
    def _om_dimensions(self):
        dimensions = super()._om_dimensions()
        dimensions['component'] = {**dimensions['component'], 'label': self.env._("Scrapped Product"),
                                   'icon': 'delete'}
        dimensions['kind'] = {'label': self.env._("Kind"), 'icon': 'sell', 'selection': {
            'component': self.env._("Components"), 'finished': self.env._("Finished products")}}
        return dimensions

    @api.model
    def _om_get_columns(self, options):
        return [
            {'key': 'reason', 'label': self.env._("Reason"), 'type': 'char', 'detail_only': True},
            {'key': 'quantity', 'label': self.env._("Quantity"), 'type': 'float', 'aggregate': 'sum',
             'digits': self._om_digits()},
            {'key': 'uom', 'label': self.env._("Unit"), 'type': 'char'},
            {'key': 'value', 'label': self.env._("Scrap Cost"), 'type': 'monetary', 'aggregate': 'sum',
             'optional': False, 'help': self.env._(
                 "The value Odoo took out of the stock. It is not part of the cost of the product made.")},
            {'key': 'share', 'label': self.env._("% of Scrap"), 'type': 'percent'},
        ]

    @api.model
    def _om_get_rows(self, options):
        chosen = set(options.get('component_ids') or [])
        rows = [{**self._om_order_dimensions(cost), 'component_id': line['component_id'],
                 'kind_id': 'component' if line['is_component'] else 'finished', 'move': line['move_id'],
                 'quantity': line['product_qty'], 'value': line['value'], 'reason': line['reason']}
                for cost in self._om_orders(options) for line in cost['scraps']
                if not chosen or line['component_id'] in chosen]
        total = sum(row['value'] for row in rows)
        return [{**row, 'all': total} for row in rows]

    @api.model
    def _om_finalize_node(self, node, options):
        self._om_set_unit(node, 'component_id', ('quantity',))
        node['values']['share'] = self._om_percent(
            node['values']['value'], node['rows'][0]['all']) if node['rows'] else False

    @api.model
    def _om_detail_lines(self, node, options):
        names = self._om_names('component', list({row['component_id'] for row in node['rows']}))
        lines = []
        for row in sorted(node['rows'], key=lambda row: (row['day'], row['move']), reverse=True):
            detail = {'rows': [row], 'values': {key: row[key] for key in ('quantity', 'value', 'reason')}}
            self._om_finalize_node(detail, options)
            name = self._om_order_label(row)
            if len(names) > 1:
                name = '%s - %s' % (names.get(row['component_id'], ''), name)
            lines.append(self._om_detail(node, row['move'], name, detail['values'],
                                         ('mrp.production', row['order_id'])))
        return lines

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        kpis = [{'key': 'value', 'label': self.env._("Scrap cost"), 'type': 'monetary', 'icon': 'delete',
                 'value': sum(row['value'] for row in rows)}]
        for kind, label in (('component', self.env._("Components")), ('finished', self.env._("Finished products"))):
            kpis.append({'key': kind, 'label': label, 'type': 'monetary', 'filter': kind, 'icon': 'inventory_2',
                         'value': sum(row['value'] for row in rows if row['kind_id'] == kind)})
        kpis.append({'key': 'orders', 'label': self.env._("Orders with scrap"), 'type': 'int', 'icon': 'build',
                     'value': len({row['order_id'] for row in rows})})
        return kpis

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        return [row for row in rows if row['kind_id'] == kpi]

    @api.model
    def _om_get_chart(self, data, options):
        items = self._om_top_items(data['rows'], 'value', 'component_id', limit=8, tone='warning')
        if not items:
            return None
        return {'type': 'bar', 'title': self.env._("Most scrapped, by cost"), 'value_type': 'monetary',
                'items': items}

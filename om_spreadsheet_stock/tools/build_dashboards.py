""" Write the dashboard of om_spreadsheet_stock into data/files.

    python3 om_spreadsheet_stock/tools/build_dashboards.py

The upper cards show the open work as it is now; the lower cards and the charts cover the Period filter. "Today" in
the domains is resolved by the server, in the time zone of the user.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stock_spreadsheet_builder import (  # noqa: E402
    GREY,
    HEADER,
    HEADER_RIGHT,
    INTEGER_FORMAT,
    NOTE,
    PERCENT_FORMAT,
    TEXT,
    Workbook,
    cards,
    dashboard_sheet,
    label,
)

FILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'files')

CARD_WIDTH = 240
GAP = 10
FULL = 4 * CARD_WIDTH + 3 * GAP
HALF = (FULL - GAP) // 2
ROW_HEIGHT = 23
TOP_LOCATIONS = 10

OPEN = [['state', 'in', ['waiting', 'confirmed', 'assigned']]]
TODAY = [['scheduled_date', '>=', 'today'], ['scheduled_date', '<', 'today +1d']]
LATE = ['|', ['scheduled_date', '<', 'today'], ['date_deadline', '<', 'today']]
SHORT = [['move_ids.state', 'in', ['confirmed', 'partially_available']]]
DONE = [['state', '=', 'done']]
COUNTS = [
    ['is_inventory', '=', True], ['state', '=', 'done'],
    '|', ['location_id.usage', '=', 'inventory'], ['location_dest_id.usage', '=', 'inventory'],
]
ON_HAND = [['location_id.usage', '=', 'internal'], ['quantity', '>', 0]]
NEGATIVE = [['location_id.usage', '=', 'internal'], ['quantity', '<', 0]]
EXPIRING = ON_HAND + [['lot_id', '!=', False], ['expiration_date', '!=', False]]

TRANSFERS = 'stock.action_picking_tree_all'
QUANTS = 'stock.dashboard_open_quants'
MOVES = 'stock.stock_move_action'

TRANSFER_COLUMNS = [
    ('name', 'Reference'), ('partner_id', 'Contact'), ('picking_type_id', 'Operation Type'),
    ('scheduled_date', 'Scheduled'), ('date_deadline', 'Deadline'), ('user_id', 'Responsible'), ('state', 'Status'),
]
QUANT_COLUMNS = [
    ('quantity', 'Quantity'), ('product_id', 'Product'), ('location_id', 'Location'), ('lot_id', 'Lot/Serial Number'),
]


def build_warehouse_operations():
    workbook = Workbook('warehouse_operations')
    dashboard = dashboard_sheet(workbook)
    data = workbook.sheet('Data')
    expiry = workbook.sheet('Expiry')
    period = workbook.date_filter('period', 'Period', 'last_30_days')
    warehouse = workbook.relation_filter('warehouse', 'Warehouse', 'stock.warehouse')
    operation = workbook.relation_filter('operation', 'Operation Type', 'stock.picking.type')

    open_matching = {
        warehouse: ('picking_type_id.warehouse_id', 'many2one'),
        operation: ('picking_type_id', 'many2one'),
    }
    done_matching = {period: ('date_done', 'datetime'), **open_matching}
    line_matching = {
        period: ('date', 'datetime'),
        warehouse: ('picking_id.picking_type_id.warehouse_id', 'many2one'),
        operation: ('picking_id.picking_type_id', 'many2one'),
    }
    count_matching = {period: ('date', 'datetime'), warehouse: ('om_count_warehouse_id', 'many2one')}
    quant_matching = {warehouse: ('location_id.warehouse_id', 'many2one')}

    def transfers(name, domain, measures=('__count',), matching=open_matching, **kwargs):
        return workbook.pivot(name, 'stock.picking', domain, measures, field_matching=matching, **kwargs)

    def quants(name, domain, measures, **kwargs):
        return workbook.pivot(name, 'stock.quant', domain, measures, field_matching=quant_matching, **kwargs)

    today = transfers('Transfers of Today', OPEN + TODAY, columns=['picking_type_code'])
    late = transfers('Late Transfers', OPEN + LATE, columns=['picking_type_code'])
    waiting = transfers('Waiting for Stock', OPEN + SHORT, columns=['state'])
    backorders = transfers('Open Backorders', OPEN + [['backorder_id', '!=', False]], columns=['state'])
    done = transfers('Transfers Done', DONE, ['__count', 'om_on_time'], done_matching)
    done_late = transfers('Transfers Done Late', DONE + [['om_on_time', '=', 0]], matching=done_matching)
    split = transfers('Transfers Done With a Backorder', DONE + [['backorder_ids', '!=', False]],
                      matching=done_matching)
    lines = workbook.pivot('Lines Done', 'stock.move', [
        ['state', '=', 'done'], ['is_scrap', '=', False], ['picking_id.state', '=', 'done'],
    ], ['__count'], field_matching=line_matching)
    counts = workbook.pivot('Counts', 'stock.move', COUNTS, ['__count', 'om_count_accuracy'],
                            field_matching=count_matching)
    differences = workbook.pivot('Counts With a Difference', 'stock.move', COUNTS + [['om_count_accuracy', '=', 0]],
                                 ['__count'], field_matching=count_matching)
    negative = quants('Negative Stock', NEGATIVE, ['__count', ('product_id', 'count_distinct')])
    locations = quants(
        'Stock by Location', ON_HAND,
        [('product_id', 'count_distinct', 'Products'), ('quantity', 'sum', 'On Hand'),
         ('reserved_quantity', 'sum', 'Reserved')],
        rows=['location_id'], sorted_column=('product_id:count_distinct', 'desc'))
    expiring = quants('Lots Expiring in 30 Days', EXPIRING + [['expiration_date', '<', 'now +30d']],
                      [('lot_id', 'count_distinct')])
    expired = quants('Expired Lots', EXPIRING + [['expiration_date', '<', 'now']], [('lot_id', 'count_distinct')])

    def value(pivot, measure='__count', *group):
        return 'PIVOT.VALUE(%s,"%s"%s)' % (pivot, measure, ''.join(',"%s"' % part for part in group))

    def kind(pivot, code):
        return value(pivot, '__count', 'picking_type_code', code)

    # the figures of the cards: label, value, baseline. Adding 0 gives a zero where the pivot has no record
    figures = [
        ('receive', 'To Receive Today', kind(today, 'incoming'), kind(late, 'incoming')),
        ('pick', 'To Pick or Move Today', kind(today, 'internal'), kind(late, 'internal')),
        ('ship', 'To Ship Today', kind(today, 'outgoing'), kind(late, 'outgoing')),
        ('late', 'Late Transfers', value(late), kind(late, 'outgoing')),
        ('waiting', 'Waiting for Stock', value(waiting), value(waiting, '__count', 'state', 'assigned')),
        ('backorders', 'Open Backorders', value(backorders), value(backorders, '__count', 'state', 'assigned')),
        ('negative', 'Negative Stock', value(negative), value(negative, 'product_id:count_distinct')),
        ('done', 'Transfers Done', value(done), value(lines)),
        ('on_time', 'Done on Time', value(done, 'om_on_time'), value(done_late)),
        ('split', 'Backorder Rate', value(split), value(split)),
        ('accuracy', 'Count Accuracy', value(counts, 'om_count_accuracy'), value(differences)),
    ]
    rows = {}
    data.set(0, 0, label('Figure'), HEADER)
    data.set(1, 0, label('Value'), HEADER_RIGHT)
    data.set(2, 0, label('Detail'), HEADER_RIGHT)
    for index, (key, title, main, baseline) in enumerate(figures):
        row = rows[key] = 1 + index
        data.set(0, row, label(title), TEXT)
        data.set(1, row, '=%s+0' % main, fmt=INTEGER_FORMAT)
        data.set(2, row, '=%s+0' % baseline, fmt=INTEGER_FORMAT)
    data.set(0, 12, label('Counts'), TEXT)
    data.set(1, 12, '=%s+0' % value(counts), fmt=INTEGER_FORMAT)
    # a rate without anything to rate is a dash, not 0%
    for key, formula, total in (
        ('on_time', '%s/100' % value(done, 'om_on_time'), rows['done'] + 1),
        ('split', '%s/B%s' % (value(split), rows['done'] + 1), rows['done'] + 1),
        ('accuracy', '%s/100' % value(counts, 'om_count_accuracy'), 13),
    ):
        data.set(1, rows[key], '=IF(B%s=0,"-",%s)' % (total, formula), fmt=PERCENT_FORMAT)

    expiry.set(0, 0, label('Lots expiring in 30 days'), TEXT)
    expiring_ref = expiry.set(1, 0, '=%s+0' % value(expiring, 'lot_id:count_distinct'), fmt=INTEGER_FORMAT)
    expiry.set(0, 1, label('Expired lots'), TEXT)
    expired_ref = expiry.set(1, 1, '=%s+0' % value(expired, 'lot_id:count_distinct'), fmt=INTEGER_FORMAT)

    # the locations of the chart
    data.set(4, 0, label('Location'), HEADER)
    data.set(5, 0, label('Products'), HEADER_RIGHT)
    for index in range(1, TOP_LOCATIONS + 1):
        data.set(4, index, '=PIVOT.HEADER(%s,"#location_id",%s)' % (locations, index))
        data.set(5, index, '=PIVOT.VALUE(%s,"product_id:count_distinct","#location_id",%s)' % (locations, index))
    data.col_sizes.update({0: 200, 4: 260})

    def records(name, domain, matching=open_matching, model='stock.picking', columns=None, order=None, action=None):
        default = TRANSFER_COLUMNS if model == 'stock.picking' else QUANT_COLUMNS
        return workbook.odoo_list(
            name, model, domain, columns or default, field_matching=matching,
            order_by=order or [('scheduled_date', True)], action_xmlid=action or TRANSFERS)

    def of_kind(domain, code):
        return domain + [['picking_type_code', '=', code]]

    latest = [('date_done', False)]
    quant_args = {'model': 'stock.quant', 'matching': quant_matching, 'action': QUANTS}
    late_list = records('Late Transfers', OPEN + LATE)
    negative_list = records('Negative Stock', NEGATIVE, order=[('quantity', True)], **quant_args)
    drill_downs = {
        'receive': records('To Receive Today', of_kind(OPEN + TODAY, 'incoming')),
        'pick': records('To Pick or Move Today', of_kind(OPEN + TODAY, 'internal')),
        'ship': records('To Ship Today', of_kind(OPEN + TODAY, 'outgoing')),
        'late': late_list,
        'waiting': records('Waiting for Stock', OPEN + SHORT),
        'backorders': records('Open Backorders', OPEN + [['backorder_id', '!=', False]]),
        'negative': negative_list,
        'expiring': records('Lots Expiring in 30 Days', EXPIRING + [['expiration_date', '<', 'now +30d']],
                            columns=[*QUANT_COLUMNS, ('expiration_date', 'Expiration Date')],
                            order=[('expiration_date', True)], **quant_args),
        'done': records('Transfers Done', DONE, done_matching, order=latest),
        'on_time': records('Transfers Done Late', DONE + [['om_on_time', '=', 0]], done_matching, order=latest),
        'split': records('Transfers Done With a Backorder', DONE + [['backorder_ids', '!=', False]], done_matching,
                         order=latest),
        'accuracy': records('Counts With a Difference', COUNTS + [['om_count_accuracy', '=', 0]], count_matching,
                            model='stock.move', order=[('date', False)], action=MOVES,
                            columns=[('date', 'Date'), ('product_id', 'Product'), ('quantity', 'Quantity')]),
        'locations': records('Stock by Location', ON_HAND, order=[('location_id', True)], **quant_args),
    }

    def card(key, text):
        title = next(title for figure, title, _main, _baseline in figures if figure == key)
        return key, title, data.ref(1, rows[key]), data.ref(2, rows[key]), text, GREY, GREY

    dashboard.set(0, 0, label('Open work, as of now'), NOTE)
    links = cards(dashboard, [
        card('receive', 'late from before'), card('pick', 'late from before'), card('ship', 'late from before'),
        card('late', 'to ship'),
        card('waiting', 'ready in part'), card('backorders', 'ready'), card('negative', 'products'),
        ('expiring', 'Lots Expiring in 30 Days', expiring_ref, expired_ref, 'already expired', GREY, GREY),
    ], CARD_WIDTH, ROW_HEIGHT)
    below = 12 * ROW_HEIGHT
    dashboard.set(0, 11, label('In the period'), NOTE)
    links.update(cards(dashboard, [
        card('done', 'lines'), card('on_time', 'done late'), card('split', 'left a backorder'),
        card('accuracy', 'counts with a difference'),
    ], CARD_WIDTH, below))

    charts = below + 120
    dashboard.odoo_chart(
        'throughput', 'bar', 'Transfers Done by Day', 'stock.picking', '__count',
        ['date_done:day', 'picking_type_code'], DONE, 0, charts, FULL, 320, field_matching=done_matching, action_xmlid=TRANSFERS, stacked=True)
    charts += 330
    dashboard.odoo_chart(
        'people', 'bar', 'Transfers Done by User', 'stock.picking', '__count', ['om_done_by_id'], DONE,
        0, charts, HALF, 320, field_matching=done_matching, action_xmlid=TRANSFERS, legend='none', horizontal=True,
        order='DESC')
    dashboard.odoo_chart(
        'on_time_type', 'bar', 'On Time by Operation Type (%)', 'stock.picking', 'om_on_time',
        ['picking_type_id'], DONE, HALF + GAP, charts, HALF, 320, field_matching=done_matching,
        action_xmlid=TRANSFERS, legend='none', horizontal=True)
    charts += 330
    links['locations'] = dashboard.chart(
        'locations', 'bar', 'Products by Location', data.range(4, 1, 4, TOP_LOCATIONS),
        [(data.range(5, 1, 5, TOP_LOCATIONS), 'Products', None)], 0, charts, HALF, 13 * ROW_HEIGHT, legend='none',
        extra={'horizontal': True})
    for key, figure in links.items():
        workbook.link_list(figure, drill_downs[key])

    # the tables, under and next to the charts. They are not shown on a phone, where the cards open the same records
    top = -(-charts // ROW_HEIGHT)

    def table(col, row, title, formula):
        dashboard.set(col, row, label(title), HEADER)
        for other in range(col + 1, 7):
            dashboard.set(other, row, None, HEADER)
        dashboard.set(col, row + 1, formula)

    table(3, top, 'Stock by Location', '=PIVOT(%s,%s,FALSE)' % (locations, TOP_LOCATIONS))
    table(0, top + 14, 'Most Overdue Transfers', '=ODOO.LIST(%s,10)' % late_list)
    table(0, top + 27, 'Negative Stock', '=ODOO.LIST(%s,10)' % negative_list)
    dashboard.col_sizes.update({0: 115, 1: 165, 2: 215, 3: 155, 4: 150, 5: 110, 6: 80})
    dashboard.row_number = top + 40
    dashboard.col_number = 7
    return workbook


def split_expiry(full):
    """ The expiring lots need a field of another module, which the dashboard cannot name without it: they go to a
    file of their own, added to the dashboard when the lots have expiration dates.
    :return: the dashboard, the part for the expiring lots """
    def names_the_field(source):
        return 'expiration_date' in json.dumps(source)

    first = full['sheets'][0]
    figures = [figure for figure in first['figures'] if 'Expiry!' in json.dumps(figure['data'])]
    figure_ids = {figure['id'] for figure in figures}
    expiry = {
        'sheets': [sheet for sheet in full['sheets'] if sheet['name'] == 'Expiry'],
        'figures': figures,
        'pivots': {key: pivot for key, pivot in full['pivots'].items() if names_the_field(pivot)},
        'lists': {key: source for key, source in full['lists'].items() if names_the_field(source)},
        'odooLinkReferences': {key: link for key, link in full['odooLinkReferences'].items() if key in figure_ids},
    }
    first['figures'] = [figure for figure in first['figures'] if figure['id'] not in figure_ids]
    full['sheets'] = [sheet for sheet in full['sheets'] if sheet['name'] != 'Expiry']
    for key in ('pivots', 'lists', 'odooLinkReferences'):
        full[key] = {source_id: source for source_id, source in full[key].items() if source_id not in expiry[key]}
    return full, expiry


def build_files():
    dashboard, expiry = split_expiry(build_warehouse_operations().to_json())
    return {
        'warehouse_operations_dashboard.json': dashboard,
        'expiring_lots.json': expiry,
    }


def main():
    os.makedirs(FILES, exist_ok=True)
    for file_name, content in build_files().items():
        with open(os.path.join(FILES, file_name), 'w', encoding='utf-8') as file:
            json.dump(content, file, indent=4, ensure_ascii=False)
            file.write('\n')
        print('written', file_name)


if __name__ == '__main__':
    main()

"""Excel working paper of a UAE VAT 201 return. Pure Python on the dict of om.l10n.ae.vat.return._om_export_data().

No upload file format of the VAT 201 return on EmaraTax was found (NOT CONFIRMED): the boxes are typed on the
portal, this workbook is the working paper behind them (boxes, transactions per box, adjustments, checks).
"""
import io

import xlsxwriter


def build_xlsx(data):
    labels = data['labels']
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    bold = workbook.add_format({'bold': True})
    title = workbook.add_format({'bold': True, 'font_size': 14})
    header = workbook.add_format({'bold': True, 'bg_color': '#EDE7F1', 'border': 1})
    money = workbook.add_format({'num_format': '#,##0.00'})
    money_bold = workbook.add_format({'num_format': '#,##0.00', 'bold': True})
    date = workbook.add_format({'num_format': 'dd/mm/yyyy'})

    sheet = workbook.add_worksheet(labels['sheet_return'][:31])
    sheet.set_column(0, 0, 8)
    sheet.set_column(1, 1, 70)
    sheet.set_column(2, 4, 18)
    sheet.write(0, 0, data['title'], title)
    info = [
        (labels['company'], data['company']),
        (labels['trn'], data['trn']),
        (labels['period'], '%s - %s' % (data['date_from'].strftime('%d/%m/%Y'), data['date_to'].strftime('%d/%m/%Y'))),
        (labels['due'], data['due_date'].strftime('%d/%m/%Y')),
        (labels['status'], data['state']),
        (labels['reference'], data['fta_reference']),
    ]
    row = 2
    for name, value in info:
        sheet.write(row, 0, name, bold)
        sheet.write(row, 1, value)
        row += 1
    row += 1
    for col, name in enumerate((labels['box'], labels['description'], labels['base'] + ' (%s)' % data['currency'],
                                labels['vat'] + ' (%s)' % data['currency'], labels['adjustment'])):
        sheet.write(row, col, name, header)
    for box in data['boxes']:
        row += 1
        sheet.write(row, 0, box['box'], bold if box['section'] else None)
        sheet.write(row, 1, box['name'], bold if box['section'] else None)
        for col, key in ((2, 'base'), (3, 'vat'), (4, 'adjustment')):
            if box[key] is not None:
                sheet.write_number(row, col, box[key], money_bold if box['box'] in ('8', '11', '14') else money)
    row += 2
    for name, value in ((labels['refund'], data['refund_request']), (labels['pms'], data['profit_margin_scheme'])):
        sheet.write(row, 1, name, bold)
        sheet.write(row, 2, labels['yes'] if value else labels['no'])
        row += 1

    sheet = workbook.add_worksheet(labels['sheet_details'][:31])
    columns = ('box', 'date', 'move', 'ref', 'partner', 'trn', 'label', 'account', 'base', 'vat')
    widths = (6, 12, 20, 18, 30, 18, 40, 10, 16, 16)
    for col, (key, width) in enumerate(zip(columns, widths)):
        sheet.set_column(col, col, width)
        sheet.write(0, col, labels[key], header)
    for row, item in enumerate(data['details'], start=1):
        for col, key in enumerate(columns):
            if key == 'date':
                sheet.write_datetime(row, col, item[key], date)
            elif key in ('base', 'vat'):
                sheet.write_number(row, col, item[key], money)
            else:
                sheet.write(row, col, item[key])
    sheet.autofilter(0, 0, max(len(data['details']), 1), len(columns) - 1)

    sheet = workbook.add_worksheet(labels['sheet_adjustments'][:31])
    columns = ('box', 'date', 'label', 'reason', 'value')
    for col, (key, width) in enumerate(zip(columns, (6, 12, 50, 40, 16))):
        sheet.set_column(col, col, width)
        sheet.write(0, col, labels[key], header)
    for row, item in enumerate(data['adjustments'], start=1):
        sheet.write(row, 0, item['box'])
        sheet.write_datetime(row, 1, item['date'], date)
        sheet.write(row, 2, item['name'])
        sheet.write(row, 3, item['reason'])
        sheet.write_number(row, 4, item['value'], money)

    sheet = workbook.add_worksheet(labels['sheet_checks'][:31])
    sheet.set_column(0, 0, 14)
    sheet.set_column(1, 1, 110)
    sheet.write(0, 0, labels['severity'], header)
    sheet.write(0, 1, labels['check'], header)
    for row, check in enumerate(data['checks'], start=1):
        sheet.write(row, 0, check['severity'])
        sheet.write(row, 1, check['name'])

    workbook.close()
    return output.getvalue()

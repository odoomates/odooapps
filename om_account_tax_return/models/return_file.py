"""The Excel working paper of a tax return, built from ``om.tax.return.mixin._om_export_data()``: the boxes, the
journal items of each box, the adjustments and the checks."""
import io

import xlsxwriter


def build_xlsx(data):
    labels = data['labels']
    columns = data['columns']
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    bold = workbook.add_format({'bold': True})
    title = workbook.add_format({'bold': True, 'font_size': 14})
    header = workbook.add_format({'bold': True, 'bg_color': '#EDE7F1', 'border': 1})
    section = workbook.add_format({'bold': True, 'bg_color': '#F6F3F8'})
    money = workbook.add_format({'num_format': '#,##0.00'})
    date = workbook.add_format({'num_format': 'dd/mm/yyyy'})

    def day(value):
        return value.strftime('%d/%m/%Y') if value else ''

    sheet = workbook.add_worksheet(labels['sheet_return'][:31])
    sheet.set_column(0, 0, 10)
    sheet.set_column(1, 1, 70)
    sheet.set_column(2, 2 + len(columns), 18)
    sheet.write(0, 0, data['title'], title)
    row = 2
    for name, value in ((labels['company'], data['company']), (labels['vat'], data['vat']),
                        (labels['period'], '%s - %s' % (day(data['date_from']), day(data['date_to']))),
                        (labels['due'], day(data['date_due'])), (labels['status'], data['state']),
                        (labels['reference'], data['reference'])):
        sheet.write(row, 0, name, bold)
        sheet.write(row, 1, value)
        row += 1
    row += 1
    heads = [labels['box'], labels['description']] + [labels['columns'][column] for column in columns] + [
        labels['edited'], labels['note']]
    sheet.write_row(row, 0, heads, header)
    for box in data['boxes']:
        row += 1
        if box['section']:
            sheet.write(row, 0, box['box'], section)
            sheet.write(row, 1, '  ' * box['level'] + box['name'], section)
            continue
        sheet.write(row, 0, box['box'])
        sheet.write(row, 1, '  ' * box['level'] + box['name'])
        for index, column in enumerate(columns, start=2):
            if box[column] is not None:
                sheet.write_number(row, index, box[column], money)
        sheet.write(row, 2 + len(columns), labels['yes'] if box['manual'] else '')
        sheet.write(row, 3 + len(columns), box['note'])

    sheet = workbook.add_worksheet(labels['sheet_details'][:31])
    heads = [labels['box'], labels['column'], labels['date'], labels['move'], labels['ref'], labels['partner'],
             labels['vat'], labels['label'], labels['account'], labels['value']]
    sheet.write_row(0, 0, heads, header)
    sheet.set_column(0, 1, 12)
    sheet.set_column(2, 2, 12)
    sheet.set_column(3, 8, 22)
    sheet.set_column(9, 9, 16)
    for row, detail in enumerate(data['details'], start=1):
        sheet.write(row, 0, detail['box'])
        sheet.write(row, 1, labels['columns'].get(detail['column'], detail['column']))
        if detail['date']:
            sheet.write_datetime(row, 2, detail['date'], date)
        for index, key in enumerate(('move', 'ref', 'partner', 'vat', 'label', 'account'), start=3):
            sheet.write(row, index, detail[key])
        sheet.write_number(row, 9, detail['value'], money)

    sheet = workbook.add_worksheet(labels['sheet_adjustments'][:31])
    heads = [labels['box'], labels['reason']] + [labels['columns'][column] for column in columns] + [labels['note']]
    sheet.write_row(0, 0, heads, header)
    sheet.set_column(0, 0, 12)
    sheet.set_column(1, 1, 40)
    sheet.set_column(2, 2 + len(columns), 18)
    for row, adjustment in enumerate(data['adjustments'], start=1):
        sheet.write(row, 0, adjustment['box'])
        sheet.write(row, 1, adjustment['reason'])
        for index, column in enumerate(columns, start=2):
            sheet.write_number(row, index, adjustment[column], money)
        sheet.write(row, 2 + len(columns), adjustment['note'])

    sheet = workbook.add_worksheet(labels['sheet_checks'][:31])
    sheet.write_row(0, 0, [labels['severity'], labels['check'], labels['reviewed']], header)
    sheet.set_column(0, 0, 14)
    sheet.set_column(1, 1, 100)
    for row, check in enumerate(data['checks'], start=1):
        sheet.write(row, 0, check['severity'])
        sheet.write(row, 1, check['message'])
        sheet.write(row, 2, labels['yes'] if check['reviewed'] else '')
    workbook.close()
    return output.getvalue()

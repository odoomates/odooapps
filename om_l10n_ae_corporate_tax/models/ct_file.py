"""The Excel working paper of the UAE corporate tax return, built from plain data (no database)."""
import io

import xlsxwriter


def build_xlsx(data):
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    title = workbook.add_format({'bold': True, 'font_size': 13})
    head = workbook.add_format({'bold': True, 'bg_color': '#E8DFEC', 'border': 1})
    money = workbook.add_format({'num_format': '#,##0.00'})
    sheet = workbook.add_worksheet('Corporate Tax Return')
    sheet.set_column(0, 0, 60)
    sheet.set_column(1, 1, 22)
    sheet.write(0, 0, data['name'], title)
    row = 2
    for label, value in (('Taxable person', data['company']), ('TRN', data['trn']), ('Tax period', data['period']),
                         ('Due date', data['due_date']), ('Currency', data['currency'])):
        sheet.write(row, 0, label)
        sheet.write(row, 1, value)
        row += 1
    for caption, rows in data['sections']:
        row += 1
        sheet.write_row(row, 0, [caption, ''], head)
        row += 1
        for label, value in rows:
            sheet.write(row, 0, label)
            if isinstance(value, float):
                sheet.write_number(row, 1, value, money)
            else:
                sheet.write(row, 1, value)
            row += 1
    if data['notes']:
        row += 1
        sheet.write_row(row, 0, ['Checks', ''], head)
        for note in data['notes']:
            row += 1
            sheet.write(row, 0, note)
    related = workbook.add_worksheet('Related Parties')
    related.set_column(0, 0, 40)
    related.set_column(1, 2, 22)
    related.set_column(3, 4, 18)
    related.write_row(0, 0, ['Partner', 'Kind', 'Relationship', 'Income', 'Expenses'], head)
    for index, (partner, kind, relationship, income, expense) in enumerate(data['related'], start=1):
        related.write_row(index, 0, [partner, kind, relationship])
        related.write_number(index, 3, income, money)
        related.write_number(index, 4, expense, money)
    workbook.close()
    return output.getvalue()

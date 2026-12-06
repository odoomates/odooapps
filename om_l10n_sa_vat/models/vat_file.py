"""The sales and purchase listing of the Saudi VAT audit, in Excel (the working papers of the return are those of
the tax return frame). Pure Python on dicts built by the models. The ZATCA portal takes the boxes by manual entry:
no upload file layout is published (not confirmed), so these files are working papers, not a filing format."""
import datetime
import io

import xlsxwriter


def amount(value):
    return round(value or 0.0, 2)


def _formats(workbook):
    return {
        'title': workbook.add_format({'bold': True, 'font_size': 13}),
        'head': workbook.add_format({'bold': True, 'bg_color': '#E8DFEC', 'border': 1, 'text_wrap': True}),
        'money': workbook.add_format({'num_format': '#,##0.00'}),
        'bold_money': workbook.add_format({'num_format': '#,##0.00', 'bold': True}),
        'bold': workbook.add_format({'bold': True}),
        'date': workbook.add_format({'num_format': 'yyyy-mm-dd'}),
    }


def build_audit_xlsx(data):
    """Sales and purchase registers: one row per document with the VAT number of the partner, the amount without
    VAT, the VAT and the total, in SAR."""
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    fmt = _formats(workbook)
    headers = ['Date', 'Number', 'Type', 'Partner', 'VAT Number', 'Country', 'Reference', 'Invoice Type',
               'Untaxed (SAR)', 'VAT (SAR)', 'Total (SAR)', 'Currency', 'Original Document']
    for title, rows in (('Sales', data['sales']), ('Purchases', data['purchases'])):
        sheet = workbook.add_worksheet(title)
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 20)
        sheet.set_column(2, 2, 14)
        sheet.set_column(3, 3, 34)
        sheet.set_column(4, 7, 18)
        sheet.set_column(8, 10, 16)
        sheet.set_column(11, 12, 18)
        sheet.write(0, 0, '%s register - %s (%s) - %s to %s' % (
            title, data['company'], data['vat'], data['date_from'], data['date_to']), fmt['title'])
        sheet.write_row(2, 0, headers, fmt['head'])
        row = 3
        for line in rows:
            sheet.write_datetime(row, 0, _as_datetime(line['date']), fmt['date'])
            sheet.write_row(row, 1, [line['number'], line['type'], line['partner'], line['partner_vat'],
                                     line['country'], line['ref'], line['invoice_type']])
            sheet.write_number(row, 8, amount(line['untaxed']), fmt['money'])
            sheet.write_number(row, 9, amount(line['tax']), fmt['money'])
            sheet.write_number(row, 10, amount(line['total']), fmt['money'])
            sheet.write(row, 11, line['currency'])
            sheet.write(row, 12, line['origin'])
            row += 1
        sheet.write(row, 7, 'Total', fmt['bold'])
        for col, key in ((8, 'untaxed'), (9, 'tax'), (10, 'total')):
            sheet.write_number(row, col, amount(sum(line[key] for line in rows)), fmt['bold_money'])
    workbook.close()
    return output.getvalue()


def _as_datetime(value):
    return datetime.datetime.combine(value, datetime.time())

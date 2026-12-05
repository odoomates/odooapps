"""Excel working papers of the Saudi VAT return: the return in the order of the ZATCA form (Amount, Adjustment,
VAT Amount) and one sheet of journal items per box, plus the sales and purchase listing for a VAT audit. Pure
Python on dicts built by the models. The ZATCA portal takes the boxes by manual entry: no upload file layout is
published (not confirmed), so these files are working papers, not a filing format."""
import datetime
import io

import xlsxwriter

COLUMNS = {'amount': 'Amount', 'adjustment': 'Adjustment', 'vat': 'VAT Amount', 'vat_adjustment': 'VAT Adjustment'}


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


def build_xlsx(data):
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    fmt = _formats(workbook)
    sheet = workbook.add_worksheet('VAT Return')
    sheet.set_column(0, 0, 8)
    sheet.set_column(1, 1, 70)
    sheet.set_column(2, 4, 18)
    sheet.write(0, 0, '%s - %s' % (data['name'], data['company']), fmt['title'])
    sheet.write(1, 0, 'VAT number: %s' % data['vat'])
    sheet.write(2, 0, 'Period: %s - %s' % (data['date_from'], data['date_to']))
    row = 4
    sheet.write_row(row, 0, ['Box', 'Description', 'Amount (SAR)', 'Adjustment (SAR)', 'VAT Amount (SAR)'],
                    fmt['head'])
    row += 1
    for box in data['boxes']:
        total = box['kind'] in ('total_sale', 'total_purchase') or box['code'] in ('13', '16')
        money = fmt['bold_money'] if total else fmt['money']
        sheet.write(row, 0, box['code'], fmt['bold'] if total else None)
        sheet.write(row, 1, box['name'], fmt['bold'] if total else None)
        if box['kind'] != 'vat':
            sheet.write_number(row, 2, amount(box['amount']), money)
            sheet.write_number(row, 3, amount(box['adjustment']), money)
        sheet.write_number(row, 4, amount(box['vat']), money)
        row += 1
    if data['adjustments']:
        row += 1
        sheet.write(row, 0, 'Adjustments', fmt['title'])
        row += 1
        sheet.write_row(row, 0, ['Box', 'Reason', 'Adjustment', 'VAT Amount', 'Note'], fmt['head'])
        row += 1
        for line in data['adjustments']:
            sheet.write(row, 0, line['box'])
            sheet.write(row, 1, line['reason'])
            sheet.write_number(row, 2, amount(line['amount']), fmt['money'])
            sheet.write_number(row, 3, amount(line['vat']), fmt['money'])
            sheet.write(row, 4, line['note'])
            row += 1
    if data['corrections']:
        row += 1
        sheet.write(row, 0, 'Corrections of earlier periods (box 14)', fmt['title'])
        row += 1
        sheet.write_row(row, 0, ['Box', 'Period', 'VAT Difference', 'Note'], fmt['head'])
        row += 1
        for line in data['corrections']:
            sheet.write(row, 0, line['box'])
            sheet.write(row, 1, str(line['period']))
            sheet.write_number(row, 2, amount(line['vat']), fmt['money'])
            sheet.write(row, 3, line['note'])
            row += 1

    for box, rows in data['items'].items():
        if not rows:
            continue
        items = workbook.add_worksheet('Box %s' % box)
        items.set_column(0, 0, 12)
        items.set_column(1, 1, 18)
        items.set_column(2, 2, 34)
        items.set_column(3, 3, 18)
        items.set_column(4, 4, 40)
        items.set_column(5, 7, 16)
        items.write(0, 0, 'Box %s' % box, fmt['title'])
        items.write_row(2, 0, ['Date', 'Document', 'Partner', 'VAT Number', 'Label', 'Account', 'Column',
                               'Value (SAR)'], fmt['head'])
        line_row = 3
        for line in rows:
            items.write_datetime(line_row, 0, _as_datetime(line['date']), fmt['date'])
            items.write(line_row, 1, line['move'])
            items.write(line_row, 2, line['partner'])
            items.write(line_row, 3, line['vat'])
            items.write(line_row, 4, line['label'])
            items.write(line_row, 5, line['account'])
            items.write(line_row, 6, COLUMNS[line['column']])
            items.write_number(line_row, 7, amount(line['value']), fmt['money'])
            line_row += 1
        items.write(line_row, 6, 'Total', fmt['bold'])
        items.write_number(line_row, 7, amount(sum(line['value'] for line in rows)), fmt['bold_money'])
    workbook.close()
    return output.getvalue()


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

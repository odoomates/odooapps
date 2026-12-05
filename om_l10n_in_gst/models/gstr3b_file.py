"""GSTR-3B files: the JSON of the GST offline tool / portal and an Excel workbook. Pure Python on the dict of
om.l10n.in.gstr3b._om_file_data(). Layout from the public GSTR-3B JSON of the GST system (sup_details, eco_dtls,
inter_sup, itc_elg, inward_sup); points not confirmed against a published sample are listed in the README."""
import io

import xlsxwriter

ITC_AVAILABLE = (('4A1', 'IMPG'), ('4A2', 'IMPS'), ('4A3', 'ISRC'), ('4A4', 'ISD'), ('4A5', 'OTH'))
ITC_REVERSED = (('4B1', 'RUL'), ('4B2', 'OTH'))
ITC_OTHER = (('4D1', 'RUL'), ('4D2', 'OTH'))
CATEGORY_KEYS = (('unreg', 'unreg_details'), ('comp', 'comp_details'), ('uin', 'uin_details'))


def amount(value):
    return round(value or 0.0, 2)


def _heads(values, keys=('iamt', 'camt', 'samt', 'csamt')):
    mapping = {'txval': 'taxable_value', 'iamt': 'igst', 'camt': 'cgst', 'samt': 'sgst', 'csamt': 'cess'}
    return {key: amount(values.get(mapping[key])) for key in keys}


def build_json(data):
    lines = data['lines']
    all_keys = ('txval', 'iamt', 'camt', 'samt', 'csamt')
    result = {
        'gstin': data['gstin'],
        'ret_period': data['ret_period'],
        'sup_details': {
            'osup_det': _heads(lines['3.1a'], all_keys),
            'osup_zero': _heads(lines['3.1b'], ('txval', 'iamt', 'csamt')),
            'osup_nil_exmp': _heads(lines['3.1c'], ('txval',)),
            'isup_rev': _heads(lines['3.1d'], all_keys),
            'osup_nongst': _heads(lines['3.1e'], ('txval',)),
        },
        'eco_dtls': {
            'eco_sup': _heads(lines['3.1.1i'], all_keys),
            'eco_reg_sup': _heads(lines['3.1.1ii'], ('txval',)),
        },
        'inter_sup': {key: [{'pos': row['pos'], 'txval': amount(row['taxable_value']), 'iamt': amount(row['igst'])}
                            for row in data['interstate'] if row['category'] == category]
                      for category, key in CATEGORY_KEYS},
        'itc_elg': {
            'itc_avl': [{'ty': ty, **_heads(lines[code])} for code, ty in ITC_AVAILABLE],
            'itc_rev': [{'ty': ty, **_heads(lines[code])} for code, ty in ITC_REVERSED],
            'itc_net': _heads(data['itc_net']),
            'itc_inelg': [{'ty': ty, **_heads(lines[code])} for code, ty in ITC_OTHER],
        },
        'inward_sup': {
            'isup_details': [
                {'ty': 'GST', 'inter': amount(lines['5gst']['inter']), 'intra': amount(lines['5gst']['intra'])},
                {'ty': 'NONGST', 'inter': amount(lines['5ngst']['inter']), 'intra': amount(lines['5ngst']['intra'])},
            ],
        },
    }
    return result


def build_xlsx(data):
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    bold = workbook.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1})
    title = workbook.add_format({'bold': True, 'font_size': 12})
    money = workbook.add_format({'num_format': '#,##0.00'})
    sheet = workbook.add_worksheet('GSTR-3B')
    sheet.set_column(0, 0, 70)
    sheet.set_column(1, 6, 16)
    sheet.write(0, 0, 'GSTR-3B %s - %s' % (data['gstin'], data['ret_period']), title)
    row = 2
    lines, labels = data['lines'], data['labels']

    def table(caption, codes, columns, headers):
        nonlocal row
        sheet.write(row, 0, caption, title)
        row += 1
        sheet.write_row(row, 0, ['Nature'] + headers, bold)
        row += 1
        for code in codes:
            sheet.write(row, 0, labels[code])
            sheet.write_row(row, 1, [amount(lines[code][name]) for name in columns], money)
            row += 1
        row += 1

    all_columns = ['taxable_value', 'igst', 'cgst', 'sgst', 'cess']
    all_headers = ['Taxable Value', 'Integrated Tax', 'Central Tax', 'State/UT Tax', 'Cess']
    table('3.1 Outward supplies and inward supplies liable to reverse charge',
          ['3.1a', '3.1b', '3.1c', '3.1d', '3.1e'], all_columns, all_headers)
    table('3.1.1 Supplies notified under section 9(5)', ['3.1.1i', '3.1.1ii'], all_columns, all_headers)
    sheet.write(row, 0, '3.2 Inter-state supplies to unregistered persons, composition taxable persons and UIN '
                        'holders', title)
    row += 1
    sheet.write_row(row, 0, ['Supplies to / Place of Supply', 'Taxable Value', 'Integrated Tax'], bold)
    row += 1
    for line in data['interstate']:
        sheet.write(row, 0, '%s: %s-%s' % (line['category'], line['pos'], line['pos_name']))
        sheet.write_row(row, 1, [amount(line['taxable_value']), amount(line['igst'])], money)
        row += 1
    row += 1
    table('4 Eligible ITC', ['4A1', '4A2', '4A3', '4A4', '4A5', '4B1', '4B2'], all_columns[1:], all_headers[1:])
    sheet.write(row - 1, 0, '(C) Net ITC available (A) - (B)')
    sheet.write_row(row - 1, 1, [amount(data['itc_net'][name]) for name in all_columns[1:]], money)
    row += 1
    table('4 (D) Other details', ['4D1', '4D2'], all_columns[1:], all_headers[1:])
    table('5 Values of exempt, nil rated and non-GST inward supplies', ['5gst', '5ngst'], ['inter', 'intra'],
          ['Inter-State', 'Intra-State'])
    sheet.write(row, 0, '6.1 Payment of tax (estimate)', title)
    row += 1
    sheet.write_row(row, 0, ['Tax', 'Payable', 'ITC Integrated', 'ITC Central', 'ITC State/UT', 'ITC Cess', 'Cash',
                             'Reverse charge (cash)'], bold)
    row += 1
    names = {'igst': 'Integrated Tax', 'cgst': 'Central Tax', 'sgst': 'State/UT Tax', 'cess': 'Cess'}
    for head, values in data['payment'].items():
        sheet.write(row, 0, names[head])
        sheet.write_row(row, 1, [amount(values[key]) for key in (
            'payable', 'itc_igst', 'itc_cgst', 'itc_sgst', 'itc_cess', 'cash', 'rcm_cash')], money)
        row += 1
    workbook.close()
    return output.getvalue()

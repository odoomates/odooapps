"""GSTR-1 files: the JSON of the GST offline tool / portal upload and the Excel workbook of the offline tool
template. Pure Python on plain dicts (one per return line, see om.l10n.in.gstr1.line._om_file_values).

Layout from the public GSTR-1 JSON of the GST system (keys b2b, b2cl, b2cs, cdnr, cdnur, exp, at, txpd, nil, hsn,
doc_issue) and the sheets of the offline tool Excel template. Points not confirmed against a published sample are
listed in the README (section "File format")."""
import io
from collections import defaultdict

import xlsxwriter

# value of the "version" key written by the offline tool; editable in the system parameter
# om_l10n_in_gstr1.json_version
DEFAULT_VERSION = 'GST3.2.3'
DOC_NATURE_LABELS = {
    '1': 'Invoices for outward supply',
    '2': 'Invoices for inward supply from unregistered person',
    '3': 'Revised Invoice',
    '4': 'Debit Note',
    '5': 'Credit Note',
    '6': 'Receipt voucher',
    '7': 'Payment Voucher',
    '8': 'Refund voucher',
    '9': 'Delivery Challan for job work',
    '10': 'Delivery Challan for supply on approval',
    '11': 'Delivery Challan in case of liquid gas',
    '12': 'Delivery Challan in cases other than by way of supply',
}
B2B_TYPE_LABELS = {'R': 'Regular B2B', 'SEWP': 'SEZ supplies with payment', 'SEWOP': 'SEZ supplies without payment',
                   'DE': 'Deemed Exp'}
NIL_LABELS = {
    'INTRB2B': 'Inter-State supplies to registered persons',
    'INTRAB2B': 'Intra-State supplies to registered persons',
    'INTRB2C': 'Inter-State supplies to unregistered persons',
    'INTRAB2C': 'Intra-State supplies to unregistered persons',
}


def amount(value):
    return round(value or 0.0, 2)


def number(value):
    """18.0 -> 18, 0.25 -> 0.25 (rates)."""
    value = round(value or 0.0, 3)
    return int(value) if value == int(value) else value


def json_date(value):
    return value.strftime('%d-%m-%Y') if value else ''


def excel_date(value):
    return value.strftime('%d-%b-%Y') if value else ''


def _taxes(line, heads=('iamt', 'camt', 'samt', 'csamt')):
    values = {'iamt': amount(line['igst']), 'camt': amount(line['cgst']), 'samt': amount(line['sgst']),
              'csamt': amount(line['cess'])}
    return {key: values[key] for key in heads}


def _item_details(line, heads=('iamt', 'camt', 'samt', 'csamt')):
    return {'rt': number(line['rate']), 'txval': amount(line['taxable_value']), **_taxes(line, heads)}


def _items(lines, heads=('iamt', 'camt', 'samt', 'csamt')):
    return [{'num': index, 'itm_det': _item_details(line, heads)}
            for index, line in enumerate(sorted(lines, key=lambda l: l['rate']), start=1)]


def _documents(lines):
    """{document number: [lines]} in the order of the lines."""
    documents = defaultdict(list)
    for line in lines:
        documents[line['doc_number']].append(line)
    return documents


def _section(lines, section):
    return [line for line in lines if line['section'] == section]


def _b2b(lines):
    by_gstin = defaultdict(list)
    for line in _section(lines, 'b2b'):
        by_gstin[line['gstin']].append(line)
    result = []
    for ctin, ctin_lines in by_gstin.items():
        invoices = []
        for number_, doc_lines in _documents(ctin_lines).items():
            first = doc_lines[0]
            invoice = {
                'inum': number_, 'idt': json_date(first['doc_date']), 'val': amount(first['doc_value']),
                'pos': first['pos'], 'rchrg': 'Y' if first['reverse_charge'] else 'N',
                'inv_typ': first['doc_type'] or 'R',
            }
            if first['ecommerce_gstin']:
                invoice['etin'] = first['ecommerce_gstin']
            invoice['itms'] = _items(doc_lines)
            invoices.append(invoice)
        result.append({'ctin': ctin, 'inv': invoices})
    return result


def _b2cl(lines):
    by_pos = defaultdict(list)
    for line in _section(lines, 'b2cl'):
        by_pos[line['pos']].append(line)
    result = []
    for pos, pos_lines in by_pos.items():
        invoices = []
        for number_, doc_lines in _documents(pos_lines).items():
            first = doc_lines[0]
            invoice = {'inum': number_, 'idt': json_date(first['doc_date']), 'val': amount(first['doc_value'])}
            if first['ecommerce_gstin']:
                invoice['etin'] = first['ecommerce_gstin']
            invoice['itms'] = _items(doc_lines, ('iamt', 'csamt'))
            invoices.append(invoice)
        result.append({'pos': pos, 'inv': invoices})
    return result


def _b2cs(lines):
    result = []
    for line in _section(lines, 'b2cs'):
        intra = line['supply_type'] == 'intra'
        row = {
            'sply_ty': 'INTRA' if intra else 'INTER',
            'pos': line['pos'],
            'typ': 'E' if line['ecommerce_gstin'] else 'OE',
            'rt': number(line['rate']),
            'txval': amount(line['taxable_value']),
            **_taxes(line, ('camt', 'samt', 'csamt') if intra else ('iamt', 'csamt')),
        }
        if line['ecommerce_gstin']:
            row['etin'] = line['ecommerce_gstin']
        result.append(row)
    return result


def _cdnr(lines):
    by_gstin = defaultdict(list)
    for line in _section(lines, 'cdnr'):
        by_gstin[line['gstin']].append(line)
    result = []
    for ctin, ctin_lines in by_gstin.items():
        notes = []
        for number_, doc_lines in _documents(ctin_lines).items():
            first = doc_lines[0]
            notes.append({
                'ntty': first['note_type'] or 'C', 'nt_num': number_, 'nt_dt': json_date(first['doc_date']),
                'val': amount(first['doc_value']), 'pos': first['pos'],
                'rchrg': 'Y' if first['reverse_charge'] else 'N', 'inv_typ': first['doc_type'] or 'R',
                'itms': _items(doc_lines),
            })
        result.append({'ctin': ctin, 'nt': notes})
    return result


def _cdnur(lines):
    result = []
    for number_, doc_lines in _documents(_section(lines, 'cdnur')).items():
        first = doc_lines[0]
        note = {
            'typ': first['doc_type'] or 'B2CL', 'ntty': first['note_type'] or 'C', 'nt_num': number_,
            'nt_dt': json_date(first['doc_date']), 'val': amount(first['doc_value']),
        }
        if first['doc_type'] == 'B2CL':
            note['pos'] = first['pos']
        note['itms'] = _items(doc_lines, ('iamt', 'csamt'))
        result.append(note)
    return result


def _exp(lines):
    by_type = defaultdict(list)
    for line in _section(lines, 'exp'):
        by_type[line['doc_type'] or 'WPAY'].append(line)
    result = []
    for exp_type in ('WPAY', 'WOPAY'):
        if not by_type.get(exp_type):
            continue
        invoices = []
        for number_, doc_lines in _documents(by_type[exp_type]).items():
            first = doc_lines[0]
            invoice = {'inum': number_, 'idt': json_date(first['doc_date']), 'val': amount(first['doc_value'])}
            if first['port_code']:
                invoice['sbpcode'] = first['port_code']
            if first['shipping_bill_number']:
                invoice['sbnum'] = first['shipping_bill_number']
            if first['shipping_bill_date']:
                invoice['sbdt'] = json_date(first['shipping_bill_date'])
            invoice['itms'] = [{'txval': amount(line['taxable_value']), 'rt': number(line['rate']),
                                'iamt': amount(line['igst']), 'csamt': amount(line['cess'])}
                               for line in sorted(doc_lines, key=lambda l: l['rate'])]
            invoices.append(invoice)
        result.append({'exp_typ': exp_type, 'inv': invoices})
    return result


def _advances(lines, section):
    groups = defaultdict(list)
    for line in _section(lines, section):
        groups[line['pos'], line['supply_type']].append(line)
    result = []
    for (pos, supply_type), group in groups.items():
        intra = supply_type == 'intra'
        heads = ('camt', 'samt', 'csamt') if intra else ('iamt', 'csamt')
        result.append({
            'pos': pos, 'sply_ty': 'INTRA' if intra else 'INTER',
            'itms': [{'rt': number(line['rate']), 'ad_amt': amount(line['taxable_value']), **_taxes(line, heads)}
                     for line in group],
        })
    return result


def _nil(lines):
    rows = [{'sply_ty': line['nil_supply_type'], 'nil_amt': amount(line['nil_amount']),
             'expt_amt': amount(line['exempt_amount']), 'ngsup_amt': amount(line['non_gst_amount'])}
            for line in _section(lines, 'nil')]
    return {'inv': rows} if rows else None


def _hsn_rows(lines, section):
    rows = []
    for index, line in enumerate(_section(lines, section), start=1):
        rows.append({
            'num': index, 'hsn_sc': line['hsn_code'] or '', 'desc': (line['description'] or '')[:30],
            'uqc': line['uqc'] or 'OTH',
            'qty': round(line['quantity'] or 0.0, 2), 'rt': number(line['rate']),
            'txval': amount(line['taxable_value']), **_taxes(line),
        })
    return rows


def _doc_issue(lines):
    by_nature = defaultdict(list)
    for line in _section(lines, 'doc'):
        by_nature[line['doc_nature']].append(line)
    details = []
    for nature in sorted(by_nature, key=int):
        details.append({
            'doc_num': int(nature),
            'doc_typ': DOC_NATURE_LABELS.get(nature, ''),
            'docs': [{'num': index, 'from': line['serial_from'], 'to': line['serial_to'],
                      'totnum': line['total_count'], 'cancel': line['cancelled_count'],
                      'net_issue': line['total_count'] - line['cancelled_count']}
                     for index, line in enumerate(by_nature[nature], start=1)],
        })
    return {'doc_det': details} if details else None


def build_json(header, lines):
    """The GSTR-1 JSON as a dict: header {gstin, fp, version} and the return lines."""
    data = {'gstin': header['gstin'], 'fp': header['fp'], 'version': header['version'], 'hash': 'hash'}
    sections = {
        'b2b': _b2b(lines), 'b2cl': _b2cl(lines), 'b2cs': _b2cs(lines), 'cdnr': _cdnr(lines),
        'cdnur': _cdnur(lines), 'exp': _exp(lines), 'at': _advances(lines, 'at'),
        'txpd': _advances(lines, 'atadj'), 'nil': _nil(lines),
    }
    hsn_b2b, hsn_b2c = _hsn_rows(lines, 'hsn_b2b'), _hsn_rows(lines, 'hsn_b2c')
    if hsn_b2b or hsn_b2c:
        sections['hsn'] = {key: rows for key, rows in (('hsn_b2b', hsn_b2b), ('hsn_b2c', hsn_b2c)) if rows}
    sections['doc_issue'] = _doc_issue(lines)
    data.update({key: value for key, value in sections.items() if value})
    return data


# ----------------------------------------------------------------------
# Excel (sheets and columns of the offline tool template)
# ----------------------------------------------------------------------

def _pos_label(line):
    return '%s-%s' % (line['pos'], line['pos_name']) if line['pos'] else ''


def _excel_sheets(lines):
    """[(sheet name, headers, rows)]."""
    sheets = []

    rows = [[line['gstin'], line['partner_name'], line['doc_number'], excel_date(line['doc_date']),
             amount(line['doc_value']), _pos_label(line), 'Y' if line['reverse_charge'] else 'N', '',
             B2B_TYPE_LABELS.get(line['doc_type'] or 'R'), line['ecommerce_gstin'] or '', number(line['rate']),
             amount(line['taxable_value']), amount(line['cess'])] for line in _section(lines, 'b2b')]
    sheets.append(('b2b,sez,de', ['GSTIN/UIN of Recipient', 'Receiver Name', 'Invoice Number', 'Invoice date',
                                  'Invoice Value', 'Place Of Supply', 'Reverse Charge', 'Applicable % of Tax Rate',
                                  'Invoice Type', 'E-Commerce GSTIN', 'Rate', 'Taxable Value', 'Cess Amount'], rows))

    rows = [[line['doc_number'], excel_date(line['doc_date']), amount(line['doc_value']), _pos_label(line), '',
             number(line['rate']), amount(line['taxable_value']), amount(line['cess']),
             line['ecommerce_gstin'] or ''] for line in _section(lines, 'b2cl')]
    sheets.append(('b2cl', ['Invoice Number', 'Invoice date', 'Invoice Value', 'Place Of Supply',
                            'Applicable % of Tax Rate', 'Rate', 'Taxable Value', 'Cess Amount', 'E-Commerce GSTIN'],
                   rows))

    rows = [['E' if line['ecommerce_gstin'] else 'OE', _pos_label(line), '', number(line['rate']),
             amount(line['taxable_value']), amount(line['cess']), line['ecommerce_gstin'] or '']
            for line in _section(lines, 'b2cs')]
    sheets.append(('b2cs', ['Type', 'Place Of Supply', 'Applicable % of Tax Rate', 'Rate', 'Taxable Value',
                            'Cess Amount', 'E-Commerce GSTIN'], rows))

    rows = [[line['gstin'], line['partner_name'], line['doc_number'], excel_date(line['doc_date']),
             line['note_type'] or 'C', _pos_label(line), 'Y' if line['reverse_charge'] else 'N',
             B2B_TYPE_LABELS.get(line['doc_type'] or 'R'), amount(line['doc_value']), '', number(line['rate']),
             amount(line['taxable_value']), amount(line['cess'])] for line in _section(lines, 'cdnr')]
    sheets.append(('cdnr', ['GSTIN/UIN of Recipient', 'Receiver Name', 'Note Number', 'Note Date', 'Note Type',
                            'Place Of Supply', 'Reverse Charge', 'Note Supply Type', 'Note Value',
                            'Applicable % of Tax Rate', 'Rate', 'Taxable Value', 'Cess Amount'], rows))

    rows = [[line['doc_type'] or 'B2CL', line['doc_number'], excel_date(line['doc_date']), line['note_type'] or 'C',
             _pos_label(line) if line['doc_type'] == 'B2CL' else '', amount(line['doc_value']), '',
             number(line['rate']), amount(line['taxable_value']), amount(line['cess'])]
            for line in _section(lines, 'cdnur')]
    sheets.append(('cdnur', ['UR Type', 'Note Number', 'Note Date', 'Note Type', 'Place Of Supply', 'Note Value',
                             'Applicable % of Tax Rate', 'Rate', 'Taxable Value', 'Cess Amount'], rows))

    rows = [[line['doc_type'] or 'WPAY', line['doc_number'], excel_date(line['doc_date']), amount(line['doc_value']),
             line['port_code'] or '', line['shipping_bill_number'] or '', excel_date(line['shipping_bill_date']),
             number(line['rate']), amount(line['taxable_value']), amount(line['cess'])]
            for line in _section(lines, 'exp')]
    sheets.append(('exp', ['Export Type', 'Invoice Number', 'Invoice date', 'Invoice Value', 'Port Code',
                           'Shipping Bill Number', 'Shipping Bill Date', 'Rate', 'Taxable Value', 'Cess Amount'],
                   rows))

    for section, sheet, label in (('at', 'at', 'Gross Advance Received'), ('atadj', 'atadj', 'Gross Advance Adjusted')):
        rows = [[_pos_label(line), '', number(line['rate']), amount(line['taxable_value']), amount(line['cess'])]
                for line in _section(lines, section)]
        sheets.append((sheet, ['Place Of Supply', 'Applicable % of Tax Rate', 'Rate', label, 'Cess Amount'], rows))

    by_type = {line['nil_supply_type']: line for line in _section(lines, 'nil')}
    rows = []
    for key, label in NIL_LABELS.items():
        line = by_type.get(key)
        rows.append([label, amount(line['nil_amount']) if line else 0.0, amount(line['exempt_amount']) if line else 0.0,
                     amount(line['non_gst_amount']) if line else 0.0])
    sheets.append(('exemp', ['Description', 'Nil Rated Supplies', 'Exempted(other than nil rated/non GST supply)',
                             'Non-GST Supplies'], rows))

    for section, sheet in (('hsn_b2b', 'hsn(b2b)'), ('hsn_b2c', 'hsn(b2c)')):
        rows = [[line['hsn_code'] or '', line['description'] or '', line['uqc_name'],
                 round(line['quantity'] or 0.0, 2),
                 amount(line['taxable_value'] + line['igst'] + line['cgst'] + line['sgst'] + line['cess']),
                 amount(line['taxable_value']), amount(line['igst']), amount(line['cgst']), amount(line['sgst']),
                 amount(line['cess']), number(line['rate'])] for line in _section(lines, section)]
        sheets.append((sheet, ['HSN', 'Description', 'UQC', 'Total Quantity', 'Total Value', 'Taxable Value',
                               'Integrated Tax Amount', 'Central Tax Amount', 'State/UT Tax Amount', 'Cess Amount',
                               'Rate'], rows))

    rows = [[DOC_NATURE_LABELS.get(line['doc_nature'], ''), line['serial_from'], line['serial_to'],
             line['total_count'], line['cancelled_count']] for line in _section(lines, 'doc')]
    sheets.append(('docs', ['Nature of Document', 'Sr. No. From', 'Sr. No. To', 'Total Number', 'Cancelled'], rows))
    return sheets


def build_xlsx(header, lines):
    """The workbook as bytes: one sheet per table of the offline tool template, and a summary of the tax amounts."""
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    bold = workbook.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1})
    money = workbook.add_format({'num_format': '0.00'})
    summary = workbook.add_worksheet('summary')
    summary.write_row(0, 0, ['GSTIN', header['gstin']], bold)
    summary.write_row(1, 0, ['Return period', header['fp']])
    summary.write_row(3, 0, ['Section', 'Records', 'Taxable Value', 'Integrated Tax', 'Central Tax',
                             'State/UT Tax', 'Cess'], bold)
    row_index = 4
    for section in ('b2b', 'b2cl', 'b2cs', 'cdnr', 'cdnur', 'exp', 'at', 'atadj'):
        section_lines = _section(lines, section)
        if not section_lines:
            continue
        signs = [-1 if line['section'] in ('cdnr', 'cdnur') and line['note_type'] == 'C' else 1
                 for line in section_lines]
        totals = [amount(sum(sign * line[name] for sign, line in zip(signs, section_lines)))
                  for name in ('taxable_value', 'igst', 'cgst', 'sgst', 'cess')]
        summary.write(row_index, 0, section)
        summary.write(row_index, 1, len(section_lines))
        summary.write_row(row_index, 2, totals, money)
        row_index += 1
    summary.set_column(0, 6, 16)
    for name, headers, rows in _excel_sheets(lines):
        sheet = workbook.add_worksheet(name)
        sheet.write_row(0, 0, headers, bold)
        for index, row in enumerate(rows, start=1):
            sheet.write_row(index, 0, row)
        sheet.set_column(0, len(headers) - 1, 18)
    workbook.close()
    return output.getvalue()

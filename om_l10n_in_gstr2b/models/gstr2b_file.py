"""Reading of the GSTR-2B statement downloaded from the GST portal (JSON and Excel), and the IMS files.

Pure Python, no ORM: every function takes and returns plain values, so the layouts can be tested alone.

JSON layout: the public GSTR-2B JSON of the GST portal ("data" > "docdata" > section > supplier > documents).
Keys taken from the GSTR-2B JSON as published by GSTN; the keys marked UNCONFIRMED below could not be checked
against a public sample and are read when present only.
"""
import datetime
import difflib
import io
import json
import re

SECTIONS = ('b2b', 'b2ba', 'cdnr', 'cdnra', 'isd', 'isda', 'impg', 'impgsez')
# sections in which the recipient can act in the Invoice Management System (IMS)
IMS_SECTIONS = ('b2b', 'b2ba', 'cdnr', 'cdnra')
AMOUNT_KEYS = ('invoice_value', 'taxable_value', 'igst', 'cgst', 'sgst', 'cess')
TAX_KEYS = ('igst', 'cgst', 'sgst', 'cess')
GSTIN_RE = re.compile(r'^[0-9]{2}[0-9A-Z]{10}[0-9A-Z]{3}$')
# IMS action codes (UNCONFIRMED against the GSTN IMS specification: A accept, R reject, P pending, N no action)
IMS_CODES = {'accepted': 'A', 'rejected': 'R', 'pending': 'P', 'no_action': 'N'}


class Gstr2bFileError(ValueError):
    """The file cannot be read as a GSTR-2B statement."""


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------

def normalize_gstin(value):
    return re.sub(r'[^0-9A-Z]', '', str(value or '').upper())


def normalize_number(value):
    """Document number as compared between the books and the portal: upper case, leading zeros of every group of
    digits dropped, separators and spaces removed ('INV/2026/0042' and 'inv-2026-42' give 'INV202642')."""
    text = str(value or '').upper()
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    text = re.sub(r'\d+', lambda m: str(int(m.group())), text)
    return re.sub(r'[^0-9A-Z]', '', text)


def digits_only(value):
    """Digits of a number without leading zeros ('INV/26-27/0042' gives '262742')."""
    return re.sub(r'\D', '', str(value or '')).lstrip('0')


def number_similarity(first, second):
    """Similarity (0 to 1) of two document numbers."""
    a, b = normalize_number(first), normalize_number(second)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    # the same prefix and serial, a year or a branch code added or dropped ('INV42' and 'INV-42/26-27')
    groups_a = [str(int(g)) for g in re.findall(r'\d+', str(first))]
    groups_b = [str(int(g)) for g in re.findall(r'\d+', str(second))]
    letters_a, letters_b = re.sub(r'[^A-Z]', '', a), re.sub(r'[^A-Z]', '', b)
    if letters_a == letters_b and groups_a and groups_b and (groups_a[-1] in groups_b or groups_b[-1] in groups_a):
        ratio = max(ratio, 0.8)
    return ratio


def to_float(value):
    if value in (None, ''):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r'[^0-9.\-]', '', str(value))
    try:
        return float(text) if text not in ('', '-', '.') else 0.0
    except ValueError:
        return 0.0


def to_date(value):
    """Dates of the portal: 'dd-mm-yyyy' (JSON), 'dd/mm/yyyy' or a date cell (Excel)."""
    if not value:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    for fmt in ('%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d-%b-%Y', '%d-%b-%y', '%d.%m.%Y'):
        try:
            return datetime.datetime.strptime(text[:11].strip(), fmt).date()
        except ValueError:
            continue
    return None


def to_flag(value, default=False):
    """'Y'/'N', 'Yes'/'No' of the portal."""
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().upper() in ('Y', 'YES', 'TRUE', '1')


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _document(section, **values):
    doc = {
        'section': section, 'doc_type': 'invoice', 'supplier_gstin': '', 'supplier_name': '', 'number': '',
        'date': None, 'original_number': '', 'original_date': None, 'pos': '', 'reverse_charge': False,
        'itc_available': True, 'itc_reason': '', 'supplier_period': '', 'supplier_filing_date': None, 'irn': '',
        'irn_date': None, 'source': '', 'invoice_type': '', 'rate_percent': 0.0, 'port_code': '', 'amended': False,
    }
    doc.update({key: 0.0 for key in AMOUNT_KEYS})
    doc.update({key: value for key, value in values.items() if key in doc})
    if not any(doc[key] for key in AMOUNT_KEYS[1:]) and values.get('items'):
        # totals of the document are given per rate only
        for key, item_key in (('taxable_value', 'txval'), ('igst', 'igst'), ('cgst', 'cgst'), ('sgst', 'sgst'),
                              ('cess', 'cess')):
            doc[key] = sum(to_float(item.get(item_key)) for item in values['items'])
    for key in AMOUNT_KEYS:
        doc[key] = round(to_float(doc[key]), 2)
    doc['supplier_gstin'] = normalize_gstin(doc['supplier_gstin'])
    return doc


# ----------------------------------------------------------------------
# JSON
# ----------------------------------------------------------------------

def _common(doc):
    return {
        'number': _text(doc.get('inum') or doc.get('ntnum') or doc.get('docnum') or doc.get('boenum')),
        'date': to_date(doc.get('dt') or doc.get('docdt') or doc.get('boedt')),
        'invoice_value': doc.get('val'),
        'taxable_value': doc.get('txval'),
        'igst': doc.get('igst'), 'cgst': doc.get('cgst'), 'sgst': doc.get('sgst'), 'cess': doc.get('cess'),
        'pos': _text(doc.get('pos')),
        'reverse_charge': to_flag(doc.get('rev')),
        'itc_available': to_flag(doc.get('itcavl'), default=True),
        'itc_reason': _text(doc.get('rsn')),
        'rate_percent': to_float(doc.get('diffprcnt')),
        'source': _text(doc.get('srctyp')),
        'irn': _text(doc.get('irn')),
        'irn_date': to_date(doc.get('irngendate')),
        'items': doc.get('items') or [],
    }


def _supplier(entry):
    return {
        'supplier_gstin': entry.get('ctin'),
        'supplier_name': _text(entry.get('trdnm')),
        'supplier_period': _text(entry.get('supprd')),
        'supplier_filing_date': to_date(entry.get('supfildt')),
    }


def _note_type(code):
    return 'debit' if _text(code).upper().startswith('D') else 'credit'


def parse_json(raw):
    """Return {'gstin', 'period', 'generated', 'documents': [dict]} from the bytes of a GSTR-2B JSON file."""
    try:
        payload = json.loads(raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw)
    except (UnicodeDecodeError, ValueError) as error:
        raise Gstr2bFileError("not a JSON file (%s)" % error) from error
    if not isinstance(payload, dict):
        raise Gstr2bFileError("not a GSTR-2B JSON file")
    root = payload.get('data') if isinstance(payload.get('data'), dict) else payload
    docdata = root.get('docdata') if isinstance(root.get('docdata'), dict) else root
    if not any(isinstance(docdata.get(section), list) for section in SECTIONS):
        raise Gstr2bFileError("no GSTR-2B section (b2b, cdnr, isd, impg...) in the file")
    documents = []
    for section in ('b2b', 'b2ba'):
        for entry in docdata.get(section) or []:
            for doc in entry.get('inv') or []:
                values = {**_supplier(entry), **_common(doc), 'invoice_type': _text(doc.get('typ') or doc.get('invtyp'))}
                if section == 'b2ba':
                    values.update(original_number=_text(doc.get('oinum')), original_date=to_date(doc.get('oidt')),
                                  amended=True)
                documents.append(_document(section, **values))
    for section in ('cdnr', 'cdnra'):
        for entry in docdata.get(section) or []:
            for doc in entry.get('nt') or []:
                values = {**_supplier(entry), **_common(doc), 'doc_type': _note_type(doc.get('typ')),
                          'invoice_type': _text(doc.get('suptyp'))}
                if section == 'cdnra':
                    values.update(original_number=_text(doc.get('ontnum')), original_date=to_date(doc.get('ontdt')),
                                  amended=True)
                documents.append(_document(section, **values))
    for section in ('isd', 'isda'):
        for entry in docdata.get(section) or []:
            for doc in entry.get('doclist') or []:
                values = {**_supplier(entry), **_common(doc),
                          'doc_type': 'credit' if _text(doc.get('doctyp')).upper().startswith('C') else 'invoice',
                          'itc_available': to_flag(doc.get('itcelg'), default=True)}
                if section == 'isda':
                    # UNCONFIRMED keys of the amended ISD documents
                    values.update(original_number=_text(doc.get('odocnum') or doc.get('oinvnum')),
                                  original_date=to_date(doc.get('odocdt') or doc.get('oinvdt')), amended=True)
                else:
                    values.update(original_number=_text(doc.get('oinvnum')), original_date=to_date(doc.get('oinvdt')))
                documents.append(_document(section, **values))
    for doc in docdata.get('impg') or []:
        values = {**_common(doc), 'doc_type': 'boe', 'port_code': _text(doc.get('portcd')),
                  'amended': to_flag(doc.get('isamd')), 'itc_available': True}
        documents.append(_document('impg', **values))
    for entry in docdata.get('impgsez') or []:
        for doc in entry.get('boe') or []:
            values = {**_supplier(entry), **_common(doc), 'doc_type': 'boe', 'port_code': _text(doc.get('portcd')),
                      'amended': to_flag(doc.get('isamd')), 'itc_available': True}
            documents.append(_document('impgsez', **values))
    return {
        'gstin': normalize_gstin(root.get('gstin')),
        'period': _text(root.get('rtnprd')),
        'generated': to_date(root.get('gendt')),
        'documents': documents,
    }


# ----------------------------------------------------------------------
# Excel
# ----------------------------------------------------------------------

SHEETS = {
    'B2B': 'b2b', 'B2BA': 'b2ba', 'B2BCDNR': 'cdnr', 'B2BCDNRA': 'cdnra', 'CDNR': 'cdnr', 'CDNRA': 'cdnra',
    'ISD': 'isd', 'ISDA': 'isda', 'IMPG': 'impg', 'IMPGSEZ': 'impgsez',
}


def _has(*words):
    return lambda label: all(word in label for word in words)


def _is_date_column(label):
    return 'date' in label and not any(word in label for word in ('filing', 'irn', 'reference', 'original'))


# (field, test on the lower-case header): the first free field whose test matches takes the column
COLUMNS = [
    ('original_date', lambda label: 'original' in label and 'date' in label),
    ('original_number', lambda label: 'original' in label and ('number' in label or ' no' in label)),
    ('_original_type', lambda label: 'original' in label and 'type' in label),
    ('supplier_gstin', _has('gstin')),
    ('supplier_name', lambda label: 'trade' in label or 'legal name' in label or 'name of' in label),
    ('supplier_filing_date', _has('filing')),
    ('supplier_period', lambda label: 'period' in label),
    ('irn_date', lambda label: re.search(r'\birn\b', label) and 'date' in label),
    ('irn', lambda label: re.search(r'\birn\b', label)),
    ('_reference_date', _has('reference', 'date')),
    ('port_code', _has('port code')),
    ('itc_available', lambda label: 'availab' in label or 'eligib' in label),
    ('itc_reason', _has('reason')),
    ('rate_percent', lambda label: '%' in label or 'percent' in label),
    ('reverse_charge', _has('reverse')),
    ('pos', _has('place of supply')),
    ('taxable_value', _has('taxable')),
    ('igst', _has('integrated')),
    ('cgst', _has('central')),
    ('sgst', lambda label: 'state' in label and 'tax' in label),
    ('cess', _has('cess')),
    ('amended', _has('amend')),
    ('source', _has('source')),
    ('_type', _has('type')),
    ('date', _is_date_column),
    ('invoice_value', _has('value')),
    ('number', lambda label: 'number' in label or label.endswith(' no') or label.endswith(' no.')),
]


def _header_labels(rows):
    """Labels of the columns from the two header rows of a sheet of the portal (a merged parent header such as
    'Invoice details' or 'Tax Amount' over its sub-headers)."""
    width = max(len(row) for row in rows)
    labels = []
    parent = ''
    for col in range(width):
        top = _text(rows[0][col]) if col < len(rows[0]) else ''
        sub = _text(rows[1][col]) if len(rows) > 1 and col < len(rows[1]) else ''
        if top:
            parent = top
        elif not sub:
            parent = ''
        label = ' '.join(part for part in ((parent if sub else top), sub) if part)
        labels.append(re.sub(r'\s+', ' ', label.replace('₹', '')).strip().lower())
    return labels


def _is_sub_header(row):
    """A second header row: text only, no amount, date or GSTIN."""
    cells = [cell for cell in row if cell not in (None, '')]
    return bool(cells) and not any(
        isinstance(cell, (int, float, datetime.date)) or GSTIN_RE.match(normalize_gstin(cell)) or to_date(cell)
        for cell in cells)


def _column_fields(labels):
    taken, fields_by_col = set(), {}
    for col, label in enumerate(labels):
        if not label:
            continue
        for field, test in COLUMNS:
            if field not in taken and test(label):
                taken.add(field)
                fields_by_col[col] = field
                break
    return fields_by_col


def _excel_doc_type(section, raw_type):
    text = raw_type.upper()
    if section in ('cdnr', 'cdnra'):
        return 'debit' if text.startswith('D') else 'credit'
    if section in ('isd', 'isda'):
        return 'credit' if 'CREDIT' in text or text == 'C' else 'invoice'
    if section in ('impg', 'impgsez'):
        return 'boe'
    return 'invoice'


def parse_excel(raw):
    """Return the same structure as parse_json from the Excel GSTR-2B of the portal (one sheet per section)."""
    try:
        import openpyxl  # noqa: PLC0415 - only needed for Excel files
        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as error:  # noqa: BLE001 - any reading error means "not an Excel file"
        raise Gstr2bFileError("not an Excel file (%s)" % error) from error
    documents, gstin, period = [], '', ''
    found = False
    for sheet in book.worksheets:
        rows = [list(row) for row in sheet.iter_rows(values_only=True)]
        if not gstin:
            gstin, period = _excel_taxpayer(rows) or (gstin, period)
        section = SHEETS.get(re.sub(r'[^A-Z0-9]', '', sheet.title.upper()))
        if not section:
            continue
        header_index = next((i for i, row in enumerate(rows[:15]) if any(
            'gstin' in _text(cell).lower() or 'bill of entry' in _text(cell).lower()
            or 'reference date' in _text(cell).lower() for cell in row)), None)
        if header_index is None:
            continue
        found = True
        header = rows[header_index:header_index + 2]
        if len(header) < 2 or not _is_sub_header(header[1]):
            header = header[:1]
        fields_by_col = _column_fields(_header_labels(header))
        start = header_index + len(header)
        for row in rows[start:]:
            values = {}
            for col, field in fields_by_col.items():
                values[field] = row[col] if col < len(row) else None
            if not _text(values.get('number')):
                continue
            raw_type = _text(values.pop('_type', ''))
            values.pop('_original_type', None)
            values.pop('_reference_date', None)
            for key in ('date', 'original_date', 'supplier_filing_date', 'irn_date'):
                values[key] = to_date(values.get(key))
            for key in ('reverse_charge', 'amended'):
                values[key] = to_flag(values.get(key))
            values['itc_available'] = to_flag(values.get('itc_available'), default=True)
            for key in ('number', 'original_number', 'supplier_name', 'supplier_period', 'pos', 'itc_reason',
                        'irn', 'source', 'port_code'):
                values[key] = _text(values.get(key))
            values['pos'] = values['pos'][:2] if values['pos'][:2].isdigit() else values['pos']
            values['rate_percent'] = to_float(values.get('rate_percent'))
            values['doc_type'] = _excel_doc_type(section, raw_type)
            values['invoice_type'] = raw_type if section in ('b2b', 'b2ba') else ''
            if section in ('b2ba', 'cdnra', 'isda'):
                values['amended'] = True
            documents.append(_document(section, **values))
    if not found:
        raise Gstr2bFileError("no GSTR-2B sheet (B2B, B2B-CDNR, ISD, IMPG...) in the workbook")
    return {'gstin': gstin, 'period': period, 'generated': None, 'documents': documents}


def _excel_taxpayer(rows):
    """GSTIN and period printed above the tables ('GSTIN' / 'Tax period' and the value next to it)."""
    gstin = period = ''
    for row in rows[:12]:
        cells = [_text(cell) for cell in row]
        for i, cell in enumerate(cells):
            low = cell.lower()
            following = next((c for c in cells[i + 1:] if c), '')
            if 'gstin' in low and 'supplier' not in low and GSTIN_RE.match(normalize_gstin(following)):
                gstin = normalize_gstin(following)
            elif low.startswith('tax period') or low == 'return period':
                period = following
    return (gstin, period) if gstin else None


def parse(raw, filename=''):
    """Read a GSTR-2B file: JSON or Excel, by its content."""
    if not raw:
        raise Gstr2bFileError("the file is empty")
    if raw[:2] == b'PK' or (filename or '').lower().endswith(('.xlsx', '.xlsm')):
        return parse_excel(raw)
    return parse_json(raw)


def period_code(month, year):
    """Return period of the portal: MMYYYY."""
    return '%02d%04d' % (int(month), int(year))


# ----------------------------------------------------------------------
# IMS export
# ----------------------------------------------------------------------

IMS_COLUMNS = [
    ('section', 'Section'), ('supplier_gstin', 'GSTIN of Supplier'), ('supplier_name', 'Trade/Legal Name'),
    ('doc_type', 'Document Type'), ('number', 'Document Number'), ('date', 'Document Date'),
    ('invoice_value', 'Document Value'), ('pos', 'Place of Supply'), ('taxable_value', 'Taxable Value'),
    ('igst', 'Integrated Tax'), ('cgst', 'Central Tax'), ('sgst', 'State/UT Tax'), ('cess', 'Cess'),
    ('supplier_period', 'Supplier Period'), ('action', 'IMS Action'), ('action_code', 'Action Code'),
]


def ims_json(gstin, period, documents):
    """IMS actions in a JSON payload (layout UNCONFIRMED: modelled on the IMS save request of GSTN, keys rtin,
    reqtyp, invdata > b2b/b2ba/cdn/cdna with stin, inum/nt_num, idt/nt_dt, action)."""
    data = {}
    for doc in documents:
        date = doc['date'].strftime('%d-%m-%Y') if doc['date'] else ''
        row = {'stin': doc['supplier_gstin'], 'rtnprd': doc['supplier_period'], 'val': doc['invoice_value'],
               'pos': doc['pos'], 'txval': doc['taxable_value'], 'iamt': doc['igst'], 'camt': doc['cgst'],
               'samt': doc['sgst'], 'cess': doc['cess'], 'action': IMS_CODES[doc['action']]}
        if doc['section'] in ('cdnr', 'cdnra'):
            key = 'cdn' if doc['section'] == 'cdnr' else 'cdna'
            row.update({'ntty': 'D' if doc['doc_type'] == 'debit' else 'C', 'nt_num': doc['number'], 'nt_dt': date})
        else:
            key = doc['section']
            row.update({'inum': doc['number'], 'idt': date, 'inv_typ': doc.get('invoice_type') or 'R'})
        if doc.get('original_number'):
            row['oinum'] = doc['original_number']
            row['oidt'] = doc['original_date'].strftime('%d-%m-%Y') if doc.get('original_date') else ''
        data.setdefault(key, []).append(row)
    payload = {'rtin': gstin, 'rtnprd': period, 'reqtyp': 'SAVE', 'invdata': data}
    return json.dumps(payload, indent=1, sort_keys=True).encode('utf-8')


def ims_xlsx(documents, labels):
    """IMS actions in an Excel sheet, one row per document; labels = translated column titles."""
    import xlsxwriter  # noqa: PLC0415

    out = io.BytesIO()
    book = xlsxwriter.Workbook(out, {'in_memory': True})
    sheet = book.add_worksheet('IMS')
    bold = book.add_format({'bold': True, 'bg_color': '#E9E3EE', 'border': 1})
    money = book.add_format({'num_format': '#,##0.00'})
    date_format = book.add_format({'num_format': 'dd-mm-yyyy'})
    for col, (key, _title) in enumerate(IMS_COLUMNS):
        sheet.write(0, col, labels.get(key, _title), bold)
        sheet.set_column(col, col, 16 if key not in ('supplier_name',) else 30)
    for row, doc in enumerate(documents, start=1):
        for col, (key, _title) in enumerate(IMS_COLUMNS):
            value = doc.get(key)
            if key == 'action_code':
                sheet.write(row, col, IMS_CODES[doc['action']])
            elif key == 'action':
                sheet.write(row, col, doc.get('action_label') or doc['action'])
            elif key == 'section':
                sheet.write(row, col, (value or '').upper())
            elif key == 'date':
                if value:
                    sheet.write_datetime(row, col, datetime.datetime.combine(value, datetime.time()), date_format)
            elif key in AMOUNT_KEYS:
                sheet.write_number(row, col, value or 0.0, money)
            else:
                sheet.write(row, col, value or '')
    book.close()
    return out.getvalue()

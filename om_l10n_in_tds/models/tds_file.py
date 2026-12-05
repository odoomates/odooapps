""" Quarterly e-TDS / e-TCS statement text file, '^' delimited, as described by the file formats published by
Protean (TIN-NSDL) for the File Validation Utility:

- up to FY 2025-26: Form 26Q (version 7.8), 27Q (7.5), 27EQ (6.9);
- from tax year 2026-27: Form No. 140 (26Q), 144 (27Q) and 143 (27EQ) (version 1.1 / 1.2).

Only the fields the deductor fills are written; fields marked "Not applicable" stay empty. The file has to pass
the FVU (with the challan .csi file) before it is filed.
"""
import re
import unicodedata

# number of fields per record: (file header, batch header, challan, deductee)
RECORD_SIZES = {'old': (18, 72, 41, 54), 'new': (18, 72, 30, 45)}
FILE_TYPES = {'26Q': 'NS1', '27Q': 'NS1', '27EQ': 'TC1', '140': 'NS1', '144': 'NS1', '143': 'TC1'}
NEW_FORMS = {'26Q': '140', '27Q': '144', '27EQ': '143'}

# Annexure 1 of the file formats: state codes (not the GST state codes)
STATE_CODES = {
    'AN': '01', 'AP': '02', 'AR': '03', 'AS': '04', 'BR': '05', 'CH': '06', 'DN': '07', 'DD': '07', 'DL': '09',
    'GA': '10', 'GJ': '11', 'HR': '12', 'HP': '13', 'JK': '14', 'KA': '15', 'KL': '16', 'LD': '17', 'MP': '18',
    'MH': '19', 'MN': '20', 'ML': '21', 'MZ': '22', 'NL': '23', 'OD': '24', 'OR': '24', 'PY': '25', 'PB': '26',
    'RJ': '27', 'SK': '28', 'TN': '29', 'TR': '30', 'UP': '31', 'WB': '32', 'CG': '33', 'CT': '33', 'UK': '34',
    'UT': '34', 'JH': '35', 'TS': '36', 'TG': '36', 'LA': '37',
}
# Deductee / collectee code by the 4th character of the PAN (27Q Annexure 11, 27EQ Annexure 8; the new forms use
# the same order without the leading zero)
PAN_TYPE_CODES = {'c': 1, 'p': 2, 'h': 3, 'a': 4, 'f': 7, 'b': 8, 'j': 9, 'g': 10, 't': 10, 'l': 10, 'k': 10}
PAN_RE = re.compile(r'^[A-Z]{5}[0-9]{4}[A-Z]$')


def clean(value, size=None):
    """ ASCII text without the delimiter, cut to the field size. """
    if value in (None, False):
        return ''
    text = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode()
    text = ' '.join(text.replace('^', ' ').split())
    return text[:size] if size else text


def amount(value):
    return '%.2f' % round(value or 0.0, 2)


def whole(value):
    """ Amount fields without paise ("1000.00"). """
    return '%d.00' % round(value or 0.0)


def rate(value):
    return '%.4f' % (value or 0.0)


def day(value):
    return value.strftime('%d%m%Y') if value else ''


def digits(value, size=None):
    text = re.sub(r'\D', '', str(value or ''))
    return text[-size:] if size and len(text) > size else text


def record(size, values):
    fields = [''] * size
    for number, value in values.items():
        fields[number - 1] = '' if value is None else str(value)
    return '^'.join(fields)


def deductee_code(pan_type, padded):
    code = PAN_TYPE_CODES.get((pan_type or '').lower(), 10)
    return ('%02d' % code) if padded else str(code)


def build(statement):
    """ Text of the statement.

    :param statement: dict with the deductor ('tan', 'pan', 'name', 'branch', 'address' (5 lines), 'state', 'pin',
        'email', 'phone', 'mobile', 'deductor_type', 'gstin', 'address_changed'), the person responsible ('resp_*'),
        the period ('form' 26Q/27Q/27EQ, 'new' for the 2025 Act forms, 'year_start', 'quarter'), 'filed_earlier',
        'previous_token', 'created', 'sequence', 'software' and 'challans': list of dicts (serial, bsr, date, tax,
        surcharge, cess, interest, fee, others, minor_head, nil, rows); rows are dicts (pan, pan_type, ref, name,
        tax, amount, date_paid, date_deducted, rate, reason, section_code, certificate, non_resident).
    """
    new = statement['new']
    form = NEW_FORMS[statement['form']] if new else statement['form']
    sizes = RECORD_SIZES['new' if new else 'old']
    year = statement['year_start']
    lines = []

    def add(size, values):
        values[1] = len(lines) + 1
        lines.append(record(size, values))

    add(sizes[0], {
        2: 'FH', 3: FILE_TYPES[form], 4: 'R', 5: day(statement['created']), 6: statement.get('sequence') or 1,
        7: 'D', 8: clean(statement['tan'], 10).upper(), 9: 1, 10: clean(statement.get('software'), 75),
    })

    challans = statement['challans']
    batch_total = sum(round(c['tax'] + c['surcharge'] + c['cess'] + c['interest'] + c['fee'] + c['others'])
                      for c in challans if not c['nil'])
    address = (list(statement['address']) + [''] * 5)[:5]
    resp_address = (list(statement['resp_address']) + [''] * 5)[:5]
    bh = {
        2: 'BH', 3: 1, 4: len(challans), 5: form,
        9: statement['previous_token'] if statement['filed_earlier'] else '',
        13: clean(statement['tan'], 10).upper(), 15: clean(statement['pan'], 10).upper() or 'PANNOTREQD',
        16: '%d%02d' % (year + 1, (year + 2) % 100), 17: '%d%02d' % (year, (year + 1) % 100),
        18: statement['quarter'], 19: clean(statement['name'], 75),
        21: clean(address[0], 25), 22: clean(address[1], 25), 23: clean(address[2], 25),
        24: clean(address[3], 25), 25: clean(address[4], 25),
        26: statement['state'], 27: digits(statement['pin'], 6), 28: clean(statement['email'], 75),
        32: statement['deductor_type'], 33: clean(statement['resp_name'], 75),
        34: clean(statement['resp_designation'], 20),
        35: clean(resp_address[0], 25), 36: clean(resp_address[1], 25), 37: clean(resp_address[2], 25),
        38: clean(resp_address[3], 25), 39: clean(resp_address[4], 25),
        40: statement['resp_state'], 41: digits(statement['resp_pin'], 6), 42: clean(statement['resp_email'], 75),
        47: whole(batch_total), 52: 'Y' if statement['filed_earlier'] else 'N',
        59: clean(statement['resp_pan'], 10).upper(), 69: clean(statement.get('gstin'), 15).upper(),
    }
    if new:
        bh.update({
            20: 'INDIA', 29: '91', 30: digits(statement['phone'] or statement['mobile'], 10),
            43: 'INDIA', 44: '91', 45: digits(statement['resp_mobile'], 10),
        })
    else:
        bh.update({
            20: clean(statement.get('branch') or 'NA', 75), 31: statement['address_changed'],
            43: digits(statement['resp_mobile'], 10), 46: statement['resp_address_changed'], 51: 'N',
        })
    add(sizes[1], bh)

    for index, challan in enumerate(challans, start=1):
        rows = challan['rows']
        nil = challan['nil']
        tax_total = sum(row['tax'] for row in rows)
        if new:
            add(sizes[2], {
                2: 'CD', 3: 1, 4: index, 5: len(rows), 6: 'Y' if nil else 'N',
                8: whole(challan['tax'] + challan['surcharge'] + challan['cess']), 9: whole(challan['interest']),
                10: whole(challan['fee']), 11: whole(challan['others']),
                12: whole(challan['tax'] + challan['surcharge'] + challan['cess'] + challan['interest']
                          + challan['fee'] + challan['others']),
                13: '' if nil else 'C', 15: '' if nil else digits(challan['bsr'], 7),
                17: '' if nil else digits(challan['serial'], 5), 19: day(challan['date']),
                21: amount(tax_total), 22: amount(tax_total), 23: '' if nil else challan['minor_head'],
                24: whole(challan['interest']), 25: whole(challan['others']),
            })
        else:
            add(sizes[2], {
                2: 'CD', 3: 1, 4: index, 5: len(rows), 6: 'Y' if nil else 'N',
                12: '' if nil else digits(challan['serial'], 5), 16: '' if nil else digits(challan['bsr'], 7),
                18: day(challan['date']), 22: whole(challan['tax']), 23: whole(challan['surcharge']),
                24: whole(challan['cess']), 25: whole(challan['interest']), 26: whole(challan['others']),
                27: whole(challan['tax'] + challan['surcharge'] + challan['cess'] + challan['interest']
                          + challan['fee'] + challan['others']),
                29: amount(tax_total), 30: amount(tax_total), 31: amount(0.0), 32: amount(0.0),
                33: amount(tax_total), 34: whole(challan['interest']), 35: whole(challan['others']),
                37: '' if nil else 'N', 39: whole(challan['fee']), 40: '' if nil else challan['minor_head'],
            })
        for number, row in enumerate(rows, start=1):
            pan = (row['pan'] or '').upper()
            valid_pan = bool(PAN_RE.match(pan))
            pan_value = pan if valid_pan else 'PANNOTAVBL'
            taxed = row['tax'] > 0
            if new:
                values = {
                    2: 'DD', 3: 1, 4: number, 5: index, 6: 'O', 8: pan_value, 9: clean(row['name'], 75),
                    15: row['section_code'], 18: 'Y', 19: day(row['date_paid']), 20: amount(row['amount']),
                    24: amount(row['tax']), 25: amount(row['tax']),
                    27: day(row['date_deducted']) if taxed else '', 28: rate(row['rate'] if taxed else 0.0),
                    32: row['reason'] or '', 33: clean(row['certificate'], 15) if row['reason'] == 'A' else '',
                }
                if form == '144':
                    values.update({12: deductee_code(row['pan_type'], False), 14: 'N', 17: row.get('country') or '',
                                   21: 'N', 30: 'A'})
                elif form == '143':
                    values.update({11: 'Y' if row['non_resident'] else 'N',
                                   12: deductee_code(row['pan_type'], False), 14: 'N'})
            else:
                values = {
                    2: 'DD', 3: 1, 4: index, 5: number, 6: 'O', 10: pan_value,
                    12: '' if valid_pan else clean(row['ref'], 10), 13: clean(row['name'], 75),
                    14: amount(row['tax']), 15: amount(0.0), 16: amount(0.0), 17: amount(row['tax']),
                    19: amount(row['tax']), 22: amount(row['amount']), 23: day(row['date_paid']),
                    24: day(row['date_deducted']) if taxed else '', 26: rate(row['rate'] if taxed else 0.0),
                    30: row['reason'] or '', 33: row['section_code'],
                    34: clean(row['certificate'], 10) if row['reason'] == 'A' else '',
                }
                if form == '26Q':
                    # "01 for companies / 02 for others" in a field of size 1: one digit is written
                    values[8] = '1' if (row['pan_type'] or '').lower() == 'c' else '2'
                elif form == '27Q':
                    values.update({8: deductee_code(row['pan_type'], True), 35: 'A',
                                   36: row.get('remittance') or '', 38: row.get('country') or '', 49: 'N'})
                else:  # 27EQ
                    values.update({8: deductee_code(row['pan_type'], True), 21: amount(row['amount']), 28: '',
                                   31: 'Y' if row['non_resident'] else 'N', 49: 'N'})
            add(sizes[3], values)
    return '\r\n'.join(lines) + '\r\n'

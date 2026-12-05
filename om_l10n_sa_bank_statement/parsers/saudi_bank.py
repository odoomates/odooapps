"""The statements downloaded from the online banking of the Saudi banks, in Excel (.xls, .xlsx), CSV or text.

The banks write a few rows about the account above the table of the transactions (the name of the holder, the
account number, the IBAN, the currency, the period, sometimes the opening balance), and a summary or a note below
it. The table is found by its header row, in English or in Arabic: a column of dates (Gregorian, sometimes with a
Hijri one next to it), a description and the amounts, either in a debit and a credit column or in one amount
column with a Dr/Cr column next to it, mostly followed by the balance after each transaction. See ``banks.py`` for
the names of the columns, and where each layout comes from: none is confirmed by a public sample of the bank yet.

Arabic-Indic digits are read as Western digits. A statement with Hijri dates only is refused with a message: the
online banking of the Saudi banks also gives the Gregorian dates, and no Hijri calendar table is shipped.

The old Excel files (.xls) are read with xlrd, which Odoo needs anyway; the .xls files that are an HTML table or
a text file with tabs, as some banks send, are read as such.
"""
import csv
import datetime
import io
import re

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

from . import banks, narration

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    import xlrd
except ImportError:
    xlrd = None

ZIP_SIGNATURE = b'PK\x03\x04'
OLE_SIGNATURE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
EXCEL_EXTENSIONS = ('.xls', '.xlsx', '.xlsm')
# how far the header row of the table may be from the top of the sheet
HEADER_ROWS = 80

MONTHS = {name: number for number, names in enumerate((
    ('jan', 'january'), ('feb', 'february'), ('mar', 'march'), ('apr', 'april'), ('may',), ('jun', 'june'),
    ('jul', 'july'), ('aug', 'august'), ('sep', 'sept', 'september'), ('oct', 'october'), ('nov', 'november'),
    ('dec', 'december')), start=1) for name in names}
NUMERIC_DATE = re.compile(r'^(\d{1,2})[/\-. ](\d{1,2})[/\-. ](\d{4}|\d{2})$')
NAMED_DATE = re.compile(r'^(\d{1,2})[/\-. ]*([A-Za-z]{3,9})[/\-., ]*(\d{4}|\d{2})$')
ISO_DATE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')
TIME = re.compile(r'[ T]+\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\s*(?:[AP]M)?$', re.IGNORECASE)
SIDE = re.compile(r'\s*\(?(CR|DR)\.?\)?\s*$|\s+(C|D)\.?\s*$', re.IGNORECASE)
TRAILING_AMOUNT = re.compile(r'(-?[\d,]+\.\d{1,2})\s*\(?(CR|DR)?\.?\)?\s*$', re.IGNORECASE)
AMOUNT = re.compile(r'^-?\d+(?:\.\d+)?$')
# an IBAN of Saudi Arabia: SA, two check digits, the code of the bank (2 digits) and the account (18 characters)
SA_IBAN = re.compile(r'(?<![A-Za-z0-9])SA\s?(\d{2})\s?((?:[0-9A-Z]\s?){20})(?![0-9A-Z])', re.IGNORECASE)
# an account number in the rows above the table: digits, maybe masked with X or *
ACCOUNT_NUMBER = re.compile(r'(?<![A-Za-z0-9])([0-9Xx*]{6,22})(?![A-Za-z0-9])')
ACCOUNT_WORDS = re.compile(r'\b(?:a/?c|account|acct)\b|حساب', re.IGNORECASE)
CURRENCY = re.compile(r'\bcurrency\s*[:\-]?\s*([A-Z]{3})\b', re.IGNORECASE)
OPENING = ('openingbalance', 'openingbal', 'balancebf', 'broughtforward', 'balancebroughtforward',
           'رصيدافتتاحي', 'رصيدسابق', 'رصيداول')
CLOSING = ('closingbalance', 'closingbal', 'balancecf', 'carriedforward', 'balancecarriedforward',
           'رصيدختامي', 'رصيدنهايه', 'رصيداقفال')
# a Hijri year in a date of the table
HIJRI_YEARS = (1300, 1600)
# the rows below the table
FOOTER = (
    'statementsummary', 'transactiontotal', 'grandtotal', 'pagetotal', 'total', 'generatedon', 'generatedby',
    'computergenerated', 'endofstatement', 'systemgenerated', 'unlesstheconstituent', 'thisisa', 'abbreviation',
    'legends', 'disclaimer',
)


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    if not data:
        return None
    name = (filename or '').lower()
    for rows in _read_tables(data, name):
        layout = _find_layout(rows, name)
        if layout:
            return [_statement(rows, layout)]
    return None


# -------------------------------------------------------------------------
# Reading of the tables
# -------------------------------------------------------------------------

def _read_tables(data, name):
    """ :return: the tables of the file, each a list of rows of cells, or nothing when it is not a table """
    extension = name[name.rfind('.'):] if '.' in name else ''
    if data[:4] == ZIP_SIGNATURE:
        return _read_xlsx(data, extension)
    if data[:8] == OLE_SIGNATURE:
        return _read_xls(data)
    if b'\x00' in data[:4096]:
        return []
    text = _decode(data)
    head = text[:4096].lstrip().lower()
    if head.startswith(('%pdf', '{', 'ofxheader', '!type', ':20:')):
        return []
    if head.startswith('<'):
        return _read_html(text) if '<table' in text[:200000].lower() else []
    return [_read_text(text)]


def _read_xlsx(data, extension):
    if openpyxl is None:
        if extension in EXCEL_EXTENSIONS:
            raise ValueError('Reading an Excel file needs the Python library openpyxl.')
        return []
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001 a zip file of something else
        return []
    try:
        return [[list(row) for row in sheet.iter_rows(values_only=True)] for sheet in workbook.worksheets]
    finally:
        workbook.close()


def _read_xls(data):
    if xlrd is None:
        raise ValueError('Reading an old Excel file (.xls) needs the Python library xlrd. Save the file as .xlsx, '
                         'or download the statement in CSV.')
    try:
        book = xlrd.open_workbook(file_contents=data)
    except Exception:  # noqa: BLE001 an OLE file of something else (a Word document...)
        return []
    tables = []
    for sheet in book.sheets():
        rows = []
        for index in range(sheet.nrows):
            row = []
            for cell in sheet.row(index):
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        row.append(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode))
                    except (ValueError, OverflowError):
                        row.append(cell.value)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                    row.append(None)
                else:
                    row.append(cell.value)
            rows.append(row)
        tables.append(rows)
    return tables


def _read_html(text):
    from lxml import html  # noqa: PLC0415
    try:
        document = html.fromstring(text)
    except Exception:  # noqa: BLE001
        return []
    rows = []
    # the tables of the page one after the other: some banks put the account details in a table of their own
    for row in document.iter('tr'):
        rows.append([' '.join(cell.text_content().split()) for cell in row if cell.tag in ('td', 'th')])
    return [rows] if rows else []


def _read_text(text):
    lines = text.splitlines()[:HEADER_ROWS + 20]
    counts = {
        delimiter: max((line.count(delimiter) for line in lines), default=0)
        for delimiter in (',', '\t', ';', '|')
    }
    delimiter = max(counts, key=lambda key: (counts[key], key == '\t'))
    if not counts[delimiter]:
        return []
    try:
        return list(csv.reader(io.StringIO(text, newline=''), delimiter=delimiter))
    except csv.Error:
        return []


def _decode(data):
    for encoding in ('utf-8-sig', 'cp1252'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('latin-1')


# -------------------------------------------------------------------------
# The header row and the layout of the table
# -------------------------------------------------------------------------

def _key(value):
    """ the name of a column, or a text, in lower case without spaces nor punctuation nor a trailing currency,
    Arabic words written one way only (see ``banks.key``) """
    key = banks.key(_text(value))
    if key in banks.ROLE_OF_COLUMN:
        return key
    for suffix in ('insar', 'sar', 'amount', 'amt', 'بريال', 'ريال', 'رس'):
        if key.endswith(suffix) and key[:-len(suffix)] in banks.ROLE_OF_COLUMN:
            return key[:-len(suffix)]
    return key


def _find_layout(rows, filename):
    """ :return: the layout of the table of a sheet, or None when the sheet holds no statement of a Saudi
    bank: ``{'header': row index, 'columns': {role: index}, 'side_of': {index of a Dr/Cr column: role}, 'bank'}`` """
    for index, row in enumerate(rows[:HEADER_ROWS]):
        columns, sides = _columns(row)
        if not columns:
            continue
        above = '\n'.join(' '.join(_text(cell) for cell in line if _text(cell)) for line in rows[:index])
        iban = _find_iban(rows[:index])
        bank, found_by = banks.detect_bank('%s\n%s' % (filename, above), iban)
        # a Saudi IBAN, a Saudi SWIFT code or the riyal tells a statement of a Saudi bank from the statements of the
        # other countries; the name of a bank that also works in another country is not enough
        saudi = bool(iban) or found_by in ('iban', 'swift') or _in_riyals(above, row)
        if bank and banks.BANKS[bank][4] and not saudi:
            continue
        if bank is None and not saudi:
            continue
        if columns.get('date') is None:
            raise StatementFileError(
                'The statement gives Hijri dates only: download it with the Gregorian dates from the online '
                'banking.')
        if bank is None and 'balance' not in columns:
            continue
        if not any(_date(_cell(line, columns['date'])) for line in rows[index + 1:index + 30]):
            continue
        return {'header': index, 'columns': columns, 'side_of': sides, 'bank': bank, 'above': rows[:index]}
    return None


def _in_riyals(above, header):
    """ True when the rows above the table or the names of its columns say the amounts are in Saudi riyals """
    text = banks.normalise('%s %s' % (above, ' '.join(_text(cell) for cell in header)))
    return bool(re.search(r'(?<![A-Za-z])SAR(?![A-Za-z])|ريال سعودي|ر\.س', text, re.IGNORECASE))


def _columns(row):
    """ :return: ({role: column index}, {index of a Dr/Cr column: 'amount' or 'balance'}) of a header row, or
    ({}, {}) when the row is not the header of a statement """
    columns, sides = {}, {}
    for index, cell in enumerate(row):
        role = banks.ROLE_OF_COLUMN.get(_key(cell))
        if role == 'side':
            # a Dr/Cr column tells the side of the amount, or of the balance, written just before it
            money = [key for key in ('amount', 'balance', 'debit', 'credit') if key in columns]
            last = max(money, key=lambda key: columns[key]) if money else 'amount'
            sides[index] = 'balance' if last == 'balance' else 'amount'
        elif role and role not in columns:
            columns[role] = index
    # the Gregorian date when the bank also gives the Hijri one
    if 'gregorian' in columns:
        columns['date'] = columns['gregorian']
    if 'date' not in columns and 'value_date' in columns:
        columns['date'] = columns['value_date']
    has_money = ('debit' in columns and 'credit' in columns) or 'amount' in columns
    if 'date' not in columns and 'hijri' in columns and 'label' in columns and has_money:
        # a statement with Hijri dates only: refused by ``_find_layout`` when it is Saudi
        columns['date'] = None
        return columns, sides
    if 'date' not in columns or 'label' not in columns or not has_money:
        return {}, {}
    return columns, sides


# -------------------------------------------------------------------------
# The statement
# -------------------------------------------------------------------------

def _statement(rows, layout):
    columns, header = layout['columns'], layout['header']
    info = _read_details(layout['above'])
    transactions, summary = [], {}
    for number, row in enumerate(rows[header + 1:], start=header + 2):
        if _is_blank(row) or _is_separator(row) or _same_row(row, rows[header]):
            continue
        day = _date(_cell(row, columns['date']))
        label = ' '.join(_text(_cell(row, columns['label'])).split())
        label_key = _key(label)
        if day is None or label_key.startswith(OPENING + CLOSING):
            row_key = _key(' '.join(_text(cell) for cell in row))
            if label_key.startswith(OPENING) or row_key.startswith(OPENING):
                if not transactions:
                    summary.setdefault('opening', _row_balance(row, layout))
                    continue
                # the summary below the table: Opening Balance, Dr Count, ... Closing Balance
                _read_summary(rows[number - 1:], summary)
                break
            if label_key.startswith(CLOSING) or row_key.startswith(CLOSING):
                summary.setdefault('closing', _row_balance(row, layout))
                _read_summary(rows[number:], summary)
                break
            if row_key.startswith(FOOTER):
                _read_summary(rows[number - 1:], summary)
                break
            if _has_amount(row, columns):
                raise StatementFileError(
                    'Row %s of the statement has an amount, but its date %r cannot be read.'
                    % (number, _text(_cell(row, columns['date']))))
            if label and transactions:
                # a narration written on two rows
                transactions[-1]['payment_ref'] += ' ' + label
            continue
        transaction = _transaction(row, number, day, label, layout)
        if transaction:
            transactions.append(transaction)
    if not transactions:
        raise StatementFileError('The statement has a table of transactions, but no transaction was found in it.')
    transactions = _in_order(transactions)
    return _finish(transactions, info, summary, layout)


def _transaction(row, number, day, label, layout):
    columns = layout['columns']
    amount = _amount_of_row(row, number, layout)
    if amount is None:
        return None
    balance = _balance_of_row(row, number, layout)
    ref = _clean_ref(_text(_cell(row, columns.get('ref'))))
    value_date = _date(_cell(row, columns.get('value_date'))) if columns.get('value_date') != columns['date'] else None
    transaction_id = _text(_cell(row, columns.get('transaction_id')))
    details = narration.parse(label)
    ref = ref or details.get('cheque') or ''
    notes = [
        note for note in (
            value_date and value_date != day and 'Value date: %s' % value_date.isoformat(),
            ref and 'Cheque / reference: %s' % ref,
            details.get('ref') and '%s reference: %s' % (details['channel'], details['ref']),
            details.get('iban') and 'IBAN: %s' % details['iban'],
            transaction_id and 'Transaction ID: %s' % transaction_id,
        ) if note
    ]
    return {
        'date': day,
        'payment_ref': label or ref or '/',
        'amount': amount,
        'balance': balance,
        'transaction_id': transaction_id or None,
        'row': number,
        'partner_name': details.get('partner_name'),
        'account_number': details.get('iban'),
        'ref': ref or details.get('ref'),
        'narration': '\n'.join(notes) or None,
        'transaction_type': details.get('channel') or _text(_cell(row, columns.get('transaction_type'))) or None,
    }


def _amount_of_row(row, number, layout):
    """ :return: the amount of a row, negative for a withdrawal, or None when the row has no amount """
    columns = layout['columns']
    if 'debit' in columns and 'credit' in columns:
        debit, _side = _money(_cell(row, columns['debit']), number)
        credit, _side = _money(_cell(row, columns['credit']), number)
        if debit is None and credit is None:
            return None
        if debit and credit:
            raise StatementFileError(
                'Row %s of the statement has both a withdrawal and a deposit: the columns of the file could not '
                'be told apart.' % number)
        return round(abs(credit or 0.0) - abs(debit or 0.0), 2) or None
    amount, side = _money(_cell(row, columns['amount']), number)
    if amount is None:
        return None
    side = _side_column(row, layout, 'amount') or side
    if side == 'dr':
        amount = -abs(amount)
    elif side == 'cr':
        amount = abs(amount)
    return round(amount, 2) or None


def _balance_of_row(row, number, layout):
    index = layout['columns'].get('balance')
    if index is None:
        return None
    balance, side = _money(_cell(row, index), number)
    if balance is None:
        return None
    side = _side_column(row, layout, 'balance') or side
    # a debit balance is an overdraft
    return -abs(balance) if side == 'dr' else balance


def _row_balance(row, layout):
    """ the balance written on an opening or closing balance row: in the balance column, else the last amount """
    try:
        balance = _balance_of_row(row, 0, layout)
    except StatementFileError:
        balance = None
    if balance is not None:
        return balance
    for cell in reversed(row):
        try:
            amount, side = _money(cell, 0)
        except StatementFileError:
            continue
        if amount is not None and not isinstance(cell, (datetime.date, datetime.datetime)):
            return -abs(amount) if side == 'dr' else amount
    return None


def _side_column(row, layout, role):
    for index, side_of in layout['side_of'].items():
        if side_of == role:
            side = _key(_cell(row, index))
            if side in ('dr', 'd', 'debit', 'withdrawal'):
                return 'dr'
            if side in ('cr', 'c', 'credit', 'deposit'):
                return 'cr'
    return None


def _in_order(transactions):
    """ :return: the transactions oldest first: some banks write the newest first. The balances tell the order;
    without them, the dates do. """
    if len(transactions) < 2:
        return transactions
    reverse = transactions[::-1]
    if all(transaction['balance'] is not None for transaction in transactions):
        if _chain_breaks(transactions) is None:
            return transactions
        if _chain_breaks(reverse) is None:
            return reverse
        transaction = _chain_breaks(transactions)
        raise StatementFileError(
            'The balance of row %s of the statement is not the balance of the row above plus its amount: the file '
            'may be incomplete, or its columns were not understood.' % transaction['row'])
    if transactions[0]['date'] > transactions[-1]['date']:
        return reverse
    return transactions


def _chain_breaks(transactions):
    """ :return: the first transaction whose balance does not follow from the one before, or None """
    for previous, transaction in zip(transactions, transactions[1:]):
        if round(previous['balance'] + transaction['amount'] - transaction['balance'], 2):
            return transaction
    return None


def _finish(transactions, info, summary, layout):
    has_balances = all(transaction['balance'] is not None for transaction in transactions)
    opening = info.get('opening') if info.get('opening') is not None else summary.get('opening')
    closing = summary.get('closing')
    movements = round(sum(transaction['amount'] for transaction in transactions), 2)
    if has_balances:
        first, last = transactions[0], transactions[-1]
        computed_opening = round(first['balance'] - first['amount'], 2)
        if opening is not None and round(opening - computed_opening, 2):
            raise StatementFileError(
                'The opening balance %.2f written in the statement is not the balance of its first transaction '
                'less its amount (%.2f): the file may be incomplete.' % (opening, computed_opening))
        if closing is not None and round(closing - last['balance'], 2):
            raise StatementFileError(
                'The closing balance %.2f written in the statement is not the balance after its last transaction '
                '(%.2f): the file may be incomplete.' % (closing, last['balance']))
        opening, closing = computed_opening, last['balance']
    elif opening is not None:
        if closing is not None and round(opening + movements - closing, 2):
            raise StatementFileError(
                'The opening balance %.2f plus the transactions %.2f of the statement do not give its closing '
                'balance %.2f: the file may be incomplete.' % (opening, movements, closing))
        closing = round(opening + movements, 2)
    else:
        closing = None

    bank = layout['bank']
    for transaction in transactions:
        transaction['unique_import_id'] = _unique_import_id(transaction)
    for transaction in transactions:
        for key in ('balance', 'transaction_id', 'row'):
            transaction.pop(key)
    account = info.get('account')
    period = '%s - %s' % (transactions[0]['date'].isoformat(), transactions[-1]['date'].isoformat())
    bank_name = banks.BANKS[bank][0] if bank else 'Bank'
    return {
        'name': ' '.join(part for part in (bank_name, account, period) if part),
        'date': max(transaction['date'] for transaction in transactions),
        'balance_start': opening,
        'balance_end_real': closing,
        'currency_code': info.get('currency'),
        'account_number': account,
        'transactions': transactions,
        'match_by_content': not all(transaction['unique_import_id'] for transaction in transactions),
        'om_sa_bank': bank or 'other',
    }


def _unique_import_id(transaction):
    """ The balance after a transaction tells it apart from the other ones of its day with the same amount, and
    gives it the same identifier in the next download of an overlapping period, in Excel or in CSV. """
    if transaction['balance'] is None and not transaction['transaction_id']:
        return None
    parts = ['SA', transaction['date'].isoformat(), '%.2f' % transaction['amount']]
    if transaction['transaction_id']:
        parts.append(transaction['transaction_id'])
    if transaction['balance'] is not None:
        parts.append('%.2f' % transaction['balance'])
    return ':'.join(parts)


# -------------------------------------------------------------------------
# The rows around the table
# -------------------------------------------------------------------------

def _read_details(rows):
    """ :return: {'account', 'currency', 'opening'} found in the rows above the table: the IBAN is the account
    when the bank writes it, else the account number """
    info = {}
    lines = [[_text(cell) for cell in row if _text(cell)] for row in rows]
    iban = _find_iban(rows)
    if iban:
        info['account'] = iban
    for cells in lines:
        line = ' '.join(cells)
        if not line:
            continue
        if 'account' not in info and ACCOUNT_WORDS.search(line):
            account = _account_number(line)
            if account:
                info['account'] = account
        if 'currency' not in info:
            match = CURRENCY.search(line)
            if match and match[1].upper() not in ('THE',):
                info['currency'] = match[1].upper()
        key = _key(line)
        if 'opening' not in info and (key.startswith(OPENING) or key.startswith('balanceason')
                                      or key.startswith('balanceasof')):
            amount = _last_amount(cells)
            match = TRAILING_AMOUNT.search(line) if amount is None else None
            if match:
                amount = float(match[1].replace(',', ''))
                amount = -abs(amount) if (match[2] or '').upper() == 'DR' else amount
            if amount is not None:
                info['opening'] = amount
    if 'account' not in info:
        # "Statement of Account - NAME - SAR - 1012345678901": a long number on a line of its own
        for cells in lines:
            line = ' '.join(cells)
            if not re.search(r'(?i)statement|transactions|كشف', line):
                continue
            account = _account_number(line, digits=9)
            if account:
                info['account'] = account
                break
    return info


def _find_iban(rows):
    """ :return: the first Saudi IBAN written in the rows (without spaces, upper case), or None """
    for row in rows:
        for cell in row:
            match = SA_IBAN.search(_text(cell))
            if match:
                return ('SA' + match[1] + match[2]).replace(' ', '').upper()
    return None


def _account_number(line, digits=4):
    found = []
    for candidate in ACCOUNT_NUMBER.findall(line):
        count = sum(char.isdigit() for char in candidate)
        if count >= digits and not _date(candidate):
            found.append((count, len(candidate), candidate.upper().replace('*', 'X')))
    if not found:
        return None
    return max(found)[2]


def _last_amount(cells):
    for cell in reversed(cells):
        try:
            amount, side = _money(cell, 0)
        except StatementFileError:
            continue
        if amount is not None and not _date(cell):
            return -abs(amount) if side == 'dr' else amount
    return None


def _read_summary(rows, summary):
    """ The summary below the table: a row of titles (Opening Balance ... Closing Bal) above a row of amounts, or
    an opening or a closing balance with its amount on one row. """
    for index, row in enumerate(rows):
        keys = [_key(cell) for cell in row]
        titles = {
            name: position for position, key in enumerate(keys) for name, starts in (
                ('opening', OPENING), ('closing', CLOSING)) if key.startswith(starts)
        }
        if not titles:
            continue
        amounts = [(position, _quiet_money(cell)) for position, cell in enumerate(row)]
        amounts = [(position, value) for position, value in amounts if value is not None]
        if amounts and len(titles) == 1:
            summary.setdefault(next(iter(titles)), amounts[-1][1])
            continue
        below = next((line for line in rows[index + 1:] if not _is_blank(line)), None)
        if below is None:
            continue
        for name, position in titles.items():
            value = _quiet_money(_cell(below, position))
            if value is not None:
                summary.setdefault(name, value)


def _quiet_money(value):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return None
    try:
        amount, side = _money(value, 0)
    except StatementFileError:
        return None
    if amount is None:
        return None
    return -abs(amount) if side == 'dr' else amount


# -------------------------------------------------------------------------
# Values
# -------------------------------------------------------------------------

def _cell(row, index):
    if index is None or index < 0 or index >= len(row):
        return None
    return row[index]


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return str(value).replace('\xa0', ' ').translate(banks.ARABIC_DIGITS).strip()


def _is_blank(row):
    return all(not _text(cell) for cell in row)


def _is_separator(row):
    text = ''.join(_text(cell) for cell in row)
    return bool(text) and not text.strip('*-=_. ')


def _same_row(row, header):
    """ the header of the table repeated on each page """
    return [_key(cell) for cell in row if _text(cell)] == [_key(cell) for cell in header if _text(cell)]


def _has_amount(row, columns):
    return any(_quiet_money(_cell(row, columns.get(role))) for role in ('debit', 'credit', 'amount'))


def _date(value):
    """ :return: the date of a cell, written day first as in Saudi Arabia, or None; a Hijri date (year 1300 to
    1600) is refused """
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return None
    text = TIME.sub('', _text(value))
    if not text or len(text) > 20:
        return None
    try:
        match = NUMERIC_DATE.match(text)
        if match:
            return datetime.date(_year(match[3]), int(match[2]), int(match[1]))
        match = NAMED_DATE.match(text)
        if match and match[2].lower() in MONTHS:
            return datetime.date(_year(match[3]), MONTHS[match[2].lower()], int(match[1]))
        match = ISO_DATE.match(text)
        if match:
            return datetime.date(_year(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return None
    return None


def _year(text):
    year = int(text)
    if HIJRI_YEARS[0] <= year <= HIJRI_YEARS[1]:
        raise StatementFileError(
            'The statement gives Hijri dates (year %s): download it with the Gregorian dates from the online '
            'banking.' % year)
    return year + 2000 if year < 100 else year


def _money(value, number):
    """ :return: (the amount of a cell, 'dr' or 'cr' when written after it, or None); (None, None) when empty """
    if value is None or isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        return float(value), None
    if isinstance(value, (datetime.date, datetime.datetime)):
        raise StatementFileError('Row %s of the statement has a date where an amount is expected.' % number)
    text = _text(value)
    if text in ('', '-', '--', '0', '0.00', '.00', 'NA', 'N/A', 'nil', 'Nil'):
        return (0.0 if text.startswith('0') or text == '.00' else None), None
    side = None
    match = SIDE.search(text)
    if match and match.start() > 0:
        side = 'dr' if (match[1] or match[2]).upper().startswith('D') else 'cr'
        text = text[:match.start()]
    text = re.sub(r'(?i)^(sar|sr\.?|ر\.?\s?س\.?|ريال|\u20c1)\s*', '', text.strip())
    text = re.sub(r'(?i)\s*(sar|sr\.?|ر\.?\s?س\.?|ريال|\u20c1)$', '', text).replace(',', '').replace(' ', '')
    negative = False
    if text.startswith('(') and text.endswith(')'):
        negative, text = True, text[1:-1]
    if text.endswith('-'):
        negative, text = True, text[:-1]
    text = text.lstrip('+')
    if not AMOUNT.match(text):
        raise StatementFileError('Row %s of the statement: %r is not an amount.' % (number, _text(value)))
    amount = float(text)
    return (-amount if negative else amount), side


def _clean_ref(ref):
    """ the cheque or reference number, without the zeros some banks write when there is none """
    if not ref or not ref.strip('0- .'):
        return ''
    return ref

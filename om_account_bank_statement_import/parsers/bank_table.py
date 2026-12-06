"""The engine of the readers of the statements that banks give as a table (Excel .xls/.xlsx, CSV or text), without a
file map: the statements downloaded from the online banking of the banks of a country.

The banks write a few rows about the account above the table of the transactions (the name of the holder, the
account number or the IBAN, the currency, the period, sometimes the opening balance), and a summary or a note below
it. The table is found by its header row: a column of dates, a description and the amounts, either in a debit and a
credit column or in one amount column with a Dr/Cr column next to it, mostly followed by the balance after each
transaction. The balances are checked row by row (oldest or newest first) and against the opening and closing
balances written in the file.

A country module subclasses ``BankTableReader`` with the names of the columns of its banks (``ROLE_OF_COLUMN``),
the banks it recognises (``detect_bank``), its IBAN and currency, the narration of its banks (``narration``), and
registers an instance with ``account.statement.import._om_bank_table_readers()``. When several readers take a
file, the import keeps the one that recognised the bank of the file, else the one that saw the IBAN or the currency
of its country (``Reading.confidence``), so the readers of several countries can be installed together.

The old Excel files (.xls) are read with xlrd, which Odoo needs anyway; the .xls files that are an HTML table or a
text file with tabs, as some banks send, are read as such.
"""
import csv
import datetime
import io
import re

from . import StatementFileError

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
# an account number in the rows above the table: digits, maybe masked with X or *
ACCOUNT_NUMBER = re.compile(r'(?<![A-Za-z0-9])([0-9Xx*]{6,22})(?![A-Za-z0-9])')
CURRENCY = re.compile(r'\bcurrency\s*[:\-]?\s*([A-Z]{3})\b', re.IGNORECASE)
# any IBAN, and the currencies of the countries whose banks have a reader
ANY_IBAN = re.compile(r'(?<![A-Za-z0-9])([A-Z]{2})\d{2}\s?(?:[A-Z0-9]\s?){11,30}(?![A-Za-z0-9])')
COMMON_COLUMNS = {
    'date': 'date', 'txndate': 'date', 'transactiondate': 'date', 'trandate': 'date', 'postingdate': 'date',
    'bookingdate': 'date', 'postdate': 'date',
    'valuedate': 'value_date', 'valuedt': 'value_date',
    'description': 'label', 'narration': 'label', 'particulars': 'label', 'details': 'label',
    'transactiondetails': 'label', 'remarks': 'label', 'transactiondescription': 'label',
    'debit': 'debit', 'withdrawal': 'debit', 'withdrawals': 'debit', 'debitamount': 'debit',
    'credit': 'credit', 'deposit': 'credit', 'deposits': 'credit', 'creditamount': 'credit',
    'amount': 'amount', 'transactionamount': 'amount',
    'balance': 'balance', 'runningbalance': 'balance', 'closingbalance': 'balance', 'availablebalance': 'balance',
    'drcr': 'side', 'crdr': 'side', 'dc': 'side',
    'reference': 'ref', 'refno': 'ref', 'chequeno': 'ref', 'chqno': 'ref', 'chequenumber': 'ref',
    'transactionid': 'transaction_id', 'tranid': 'transaction_id', 'transactionreference': 'transaction_id',
}


class Reading:
    """What a reader made of a file: its statements, or the error of a file of its country it cannot read, and how
    sure it is the file is a statement of its country: 2 its bank was recognised, 1 its IBAN or its currency was
    seen, 0 neither (a table of dates and amounts with balances)."""
    __slots__ = ('confidence', 'error', 'reader', 'statements')

    def __init__(self, reader, confidence, statements=None, error=None):
        self.reader = reader
        self.confidence = confidence
        self.statements = statements
        self.error = error


class BankTableReader:
    """The reader of the table statements of the banks of one country. See the module docstring."""

    # the country: prefix of the unique ids of the transactions, country code of its IBANs
    country = ''
    # the key of the statements it reads (the code of the bank, or 'other'): the import knows the reader by it
    statement_key = 'om_bank_table'
    # the length of an IBAN of the country (0: no IBAN) and of the code of the bank after the check digits
    iban_length = 0
    iban_bank_length = 0
    # the currencies of the country (ISO codes) and the other ways the amounts are marked (regular expressions)
    currencies = ()
    currency_marks = ()
    # the names of the columns: {normalised name: role}, on top of COMMON_COLUMNS; a trailing word dropped from a
    # name that is not known as such (currency, 'amount'...)
    ROLE_OF_COLUMN = {}
    column_suffixes = ('amount', 'amt')
    # whether the common English names of COMMON_COLUMNS are known too (False: only ROLE_OF_COLUMN)
    common_columns = True
    # whether a currency written after an amount is dropped too (not only before it)
    strip_trailing_currency = True
    # the words of the rows around the table
    opening_words = ('openingbalance', 'openingbal', 'balancebf', 'broughtforward', 'balancebroughtforward')
    closing_words = ('closingbalance', 'closingbal', 'balancecf', 'carriedforward', 'balancecarriedforward')
    footer_words = (
        'statementsummary', 'transactiontotal', 'grandtotal', 'pagetotal', 'total', 'generatedon', 'generatedby',
        'computergenerated', 'endofstatement', 'systemgenerated', 'unlesstheconstituent', 'thisisa', 'abbreviation',
        'legends', 'disclaimer',
    )
    account_words = re.compile(r'\b(?:a/?c|account|acct)\b', re.IGNORECASE)
    statement_words = re.compile(r'(?i)statement|transactions')
    # how far the header row of the table may be from the top of the sheet
    header_rows = 80
    # a table without a bank recognised and without the IBAN or the currency of the country: read when it has a
    # balance column and no sign of another country (True), or left to the other readers (False)
    read_unsigned = False

    # ------------------------------------------------------------------
    # What a country defines
    # ------------------------------------------------------------------

    def detect_bank(self, text, iban):
        """:return: (code of the bank, how it was found: 'iban', 'swift', 'name') from the rows above the table,
        the name of the file and the IBAN of the account, or (None, None)."""
        return None, None

    def bank_name(self, bank):
        return bank or 'Bank'

    def bank_needs_sign(self, bank):
        """Whether a bank recognised by its name only also needs the IBAN or the currency of the country (a bank
        that also works in another country)."""
        return False

    def narration(self, label, bank):
        """{'partner_name', 'ref', 'channel', 'iban', 'cheque', ...} read from the narration of a transaction."""
        return {}

    def notes(self, details):
        """The notes of the narration added to the line (besides the value date, reference, transaction id)."""
        return [details.get('iban') and 'IBAN: %s' % details['iban']]

    def key(self, value):
        """The name of a column, or a text, in lower case without spaces nor punctuation."""
        return re.sub(r'[^a-z0-9]', '', self.text(value).lower())

    def text(self, value):
        if value is None:
            return ''
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        if isinstance(value, datetime.datetime):
            return value.date().isoformat()
        if isinstance(value, datetime.date):
            return value.isoformat()
        return str(value).replace('\xa0', ' ').strip()

    def year(self, text):
        year = int(text)
        return year + 2000 if year < 100 else year

    def in_currency(self, text):
        """Whether ``text`` says the amounts are in the currency of the country."""
        return bool(self.currencies) and bool(re.search(
            r'(?<![A-Za-z])(?:%s)(?![A-Za-z])' % '|'.join(self.currencies), text, re.IGNORECASE))

    def foreign_sign(self, text):
        """Whether ``text`` shows the IBAN or the currency of another country."""
        for match in ANY_IBAN.finditer(text):
            if match[1] != self.country:
                return True
        others = ('AED', 'SAR', 'OMR', 'BHD', 'QAR', 'KWD', 'INR', 'GBP', 'EUR', 'USD', 'MYR', 'IDR', 'PKR', 'XOF',
                  'XAF', 'AUD', 'NZD', 'ZAR', 'CAD')
        others = [code for code in others if code not in self.currencies]
        return bool(re.search(r'(?<![A-Za-z])(?:%s)(?![A-Za-z])' % '|'.join(others), text))

    # ------------------------------------------------------------------
    # Reading a file
    # ------------------------------------------------------------------

    def read(self, data, filename):
        """:return: a ``Reading`` of the file, or None when the file holds no statement of the country."""
        if not data:
            return None
        name = (filename or '').lower()
        for rows in self._read_tables(data, name):
            layout = self._find_layout(rows, name)
            if layout:
                try:
                    return Reading(self, layout['confidence'], statements=[self._statement(rows, layout)])
                except StatementFileError as error:
                    return Reading(self, layout['confidence'], error=error)
        return None

    def parse(self, data, filename, options=None):
        """The parser interface of ``om_account_bank_statement_import.parsers``."""
        reading = self.read(data, filename)
        if reading is None:
            return None
        if reading.error:
            raise reading.error
        return reading.statements

    def _read_tables(self, data, name):
        """:return: the tables of the file, each a list of rows of cells, or nothing when it is not a table"""
        extension = name[name.rfind('.'):] if '.' in name else ''
        if data[:4] == ZIP_SIGNATURE:
            return self._read_xlsx(data, extension)
        if data[:8] == OLE_SIGNATURE:
            return self._read_xls(data)
        if b'\x00' in data[:4096]:
            return []
        text = self._decode(data)
        head = text[:4096].lstrip().lower()
        if head.startswith(('%pdf', '{', 'ofxheader', '!type', ':20:')):
            return []
        if head.startswith('<'):
            return self._read_html(text) if '<table' in text[:200000].lower() else []
        return [self._read_text(text)]

    def _read_xlsx(self, data, extension):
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

    def _read_xls(self, data):
        if xlrd is None:
            raise ValueError('Reading an old Excel file (.xls) needs the Python library xlrd. Save the file as '
                             '.xlsx, or download the statement in CSV.')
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

    def _read_html(self, text):
        from lxml import html  # noqa: PLC0415
        try:
            document = html.fromstring(text)
        except Exception:  # noqa: BLE001
            return []
        # the tables of the page one after the other: some banks put the account details in a table of their own
        rows = [[' '.join(cell.text_content().split()) for cell in row if cell.tag in ('td', 'th')]
                for row in document.iter('tr')]
        return [rows] if rows else []

    def _read_text(self, text):
        lines = text.splitlines()[:self.header_rows + 20]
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

    def _decode(self, data):
        for encoding in ('utf-8-sig', 'cp1252'):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        return data.decode('latin-1')

    # ------------------------------------------------------------------
    # The header row and the layout of the table
    # ------------------------------------------------------------------

    def _roles(self):
        return {**COMMON_COLUMNS, **self.ROLE_OF_COLUMN} if self.common_columns else self.ROLE_OF_COLUMN

    def _column_key(self, value):
        """The name of a column without a trailing currency or 'amount' when that makes it a known name."""
        key = self.key(value)
        roles = self._roles()
        if key in roles:
            return key
        for suffix in self.column_suffixes:
            if key.endswith(suffix) and key[:-len(suffix)] in roles:
                return key[:-len(suffix)]
        return key

    def _find_layout(self, rows, filename):
        """:return: the layout of the table of a sheet, or None when the sheet holds no statement of the country:
        ``{'header', 'columns': {role: index}, 'side_of': {index of a Dr/Cr column: role}, 'bank', 'above',
        'confidence'}``"""
        for index, row in enumerate(rows[:self.header_rows]):
            columns, sides = self._columns(row)
            if not columns:
                continue
            above_rows = rows[:index]
            above = '\n'.join(' '.join(self.text(cell) for cell in line if self.text(cell)) for line in above_rows)
            iban = self._find_iban(above_rows)
            bank, found_by = self.detect_bank('%s\n%s' % (filename, above), iban)
            header = ' '.join(self.text(cell) for cell in row)
            signed = bool(iban) or found_by in ('iban', 'swift') or self.in_currency('%s %s' % (above, header))
            if bank and self.bank_needs_sign(bank) and not signed:
                continue
            if bank is None:
                if 'balance' not in columns:
                    continue
                if not signed and not (self.read_unsigned and not self.foreign_sign('%s\n%s' % (above, header))):
                    continue
            if not self._accept_columns(columns):
                continue
            if columns.get('date') is not None and not any(
                    self._date(self._cell(line, columns['date'])) for line in rows[index + 1:index + 30]):
                continue
            return {'header': index, 'columns': columns, 'side_of': sides, 'bank': bank, 'above': above_rows,
                    'confidence': 2 if bank else (1 if signed else 0)}
        return None

    def _accept_columns(self, columns):
        """Whether the columns of a table can be read (a country refuses a table it recognises but cannot read by
        raising a ``StatementFileError``)."""
        return columns.get('date') is not None

    def _columns(self, row):
        """:return: ({role: column index}, {index of a Dr/Cr column: 'amount' or 'balance'}) of a header row, or
        ({}, {}) when the row is not the header of a statement"""
        roles = self._roles()
        columns, sides = {}, {}
        for index, cell in enumerate(row):
            role = roles.get(self._column_key(cell))
            if role == 'side':
                # a Dr/Cr column tells the side of the amount, or of the balance, written just before it
                money = [key for key in ('amount', 'balance', 'debit', 'credit') if key in columns]
                last = max(money, key=lambda key: columns[key]) if money else 'amount'
                sides[index] = 'balance' if last == 'balance' else 'amount'
            elif role and role not in columns:
                columns[role] = index
        self._adapt_columns(columns)
        has_money = ('debit' in columns and 'credit' in columns) or 'amount' in columns
        if 'date' not in columns or 'label' not in columns or not has_money:
            return {}, {}
        return columns, sides

    def _adapt_columns(self, columns):
        """The value date as the date when there is no other one. A country may prefer another column."""
        if 'date' not in columns and 'value_date' in columns:
            columns['date'] = columns['value_date']

    # ------------------------------------------------------------------
    # The statement
    # ------------------------------------------------------------------

    def _statement(self, rows, layout):
        columns, header = layout['columns'], layout['header']
        info = self._read_details(layout['above'])
        transactions, summary = [], {}
        opening, closing = self.opening_words, self.closing_words
        for number, row in enumerate(rows[header + 1:], start=header + 2):
            if self._is_blank(row) or self._is_separator(row) or self._same_row(row, rows[header]):
                continue
            day = self._date(self._cell(row, columns['date']))
            label = ' '.join(self.text(self._cell(row, columns['label'])).split())
            label_key = self.key(label)
            if day is None or label_key.startswith(opening + closing):
                row_key = self.key(' '.join(self.text(cell) for cell in row))
                if label_key.startswith(opening) or row_key.startswith(opening):
                    if not transactions:
                        summary.setdefault('opening', self._row_balance(row, layout))
                        continue
                    # the summary below the table: Opening Balance, Dr Count, ... Closing Balance
                    self._read_summary(rows[number - 1:], summary)
                    break
                if label_key.startswith(closing) or row_key.startswith(closing):
                    summary.setdefault('closing', self._row_balance(row, layout))
                    self._read_summary(rows[number:], summary)
                    break
                if row_key.startswith(self.footer_words):
                    self._read_summary(rows[number - 1:], summary)
                    break
                if self._has_amount(row, columns):
                    raise StatementFileError(
                        'Row %s of the statement has an amount, but its date %r cannot be read.'
                        % (number, self.text(self._cell(row, columns['date']))))
                if label and transactions:
                    # a narration written on two rows
                    transactions[-1]['payment_ref'] += ' ' + label
                continue
            transaction = self._transaction(row, number, day, label, layout)
            if transaction:
                transactions.append(transaction)
        if not transactions:
            raise StatementFileError('The statement has a table of transactions, but no transaction was found in it.')
        transactions = self._in_order(transactions)
        return self._finish(transactions, info, summary, layout)

    def _transaction(self, row, number, day, label, layout):
        columns = layout['columns']
        amount = self._amount_of_row(row, number, layout)
        if amount is None:
            return None
        balance = self._balance_of_row(row, number, layout)
        ref = self._clean_ref(self.text(self._cell(row, columns.get('ref'))))
        value_date = self._date(self._cell(row, columns.get('value_date'))) \
            if columns.get('value_date') != columns['date'] else None
        transaction_id = self.text(self._cell(row, columns.get('transaction_id')))
        details = self.narration(label, layout['bank']) or {}
        ref = ref or details.get('cheque') or ''
        notes = [
            note for note in [
                value_date and value_date != day and 'Value date: %s' % value_date.isoformat(),
                ref and 'Cheque / reference: %s' % ref,
                details.get('ref') and '%s reference: %s' % (details.get('channel') or 'Bank', details['ref']),
                *self.notes(details),
                transaction_id and 'Transaction ID: %s' % transaction_id,
            ] if note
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
            'transaction_type': details.get('channel') or self.text(
                self._cell(row, columns.get('transaction_type'))) or None,
        }

    def _amount_of_row(self, row, number, layout):
        """:return: the amount of a row, negative for a withdrawal, or None when the row has no amount"""
        columns = layout['columns']
        if 'debit' in columns and 'credit' in columns:
            debit, _side = self._money(self._cell(row, columns['debit']), number)
            credit, _side = self._money(self._cell(row, columns['credit']), number)
            if debit is None and credit is None:
                return None
            if debit and credit:
                raise StatementFileError(
                    'Row %s of the statement has both a withdrawal and a deposit: the columns of the file could '
                    'not be told apart.' % number)
            return round(abs(credit or 0.0) - abs(debit or 0.0), 2) or None
        amount, side = self._money(self._cell(row, columns['amount']), number)
        if amount is None:
            return None
        side = self._side_column(row, layout, 'amount') or side
        if side == 'dr':
            amount = -abs(amount)
        elif side == 'cr':
            amount = abs(amount)
        return round(amount, 2) or None

    def _balance_of_row(self, row, number, layout):
        index = layout['columns'].get('balance')
        if index is None:
            return None
        balance, side = self._money(self._cell(row, index), number)
        if balance is None:
            return None
        side = self._side_column(row, layout, 'balance') or side
        # a debit balance is an overdraft
        return -abs(balance) if side == 'dr' else balance

    def _row_balance(self, row, layout):
        """the balance written on an opening or closing balance row: in the balance column, else the last
        amount"""
        try:
            balance = self._balance_of_row(row, 0, layout)
        except StatementFileError:
            balance = None
        if balance is not None:
            return balance
        for cell in reversed(row):
            try:
                amount, side = self._money(cell, 0)
            except StatementFileError:
                continue
            if amount is not None and not isinstance(cell, (datetime.date, datetime.datetime)):
                return -abs(amount) if side == 'dr' else amount
        return None

    def _side_column(self, row, layout, role):
        for index, side_of in layout['side_of'].items():
            if side_of == role:
                side = self.key(self._cell(row, index))
                if side in ('dr', 'd', 'debit', 'withdrawal'):
                    return 'dr'
                if side in ('cr', 'c', 'credit', 'deposit'):
                    return 'cr'
        return None

    def _in_order(self, transactions):
        """:return: the transactions oldest first: some banks write the newest first. The balances tell the
        order; without them, the dates do."""
        if len(transactions) < 2:
            return transactions
        reverse = transactions[::-1]
        if all(transaction['balance'] is not None for transaction in transactions):
            if self._chain_breaks(transactions) is None:
                return transactions
            if self._chain_breaks(reverse) is None:
                return reverse
            transaction = self._chain_breaks(transactions)
            raise StatementFileError(
                'The balance of row %s of the statement is not the balance of the row above plus its amount: the '
                'file may be incomplete, or its columns were not understood.' % transaction['row'])
        if transactions[0]['date'] > transactions[-1]['date']:
            return reverse
        return transactions

    def _chain_breaks(self, transactions):
        """:return: the first transaction whose balance does not follow from the one before, or None"""
        for previous, transaction in zip(transactions, transactions[1:]):
            if round(previous['balance'] + transaction['amount'] - transaction['balance'], 2):
                return transaction
        return None

    def _finish(self, transactions, info, summary, layout):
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
                    'The closing balance %.2f written in the statement is not the balance after its last '
                    'transaction (%.2f): the file may be incomplete.' % (closing, last['balance']))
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
            transaction['unique_import_id'] = self._unique_import_id(transaction)
        for transaction in transactions:
            for key in ('balance', 'transaction_id', 'row'):
                transaction.pop(key)
        account = info.get('account')
        period = '%s - %s' % (transactions[0]['date'].isoformat(), transactions[-1]['date'].isoformat())
        return {
            'name': ' '.join(part for part in (self.bank_name(bank), account, period) if part),
            'date': max(transaction['date'] for transaction in transactions),
            'balance_start': opening,
            'balance_end_real': closing,
            'currency_code': info.get('currency'),
            'account_number': account,
            'transactions': transactions,
            'match_by_content': not all(transaction['unique_import_id'] for transaction in transactions),
            self.statement_key: bank or 'other',
        }

    def _unique_import_id(self, transaction):
        """The balance after a transaction tells it apart from the other ones of its day with the same amount, and
        gives it the same identifier in the next download of an overlapping period, in Excel or in CSV."""
        if transaction['balance'] is None and not transaction['transaction_id']:
            return None
        parts = [self.country or 'BANK', transaction['date'].isoformat(), '%.2f' % transaction['amount']]
        if transaction['transaction_id']:
            parts.append(transaction['transaction_id'])
        if transaction['balance'] is not None:
            parts.append('%.2f' % transaction['balance'])
        return ':'.join(parts)

    # ------------------------------------------------------------------
    # The rows around the table
    # ------------------------------------------------------------------

    def _read_details(self, rows):
        """:return: {'account', 'currency', 'opening'} found in the rows above the table: the IBAN is the account
        when the bank writes it, else the account number"""
        info = {}
        lines = [[self.text(cell) for cell in row if self.text(cell)] for row in rows]
        iban = self._find_iban(rows)
        if iban:
            info['account'] = iban
        for cells in lines:
            line = ' '.join(cells)
            if not line:
                continue
            if 'account' not in info and self.account_words.search(line):
                account = self._account_number(line)
                if account:
                    info['account'] = account
            if 'currency' not in info:
                match = CURRENCY.search(line)
                if match and match[1].upper() not in ('THE',):
                    info['currency'] = match[1].upper()
            key = self.key(line)
            if 'opening' not in info and (key.startswith(self.opening_words) or key.startswith('balanceason')
                                          or key.startswith('balanceasof')):
                amount = self._last_amount(cells)
                match = TRAILING_AMOUNT.search(line) if amount is None else None
                if match:
                    amount = float(match[1].replace(',', ''))
                    amount = -abs(amount) if (match[2] or '').upper() == 'DR' else amount
                if amount is not None:
                    info['opening'] = amount
        if 'account' not in info:
            # "Statement of Account - NAME - CUR - 1012345678901": a long number on a line of its own
            for cells in lines:
                line = ' '.join(cells)
                if not self.statement_words.search(line):
                    continue
                account = self._account_number(line, digits=9)
                if account:
                    info['account'] = account
                    break
        return info

    def _iban_pattern(self):
        if not self.country or not self.iban_length:
            return None
        return re.compile(r'(?<![A-Za-z0-9])%s\s?(\d{2})\s?((?:[0-9A-Z]\s?){%d})(?![0-9A-Z])'
                          % (self.country, self.iban_length - 4), re.IGNORECASE)

    def _find_iban(self, rows):
        """:return: the first IBAN of the country written in the rows (without spaces, upper case), or None"""
        pattern = self._iban_pattern()
        if pattern is None:
            return None
        for row in rows:
            for cell in row:
                match = pattern.search(self.text(cell))
                if match:
                    return (self.country + match[1] + match[2]).replace(' ', '').upper()
        return None

    def _account_number(self, line, digits=4):
        found = []
        for candidate in ACCOUNT_NUMBER.findall(line):
            count = sum(char.isdigit() for char in candidate)
            if count >= digits and not self._date(candidate):
                found.append((count, len(candidate), candidate.upper().replace('*', 'X')))
        if not found:
            return None
        return max(found)[2]

    def _last_amount(self, cells):
        for cell in reversed(cells):
            try:
                amount, side = self._money(cell, 0)
            except StatementFileError:
                continue
            if amount is not None and not self._date(cell):
                return -abs(amount) if side == 'dr' else amount
        return None

    def _read_summary(self, rows, summary):
        """The summary below the table: a row of titles (Opening Balance ... Closing Bal) above a row of amounts,
        or an opening or a closing balance with its amount on one row."""
        for index, row in enumerate(rows):
            keys = [self.key(cell) for cell in row]
            titles = {
                name: position for position, key in enumerate(keys) for name, starts in (
                    ('opening', self.opening_words), ('closing', self.closing_words)) if key.startswith(starts)
            }
            if not titles:
                continue
            amounts = [(position, self._quiet_money(cell)) for position, cell in enumerate(row)]
            amounts = [(position, value) for position, value in amounts if value is not None]
            if amounts and len(titles) == 1:
                summary.setdefault(next(iter(titles)), amounts[-1][1])
                continue
            below = next((line for line in rows[index + 1:] if not self._is_blank(line)), None)
            if below is None:
                continue
            for name, position in titles.items():
                value = self._quiet_money(self._cell(below, position))
                if value is not None:
                    summary.setdefault(name, value)

    def _quiet_money(self, value):
        if isinstance(value, (datetime.date, datetime.datetime)):
            return None
        try:
            amount, side = self._money(value, 0)
        except StatementFileError:
            return None
        if amount is None:
            return None
        return -abs(amount) if side == 'dr' else amount

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------

    def _cell(self, row, index):
        if index is None or index < 0 or index >= len(row):
            return None
        return row[index]

    def _is_blank(self, row):
        return all(not self.text(cell) for cell in row)

    def _is_separator(self, row):
        text = ''.join(self.text(cell) for cell in row)
        return bool(text) and not text.strip('*-=_. ')

    def _same_row(self, row, header):
        """the header of the table repeated on each page"""
        return [self._column_key(cell) for cell in row if self.text(cell)] == \
            [self._column_key(cell) for cell in header if self.text(cell)]

    def _has_amount(self, row, columns):
        return any(self._quiet_money(self._cell(row, columns.get(role))) for role in ('debit', 'credit', 'amount'))

    def _date(self, value):
        """:return: the date of a cell, written day first, or None"""
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return None
        text = TIME.sub('', self.text(value))
        if not text or len(text) > 20:
            return None
        try:
            match = NUMERIC_DATE.match(text)
            if match:
                return datetime.date(self.year(match[3]), int(match[2]), int(match[1]))
            match = NAMED_DATE.match(text)
            if match and match[2].lower() in MONTHS:
                return datetime.date(self.year(match[3]), MONTHS[match[2].lower()], int(match[1]))
            match = ISO_DATE.match(text)
            if match:
                return datetime.date(self.year(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            return None
        return None

    def _money(self, value, number):
        """:return: (the amount of a cell, 'dr' or 'cr' when written after it, or None); (None, None) when
        empty"""
        if value is None or isinstance(value, bool):
            return None, None
        if isinstance(value, (int, float)):
            return float(value), None
        if isinstance(value, (datetime.date, datetime.datetime)):
            raise StatementFileError('Row %s of the statement has a date where an amount is expected.' % number)
        text = self.text(value)
        if text in ('', '-', '--', '0', '0.00', '.00', 'NA', 'N/A', 'nil', 'Nil'):
            return (0.0 if text.startswith('0') or text == '.00' else None), None
        side = None
        match = SIDE.search(text)
        if match and match.start() > 0:
            side = 'dr' if (match[1] or match[2]).upper().startswith('D') else 'cr'
            text = text[:match.start()]
        marks = '|'.join([re.escape(code) for code in self.currencies] + list(self.currency_marks))
        if marks:
            text = re.sub(r'(?i)^(%s)\s*' % marks, '', text.strip())
            if self.strip_trailing_currency:
                text = re.sub(r'(?i)\s*(%s)$' % marks, '', text)
        text = text.replace(',', '').replace(' ', '')
        negative = False
        if text.startswith('(') and text.endswith(')'):
            negative, text = True, text[1:-1]
        if text.endswith('-'):
            negative, text = True, text[:-1]
        text = text.lstrip('+')
        if not AMOUNT.match(text):
            raise StatementFileError('Row %s of the statement: %r is not an amount.' % (number, self.text(value)))
        amount = float(text)
        return (-amount if negative else amount), side

    def _clean_ref(self, ref):
        """the cheque or reference number, without the zeros some banks write when there is none"""
        if not ref or not ref.strip('0- .'):
            return ''
        return ref

    # ------------------------------------------------------------------
    # The journal of a statement
    # ------------------------------------------------------------------

    def match_journal(self, statement, journals):
        """:return: the journal of ``journals`` whose bank account is the account of the statement, when the
        exact match of the import found none: the IBAN of the file and the account number of the journal (or the
        other way round), the number written with or without the leading zeros, or masked but for its last digits
        (XXXXXXXX1234, at least 4 digits: the only journal ending with them). A full IBAN of the file never
        matches another IBAN with the same account digits."""
        empty = journals.browse()
        country = self.country
        prefix_length = 4 + self.iban_bank_length
        number = re.sub(r'[^0-9A-Z]', '', (statement.get('account_number') or '').upper().replace('*', 'X'))
        is_iban = bool(country and self.iban_length) and number.startswith(country) \
            and len(number) == self.iban_length
        full_iban = is_iban and 'X' not in number
        if is_iban:
            number = number[prefix_length:]
        plain = number.replace('X', '')
        if not plain or not plain.isalnum():
            return empty

        def account_part(journal):
            sanitized = (journal.bank_account_id.sanitized_account_number or '').upper()
            if country and self.iban_length and sanitized.startswith(country) and len(sanitized) == self.iban_length:
                if full_iban:
                    return ''
                sanitized = sanitized[prefix_length:]
            return sanitized.lstrip('0') if sanitized.isalnum() else ''

        if 'X' in number:
            suffix = number.rsplit('X', 1)[1]
            if len(suffix) < 4:
                return empty
            matching = journals.filtered(lambda journal: account_part(journal).endswith(suffix))
        else:
            matching = journals.filtered(
                lambda journal: account_part(journal) and account_part(journal) == number.lstrip('0'))
        return matching if len(matching) == 1 else empty

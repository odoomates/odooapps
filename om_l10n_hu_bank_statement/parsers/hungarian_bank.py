"""The statement files of Hungarian banks whose layout is published.

* OTP, OTPdirekt Electra Terminal (export and import files, chapters 15 and 16): the traditional, the modified and the
  DOS layouts, text files without a header whose fields are separated by semicolons, and the fixed-length "09B" layout;
* CIB, query terminal (file formats of 3 April 2024, chapter 1.6.1): the SAP and SAP2 statements.

Every layout has the number of the account, so each account goes to its journal, and the files are told by their
content. The balance after each transaction (OTP), the totals of the file (OTP 09B) and the opening and closing balances
(CIB) are checked: a file that does not add up is refused. MT940 and CAMT.053, which these banks also give, are read by
the bank statement import itself.
"""
import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

ACCOUNT = r'\d{8}-?\d{8}(?:-?\d{8})?'
TRADITIONAL = ('account', 'side', 'amount', 'currency', 'date', 'value_date', 'balance', 'other_account', 'other_name',
               'memo1', 'memo2', 'memo3', 'type', 'ref')
DOS = ('date', 'value_date', 'side', 'amount', 'currency', 'balance', 'account', 'other_account', 'other_name', 'memo1',
       'memo2', 'memo3', 'type', 'ref')
MODIFIED = ('number', 'account', 'date', 'value_date', 'side', 'amount', 'currency', 'balance', 'other_account',
            'other_name', 'memo1', 'memo2', 'memo3', 'type', 'ref')
LAYOUTS = (
    (re.compile(r'^"?%s"?;"?[TJ]"?;' % ACCOUNT), TRADITIONAL),
    (re.compile(r'^"?\d{8}"?;"?\d{8}"?;"?[TJ]"?;'), DOS),
    (re.compile(r'^"?\d{1,15}"?;"?%s"?;"?\d{8}"?;"?\d{8}"?;"?[TJ]"?;' % ACCOUNT), MODIFIED),
)
# the first record of the 09B layout: account, date, number of the statement, currency, zeros
FIXED_FIRST = re.compile(r'^01[\d -]{24}\d{8}[\d ]{3}[A-Z]{3}0{20}')
FIXED_LENGTH = 288
# 02 records: {field: (start, end)}, from 0
FIXED_FIELDS = {
    'account': (2, 26), 'side': (26, 27), 'amount': (27, 42), 'currency': (42, 45), 'date': (45, 53),
    'value_date': (53, 61), 'balance': (61, 76), 'other_account': (76, 100), 'other_name': (100, 132),
    'memo1': (132, 164), 'memo2': (164, 196), 'memo3': (196, 228), 'type': (228, 264), 'ref': (264, 287),
}
# the header of a CIB statement: account in two parts, number, date, currency and four amounts without a separator
CIB_FIRST = re.compile(r'^\d{0,12};[\d-]{0,24};\d{1,4};\d{8};[A-Z]{3}(?:;\d{3,18}-?){4};')


def parse(data, filename, options=None):
    """See ``om_account_bank_statement_import.parsers``."""
    text = _decode(data) if isinstance(data, (bytes, bytearray)) else data
    lines = [line for line in (text or '').lstrip('﻿').replace('\x1a', '').splitlines() if line.strip()]
    if not lines:
        return None
    if FIXED_FIRST.match(lines[0]):
        return _parse_fixed(lines)
    if CIB_FIRST.match(lines[0]):
        return _parse_cib(lines)
    for pattern, fields in LAYOUTS:
        if pattern.match(lines[0]):
            return _parse_otp(lines, fields)
    return None


def account_digits(number):
    """The 24 digits of a Hungarian account number, written with or without hyphens, with 16 or 24 digits or as an
    IBAN; an empty text for anything else."""
    text = re.sub(r'[^0-9A-Z]', '', (number or '').upper())
    if re.fullmatch(r'HU\d{26}', text):
        text = text[4:]
    return text.ljust(24, '0') if re.fullmatch(r'\d{16}|\d{24}', text) else ''


def _decode(data):
    for encoding in ('utf-8-sig', 'cp1250'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('iso-8859-2', errors='replace')


def _date(text, number):
    try:
        return datetime.strptime(text.strip(), '%Y%m%d').date()
    except ValueError:
        raise StatementFileError('Line %s: %r is not a date written YYYYMMDD.' % (number, text)) from None


def _amount(text, number):
    cleaned = (text or '').replace(' ', '').replace('\xa0', '').replace(',', '.')
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        amount = None
    if amount is None or not amount.is_finite():
        raise StatementFileError('Line %s: %r is not an amount.' % (number, text))
    return amount


# ----------------------------------------------------------------------
# OTP
# ----------------------------------------------------------------------

def _parse_otp(lines, fields):
    records = []
    for number, row in enumerate(csv.reader(io.StringIO('\n'.join(lines)), delimiter=';'), start=1):
        # a semicolon at the end of the lines gives one more, empty, field
        if len(row) < len(fields) - 1 or any(cell.strip() for cell in row[len(fields):]):
            raise StatementFileError('Line %s has %s fields, %s were expected.' % (number, len(row), len(fields)))
        records.append((number, dict(zip(fields, (cell.strip() for cell in row), strict=False))))
    return _otp_statements(records)


def _parse_fixed(lines):
    records, start = [], None
    statements = []
    for number, line in enumerate(lines, start=1):
        kind = line[:2]
        if kind == '01':
            start, records = line, []
        elif kind == '02' and start:
            line = line.ljust(FIXED_LENGTH)
            records.append((number, {field: line[begin:end].strip() for field, (begin, end) in FIXED_FIELDS.items()}))
        elif kind == '03' and start:
            found = _otp_statements(records)
            amounts = [transaction['amount'] for statement in found for transaction in statement['transactions']]
            credit, debit = _amount(line[2:17], number), _amount(line[17:32], number)
            count = line[32:39].strip()
            if (not count.isdigit() or int(count) != len(amounts)
                    or abs(sum(amount for amount in amounts if amount > 0) - float(credit)) > 0.005
                    or abs(-sum(amount for amount in amounts if amount < 0) - float(debit)) > 0.005):
                raise StatementFileError(
                    'Line %s: the totals of the file are not those of its transactions, the file may be incomplete.'
                    % number)
            for statement in found:
                statement['name'] = '%s/%s' % (start[34:37].strip(), start[26:30])
            statements += found
            start = None
        else:
            raise StatementFileError('Line %s starts with %r: 01, 02 or 03 was expected.' % (number, kind))
    if start:
        raise StatementFileError('The file has no totals (03) at its end: it may be incomplete.')
    return statements


def _otp_statements(records):
    """One statement per account and currency, in the order of the file."""
    groups = {}
    for number, record in records:
        groups.setdefault((account_digits(record['account']) or record['account'], record['currency']), []).append(
            (number, record))
    statements = []
    for (account, currency), rows in groups.items():
        # some layouts have whole amounts, for HUF accounts; a whole amount of another currency could be in cents
        if currency != 'HUF' and not any(re.search(r'[.,]', record['amount']) for _number, record in rows):
            raise StatementFileError(
                'The amounts in %s have no decimals in this layout: export the statement in another one (CAMT, MT940 '
                'or '
                'the modified OTP layout).' % currency)
        transactions = [_otp_transaction(number, record) for number, record in rows]
        statement = {
            'name': None, 'account_number': rows[0][1]['account'], 'hu_account': account, 'currency_code': currency,
            'date': max(transaction['date'] for transaction in transactions), 'match_by_content': True,
            'transactions': transactions, 'balance_start': None, 'balance_end_real': None,
        }
        balances = [_amount(record['balance'] or '0', number) for number, record in rows]
        # the traditional layout always has 0.00
        if any(balances):
            opening, closing = _otp_balances(rows, balances, transactions)
            statement.update(balance_start=float(opening), balance_end_real=float(closing))
        statements.append(statement)
    return statements


def _otp_balances(rows, balances, transactions):
    """The opening and closing balances, from the balance after each transaction; the file may have the last
    transaction first."""
    amounts = [Decimal(str(transaction['amount'])) for transaction in transactions]
    for step in (1, -1):
        if step == -1:
            transactions.reverse()
        ordered, values = balances[::step], amounts[::step]
        if all(before + value == after for before, value, after in zip(ordered, values[1:], ordered[1:], strict=False)):
            return ordered[0] - values[0], ordered[-1]
    for index in range(1, len(rows)):
        if balances[index - 1] + amounts[index] != balances[index]:
            raise StatementFileError(
                'Line %s: the balance %s is not the balance before it plus the transaction, the file may be incomplete.'
                % (rows[index][0], balances[index]))
    raise StatementFileError('The balances of the file do not follow each other.')


def _otp_transaction(number, record):
    side = record['side']
    amount = _amount(record['amount'], number)
    if side not in ('T', 'J') or (side == 'J' and amount < 0):
        raise StatementFileError('Line %s: the amount %s and its side %r do not agree.' % (number, amount, side))
    memo = ' '.join(record.get(key) for key in ('memo1', 'memo2', 'memo3') if record.get(key))
    value_date = record.get('value_date')
    return {
        'date': _date(record['date'], number),
        'amount': float(-abs(amount) if side == 'T' else amount),
        'payment_ref': memo or record.get('type') or record.get('other_name') or '/',
        'partner_name': record.get('other_name') or None,
        'account_number': record.get('other_account') or None,
        'ref': record.get('ref') or None,
        'transaction_type': record.get('type') or None,
        'narration': _value_date_note(value_date, record['date'], number),
    }


def _value_date_note(value_date, booking_date, number):
    if not value_date or value_date == booking_date:
        return None
    return 'Value date: %s' % _date(value_date, number)


# ----------------------------------------------------------------------
# CIB
# ----------------------------------------------------------------------

def _cib_amount(text, number):
    """Two decimals without a separator, the minus sign after the digits."""
    match = re.fullmatch(r'(\d{3,18})(-?)', (text or '').strip())
    if not match:
        raise StatementFileError('Line %s: %r is not an amount with two decimals.' % (number, text))
    amount = Decimal(match.group(1)) / 100
    return -amount if match.group(2) else amount


def _parse_cib(lines):
    rows = [[cell.strip() for cell in row] for row in csv.reader(
        io.StringIO('\n'.join(lines)), delimiter=';', quoting=csv.QUOTE_NONE)]
    header = rows[0]
    account = header[0] + header[1]
    opening, closing = _cib_amount(header[5], 1), _cib_amount(header[8], 1)
    transactions = []
    for number, row in enumerate(rows[1:], start=2):
        if len(row) < 34 or row[0] + row[1] != account:
            raise StatementFileError('Line %s is not a transaction of the account %s.' % (number, account))
        transactions.append(_cib_transaction(number, row))
    count = header[17] if len(header) > 17 else ''
    if count.isdigit() and int(count) != len(transactions):
        raise StatementFileError('The file has %s transactions, its first line says %s.' % (len(transactions), count))
    if opening + sum(Decimal(str(transaction['amount'])) for transaction in transactions) != closing:
        raise StatementFileError(
            'The opening balance %s plus the transactions is not the closing balance %s: the file may be incomplete.'
            % (opening, closing))
    return [{
        'name': '%s/%s' % (header[2], header[3][:4]), 'date': _date(header[3], 1), 'currency_code': header[4],
        'account_number': '%s-%s' % (header[0], header[1]), 'hu_account': account_digits(account) or account,
        'balance_start': float(opening), 'balance_end_real': float(closing), 'match_by_content': True,
        'transactions': transactions,
    }]


def _cib_transaction(number, row):
    # fields 17 to 22: the 140 characters of the message, cut every 27 characters
    memo = ' '.join(''.join(cell.ljust(27) for cell in row[16:22]).split())
    transaction = {
        'date': _date(row[13], number),
        'amount': float(_cib_amount(row[10], number)),
        'payment_ref': memo or row[5] or ''.join(row[29:31]) or '/',
        'partner_name': ' '.join(''.join(cell.ljust(27) for cell in row[29:31]).split()) or None,
        'account_number': row[32] or None,
        'ref': row[4] or None,
        'transaction_type': row[33] or None,
        'narration': _value_date_note(row[3], row[13], number),
    }
    if len(row) > 36 and row[35] and row[36]:
        transaction.update(foreign_currency_code=row[35], amount_currency=float(_cib_amount(row[36], number)))
    return transaction

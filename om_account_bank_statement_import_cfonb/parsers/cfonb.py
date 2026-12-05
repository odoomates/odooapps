"""CFONB 120, the "relevé de compte sur 120 caractères" of the French banks.

Every record is 120 characters long, its first two give its kind:

* ``01``: the old balance of an account on a day, the start of a statement;
* ``04``: a movement of that account;
* ``05``: a complement of the movement above it (a qualifier and 70 characters of information);
* ``07``: the new balance of the account, the end of the statement.

A file may hold several accounts and several days, each day of each account between its ``01`` and its
``07``. The positions of the zones (1-based, as written in the specification of the CFONB)::

    1-2     record code              01, 04, 05, 07
    3-7     bank code
    8-11    internal operation code  04, 05
    12-16   branch code
    17-19   currency code            ISO 4217
    20      number of decimals       of the amounts of the record
    22-32   account number
    33-34   interbank operation code 04, 05
    35-40   date                     DDMMYY: the balance date (01, 07) or the booking date (04, 05)
    43-48   value date               04
    49-79   label                    04
    82-88   entry number             04
    91-104  amount                   01, 04, 07: digits, the last one carrying the sign
    105-120 reference                04
    46-48   qualifier                05
    49-118  complementary information 05

The last character of an amount gives its last digit and its sign: ``{`` and ``A`` to ``I`` are 0 to 9
for a credit (positive), ``}`` and ``J`` to ``R`` are 0 to 9 for a debit (negative).
"""

import re
from datetime import date

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

RECORD_LENGTH = 120
RECORD_CODES = ('01', '04', '05', '07')

# the first record of a file: an old balance, with its bank, branch, currency, decimals and date
FIRST_RECORD = re.compile(r'^01\d{5}.{4}[0-9A-Z ]{5}[A-Z]{3}\d.[0-9A-Z ]{11}..\d{6}')

POSITIVE = '{ABCDEFGHI'
NEGATIVE = '}JKLMNOPQR'

# the qualifiers of the complements that continue the label of the movement
LABEL_QUALIFIERS = ('LIB', 'LCC', 'LC2', 'LCS')
# the name of the payer and of the beneficiary of a movement
PAYER, BENEFICIARY = 'NPY', 'NBE'
# the reference given by the customer who ordered the payment
CUSTOMER_REFERENCE = 'RCN'


def parse(data, filename, options=None):
    """ See ``parsers/__init__.py``. """
    text = _decode(data) if isinstance(data, (bytes, bytearray)) else data
    records = _records(text)
    if not records:
        return None
    return _statements(records)


# -------------------------------------------------------------------------
# Records
# -------------------------------------------------------------------------

def _records(text):
    """ :return: the (line number, record) of the file, each record padded to 120 characters, or None when the
    file is not a CFONB 120 file """
    text = (text or '').lstrip('﻿').replace('\x1a', '')
    lines = [line for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n')]
    lines = [line for line in lines if line.strip()]
    if not lines or not FIRST_RECORD.match(lines[0]):
        return None
    if len(lines) == 1 and len(lines[0].rstrip()) > RECORD_LENGTH:
        # a file without line breaks: one record every 120 characters
        content = lines[0].rstrip()
        lines = [content[index:index + RECORD_LENGTH] for index in range(0, len(content), RECORD_LENGTH)]
    records = []
    for number, line in enumerate(lines, start=1):
        if len(line) > RECORD_LENGTH:
            if line[RECORD_LENGTH:].strip():
                raise StatementFileError(
                    'Line %s of the CFONB file has %s characters: a CFONB 120 line has 120.'
                    % (number, len(line.rstrip())))
            line = line[:RECORD_LENGTH]
        line = line.ljust(RECORD_LENGTH)
        if line[:2] not in RECORD_CODES:
            raise StatementFileError(
                'Line %s of the CFONB file starts with %r: a CFONB 120 record starts with 01, 04, 05 or 07.'
                % (number, line[:2]))
        records.append((number, line))
    return records


def _statements(records):
    """ :return: one statement per account and per run of days whose balances follow each other """
    statements = []
    last_by_account = {}
    block = None
    movement = None
    for number, record in records:
        code = record[:2]
        if code == '01':
            if block is not None:
                raise StatementFileError(
                    'Line %s of the CFONB file opens a statement before the new balance (07) of the one above.'
                    % number)
            block = _new_block(number, record)
            movement = None
            continue
        if block is None:
            raise StatementFileError(
                'Line %s of the CFONB file comes before the old balance (01) of its account.' % number)
        if _account_key(record) != block['account_key']:
            raise StatementFileError(
                'Line %s of the CFONB file is of another account than the old balance (01) of line %s.'
                % (number, block['line']))
        if code == '04':
            movement = _movement(number, record, block)
            block['transactions'].append(movement)
        elif code == '05':
            if movement is None:
                raise StatementFileError(
                    'Line %s of the CFONB file is a complement (05) without a movement (04) above it.' % number)
            _complement(record, movement)
        else:  # '07'
            block['balance_end_real'] = _amount(record, number)
            block['date_end'] = _date(record[34:40], number)
            _add_block(statements, last_by_account, block)
            block = movement = None
    if block is not None:
        raise StatementFileError(
            'The statement opened at line %s of the CFONB file has no new balance (07).' % block['line'])
    accounts = len({statement['rib'] for statement in statements})
    for statement in statements:
        _finish_statement(statement)
        statement['accounts_in_file'] = accounts
    return statements


def _new_block(number, record):
    bank, branch, account = record[2:7], record[11:16], record[21:32]
    return {
        'line': number,
        'account_key': _account_key(record),
        'rib': ''.join(part.strip() for part in (bank, branch, account)).upper(),
        'display_account': ' '.join(part.strip() for part in (bank, branch, account) if part.strip()),
        'currency_code': record[16:19].strip() or None,
        'balance_start': _amount(record, number),
        'date_start': _date(record[34:40], number),
        'balance_end_real': None,
        'date_end': None,
        'transactions': [],
    }


def _account_key(record):
    """ bank, branch, currency and account of a record """
    return record[2:7], record[11:16], record[16:19], record[21:32]


def _add_block(statements, last_by_account, block):
    """ Add the days of an account to its statement when they follow it: same balance and later date, and the
    statement balances, so that a day that does not balance stays alone and is named by the error. """
    previous = last_by_account.get(block['account_key'])
    if (previous is not None and _balances(previous) and _balances(block)
            and round(previous['balance_end_real'] - block['balance_start'], 6) == 0
            and block['date_start'] >= previous['date_end']):
        previous['transactions'] += block['transactions']
        previous['balance_end_real'] = block['balance_end_real']
        previous['date_end'] = block['date_end']
        return
    statements.append(block)
    last_by_account[block['account_key']] = block


def _balances(block):
    movements = sum(line['amount'] for line in block['transactions'])
    return round(block['balance_start'] + movements - block['balance_end_real'], 6) == 0


def _finish_statement(block):
    date_start, date_end = block.pop('date_start'), block.pop('date_end')
    period = date_end.isoformat() if date_start == date_end else '%s - %s' % (date_start, date_end)
    block.update({
        'name': 'CFONB %s %s' % (block['display_account'], period),
        'date': date_end,
        'account_number': block['rib'],
    })
    for key in ('line', 'account_key'):
        block.pop(key)


def _movement(number, record, block):
    label = ' '.join(record[48:79].split())
    reference = record[104:120].strip()
    booking_date = _date(record[34:40], number)
    # the account, the date and the position of the movement among those of that date in the statement of the
    # bank tell two movements apart, and give a movement sent again in a later file the same identifier
    position = 1 + sum(1 for line in block['transactions'] if line['date'] == booking_date)
    unique_import_id = '-'.join(part for part in (
        'CFONB', block['rib'], booking_date.strftime('%Y%m%d'), record[81:88].strip(), str(position),
        record[90:104].strip(),
    ) if part)
    return {
        'date': booking_date,
        'payment_ref': label or reference or '/',
        'amount': _amount(record, number),
        'unique_import_id': unique_import_id,
        'partner_name': None,
        'account_number': None,
        'ref': reference or None,
        'narration': None,
        'transaction_type': record[32:34].strip() or None,
    }


def _complement(record, movement):
    """ A ``05`` complement: added to the label when it continues it, to the notes always. """
    qualifier = record[45:48].strip().upper()
    information = ' '.join(record[48:118].split())
    if not information:
        return
    if qualifier in LABEL_QUALIFIERS:
        label = movement['payment_ref']
        movement['payment_ref'] = information if label == '/' else '%s %s' % (label, information)
    elif qualifier in (PAYER, BENEFICIARY):
        # the payer of a credit, the beneficiary of a debit
        wanted = PAYER if movement['amount'] >= 0 else BENEFICIARY
        if qualifier == wanted or not movement['partner_name']:
            movement['partner_name'] = information
    elif qualifier == CUSTOMER_REFERENCE and not movement['ref']:
        movement['ref'] = information
    note = '%s %s' % (qualifier, information) if qualifier else information
    movement['narration'] = '%s\n%s' % (movement['narration'], note) if movement['narration'] else note


# -------------------------------------------------------------------------
# Zones
# -------------------------------------------------------------------------

def _amount(record, number):
    decimals, zone = record[19], record[90:104].strip()
    if not decimals.isdigit():
        raise StatementFileError(
            'Line %s of the CFONB file: the number of decimals %r is not a digit.' % (number, decimals))
    if not zone:
        raise StatementFileError('Line %s of the CFONB file has no amount.' % number)
    digits, last = zone[:-1], zone[-1]
    if last in POSITIVE:
        sign, last_digit = 1, POSITIVE.index(last)
    elif last in NEGATIVE:
        sign, last_digit = -1, NEGATIVE.index(last)
    elif last.isdigit():  # some banks write the last digit itself for a credit
        sign, last_digit = 1, int(last)
    else:
        raise StatementFileError('Line %s of the CFONB file: the amount %r cannot be read.' % (number, zone))
    if digits and not digits.isdigit():
        raise StatementFileError('Line %s of the CFONB file: the amount %r cannot be read.' % (number, zone))
    return sign * int('%s%s' % (digits, last_digit)) / 10 ** int(decimals)


def _date(text, number):
    try:
        day, month, year = int(text[:2]), int(text[2:4]), int(text[4:6])
        return date(2000 + year if year < 70 else 1900 + year, month, day)
    except ValueError:
        raise StatementFileError(
            'Line %s of the CFONB file: the date %r is not a date written DDMMYY.' % (number, text)) from None


def _decode(data):
    """ The French banks write their files in Latin-1 or Windows-1252, some in UTF-8. """
    for encoding in ('utf-8', 'cp1252'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('latin-1')

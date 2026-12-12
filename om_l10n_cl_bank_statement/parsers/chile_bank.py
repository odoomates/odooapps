"""The statements (cartolas) downloaded from the online banking of the Chilean banks, in Excel (.xls, .xlsx), CSV
or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``): this reader adds the Chilean banks (``banks.py``: their names, the layout of the table
of the banks whose file does not name them, the Spanish names of the columns), the way the Chilean files write
dates (20261209 as a number, 09-12-2026) and amounts (1.250.000, $ 1.250.000), the account written below its
title (CUENTA / 99-99999-9), the summary of the period below the table (RESUMEN DEL PERIODO: the totals of the
debits and the credits, which must agree with the lines, then SALDO INICIAL and SALDO FINAL), and the descriptions
of the transfers, payments and fees (``narration.py``).

The cartola of Banco BICE has no balance column: its opening and closing balances come from the summary below the
table. The DOCUMENTO of a line is its reference and, when the bank writes it, its identifier: a line already
imported is found by it, and by its date, amount and description, also for the lines without a DOCUMENTO (fees,
card movements) and those imported before. The CODIGO is optional and never part of the identity of a line.

A file of another bank is read when it has a balance column (Saldo) and shows it is Chilean (CLP, pesos chilenos
or a RUT in the rows above the table or in the names of its columns); other files are left to the readers of the
other countries and to the other formats.
"""
import datetime
import re
import unicodedata

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError
from odoo.addons.om_account_bank_statement_import.parsers.bank_table import (
    AMOUNT,
    NUMERIC_DATE,
    SIDE,
    BankTableReader,
)

from . import banks, narration

# a RUT: 76.123.456-7, 76123456-7, 9.876.543-K
RUT = re.compile(r'(?<![\d.])\d{1,2}\.?\d{3}\.?\d{3}-[\dkK](?![\dA-Za-z])')
PESOS = re.compile(r'(?i)\b(?:CLP|pesos?\s+chilenos?)\b')
CURRENCY = re.compile(
    r'(?i)\b(?:moneda|divisa|currency)\s*[:;\-]?\s*(CLP|USD|EUR|pesos?(?:\s+chilenos?)?|d[oó]lar(?:es)?)')
# an account number: digits with or without dashes, maybe masked with X or *
ACCOUNT = re.compile(r'(?<![\w.\-/])([0-9Xx*][0-9Xx*\-]{4,26}[0-9Xx*])(?![\w.\-/])')
# the title of the account number written in the cell before it or above it
ACCOUNT_TITLES = (
    'cuenta', 'ncuenta', 'nrocuenta', 'nodecuenta', 'ndecuenta', 'numerocuenta', 'numerodecuenta', 'cuentan',
    'cuentanro', 'cuentacorrienten', 'cuentacorrientenro', 'ctacte', 'nctacte', 'cuentacorriente',
)
# the totals of the summary of the period
DEBIT_TOTALS = ('totalcargos', 'totaldecargos', 'totalcargo', 'totaldebitos', 'totalgirosycargos')
CREDIT_TOTALS = ('totalabonos', 'totaldeabonos', 'totalabono', 'totalcreditos', 'totaldepositosyabonos')


def number(text):
    """An amount written 1.250.000 or 1.250.000,50 (Chilean) or 1,250,000.50: when both signs are used, the last
    one is the decimal sign; when one is used, it is the decimal sign only with one or two digits after it, and a
    thousands sign otherwise (1.250 is one thousand two hundred and fifty pesos). :raise ValueError: not an
    amount"""
    text = text.strip()
    if ',' in text and '.' in text:
        decimal = ',' if text.rfind(',') > text.rfind('.') else '.'
        text = text.replace('.' if decimal == ',' else ',', '').replace(decimal, '.')
    else:
        for sign in (',', '.'):
            if sign in text:
                head, _sign, tail = text.rpartition(sign)
                if text.count(sign) == 1 and 1 <= len(tail) <= 2:
                    text = head + '.' + tail
                else:
                    text = text.replace(sign, '')
    if not AMOUNT.match(text):
        raise ValueError(text)
    return float(text)


class ChileReader(BankTableReader):
    country = 'CL'
    statement_key = 'om_cl_bank'
    currencies = ('CLP',)
    currency_marks = (r'\$', r'clp')
    ROLE_OF_COLUMN = banks.ROLE_OF_COLUMN
    column_suffixes = ('clp', 'pesos')
    # Spanish columns only: an English table is left to the readers of the other countries
    common_columns = False
    opening_words = ('saldoinicial', 'saldoanterior', 'saldoinicialdelperiodo', 'saldocontableinicial',
                     *BankTableReader.opening_words)
    closing_words = ('saldofinal', 'saldofinaldelperiodo', 'saldocontablefinal', *BankTableReader.closing_words)
    footer_words = (
        'resumendelperiodo', 'resumen', 'lineasobregiro', 'lineadesobregiro', 'lineadecredito', *DEBIT_TOTALS,
        *CREDIT_TOTALS, 'informacionreferencial', 'informacionsujeta', 'totales', *BankTableReader.footer_words,
    )
    account_words = re.compile(r'(?i)\b(?:cuenta|cta|account|a/?c)\b')
    statement_words = re.compile(r'(?i)cartola|estado\s+de\s+cuenta|movimientos|statement')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank in banks.BANKS else 'Bank'

    def narration(self, label, bank):
        return narration.parse(label)

    def notes(self, details):
        return [details.get('iban') and 'Account: %s' % details['iban']]

    def in_currency(self, text):
        """the peso, or a RUT: the file is Chilean"""
        return bool(PESOS.search(text) or RUT.search(text))

    def key(self, value):
        """the name of a column, or a text, in lower case without accents, spaces nor punctuation"""
        text = unicodedata.normalize('NFKD', self.text(value).lower())
        return re.sub(r'[^a-z0-9]', '', ''.join(char for char in text if not unicodedata.combining(char)))

    # ------------------------------------------------------------------
    # The layout: the banks whose file does not name them
    # ------------------------------------------------------------------

    def _find_layout(self, rows, filename):
        layout = super()._find_layout(rows, filename)
        if layout is None:
            layout = self._layout_of_bank(rows)
        return layout

    def _layout_of_bank(self, rows):
        """the table of a bank recognised by its header row (``banks.HEADERS``), when neither the file nor the rows
        above the table name the bank (the cartola of Banco BICE has no balance column, which the engine asks of
        a table without a known bank)"""
        for index, row in enumerate(rows[:self.header_rows]):
            bank = banks.HEADERS.get(tuple(self.key(cell) for cell in row if self.text(cell)))
            if not bank:
                continue
            columns, sides = self._columns(row)
            if not columns or not self._accept_columns(columns):
                continue
            if not any(self._date(self._cell(line, columns['date'])) for line in rows[index + 1:index + 30]):
                continue
            return {'header': index, 'columns': columns, 'side_of': sides, 'bank': bank, 'above': rows[:index],
                    'confidence': 2}
        return None

    # ------------------------------------------------------------------
    # The rows around the table
    # ------------------------------------------------------------------

    def _read_details(self, rows):
        info = super()._read_details(rows)
        if 'account' not in info:
            account = self._titled_account(rows)
            if account:
                info['account'] = account
        if 'currency' not in info:
            for row in rows:
                match = CURRENCY.search(' '.join(self.text(cell) for cell in row if self.text(cell)))
                if match:
                    code = match[1].upper()
                    info['currency'] = code if code in ('CLP', 'USD', 'EUR') else (
                        'USD' if code.startswith('D') else 'CLP')
                    break
        return info

    def _titled_account(self, rows):
        """the account number written in the cell after its title (CUENTA, N° de cuenta...) or in the cell below
        it"""
        for index, row in enumerate(rows):
            for column, cell in enumerate(row):
                if self.key(cell) not in ACCOUNT_TITLES:
                    continue
                after = [self.text(value) for value in row[column + 1:] if self.text(value)]
                below = next((self.text(self._cell(line, column)) for line in rows[index + 1:index + 3]
                              if self.text(self._cell(line, column))), '')
                for candidate in (after[:1] or ['']) + [below]:
                    account = self._account_number(candidate)
                    if account:
                        return account
        return None

    def _account_number(self, line, digits=4):
        """an account number written with or without dashes (99-99999-9, 00-123-45678-09), never a date nor a
        RUT"""
        line = RUT.sub(' ', self.text(line))
        found = []
        for candidate in ACCOUNT.findall(line):
            count = sum(char.isdigit() for char in candidate)
            if count >= max(digits, 6) and not NUMERIC_DATE.match(candidate) and not self._date(candidate):
                found.append((count, len(candidate), candidate.upper().replace('*', 'X')))
        if not found:
            return None
        return max(found)[2]

    def _read_summary(self, rows, summary):
        """The summary of the period also gives the totals of the debits and the credits (TOTAL CARGOS, TOTAL
        ABONOS), in the cell after their title or below it."""
        res = super()._read_summary(rows, summary)
        for index, row in enumerate(rows):
            keys = [self.key(cell) for cell in row]
            for position, key in enumerate(keys):
                name = 'debits' if key in DEBIT_TOTALS else 'credits' if key in CREDIT_TOTALS else None
                if not name or name in summary:
                    continue
                value = next((amount for amount in (self._quiet_money(cell) for cell in row[position + 1:])
                              if amount is not None), None)
                if value is None:
                    below = next((line for line in rows[index + 1:] if not self._is_blank(line)), None)
                    value = self._quiet_money(self._cell(below, position)) if below else None
                if value is not None:
                    summary[name] = abs(value)
        return res

    def _finish(self, transactions, info, summary, layout):
        """the totals of the debits and the credits written in the summary must be those of the lines read"""
        for name, total, written in (
                ('debits', -sum(line['amount'] for line in transactions if line['amount'] < 0), 'TOTAL CARGOS'),
                ('credits', sum(line['amount'] for line in transactions if line['amount'] > 0), 'TOTAL ABONOS')):
            if summary.get(name) is not None and round(summary[name] - total, 2):
                raise StatementFileError(
                    'The %s %.2f written in the summary of the statement are not the total of its lines (%.2f): the '
                    'file may be incomplete.' % (written, summary[name], total))
        statement = super()._finish(transactions, info, summary, layout)
        if layout['bank'] == 'bice':
            # the lines without a DOCUMENTO, and those imported before it was used, are found by their content
            statement['match_by_content'] = True
        return statement

    # ------------------------------------------------------------------
    # The lines
    # ------------------------------------------------------------------

    def _transaction(self, row, number, day, label, layout):
        """the code of the bank (CODIGO) is kept in the notes when the description tells the kind of the
        transaction; a number of the description that is the reference (DOCUMENTO) is not written twice"""
        transaction = super()._transaction(row, number, day, label, layout)
        index = layout['columns'].get('transaction_type')
        code = self.text(self._cell(row, index)) if index is not None else ''
        if not transaction:
            return transaction
        if layout['bank'] == 'bice' and not transaction['transaction_id']:
            document = self._clean_ref(self.text(self._cell(row, layout['columns'].get('ref'))))
            transaction['transaction_id'] = document or None
        notes = (transaction['narration'] or '').split('\n')
        if transaction['ref']:
            # the number of the description that is the DOCUMENTO of the line is written once
            notes = [note for note in notes if not (note.endswith(' reference: %s' % transaction['ref'])
                                                    and not note.startswith('Cheque / reference'))]
        if code and transaction['transaction_type'] != code:
            notes.append('Bank code: %s' % code)
        transaction['narration'] = '\n'.join(note for note in notes if note) or None
        return transaction

    def _side_column(self, row, layout, role):
        for index, side_of in layout['side_of'].items():
            if side_of == role:
                side = self.key(self._cell(row, index))
                if side in ('cargo', 'cargos', 'debito', 'giro', 'egreso', 'd', 'dr'):
                    return 'dr'
                if side in ('abono', 'abonos', 'credito', 'deposito', 'ingreso', 'a', 'cr'):
                    return 'cr'
        return None

    # ------------------------------------------------------------------
    # Cells
    # ------------------------------------------------------------------

    def _date(self, value):
        """:return: the date of a cell, written day first as in Chile (09-12-2026, 09/12/2026), or year, month and
        day without separators (20261209, which the Excel cartolas write as a number), or None"""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return self._compact_date(value)
        text = self.text(value)
        if len(text) == 8 and text.isdigit():
            return self._compact_date(int(text))
        return super()._date(value)

    def _compact_date(self, value):
        if isinstance(value, float) and not value.is_integer():
            return None
        value = int(value)
        year, month, day = value // 10000, value // 100 % 100, value % 100
        if not 1990 <= year <= 2100:
            return None
        try:
            return datetime.date(year, month, day)
        except ValueError:
            return None

    def _money(self, value, number_of_row):
        if value is None or isinstance(value, bool) or isinstance(value, (int, float)) \
                or isinstance(value, (datetime.date, datetime.datetime)):
            return super()._money(value, number_of_row)
        text = self.text(value)
        if text in ('', '-', '--', '0', '0.00', '0,00', '.00', 'NA', 'N/A'):
            return (0.0 if text.startswith('0') or text == '.00' else None), None
        side = None
        match = SIDE.search(text)
        if match and match.start() > 0:
            side = 'dr' if (match[1] or match[2]).upper().startswith('D') else 'cr'
            text = text[:match.start()]
        text = text.strip()
        negative = False
        if text.startswith('-'):
            negative, text = True, text[1:].strip()
        text = re.sub(r'(?i)^(?:clp|\$)\s*', '', text)
        text = re.sub(r'(?i)\s*(?:clp|\$)$', '', text).replace(' ', '')
        if text.startswith('(') and text.endswith(')'):
            negative, text = True, text[1:-1]
        if text.endswith('-'):
            negative, text = True, text[:-1]
        if text.startswith('-'):
            negative, text = True, text[1:]
        text = text.lstrip('+')
        try:
            amount = number(text)
        except ValueError:
            return super()._money(value, number_of_row)
        return (-amount if negative else amount), side


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return ChileReader().parse(data, filename, options)

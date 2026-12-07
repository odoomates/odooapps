"""The statements (mutasi rekening, rekening koran) downloaded from the online banking of the Indonesian banks, in
Excel (.xls, .xlsx), CSV or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``): this reader adds the Indonesian banks (``banks.py``: their SWIFT codes and names, the
names of their columns in Indonesian and in English), the way they write amounts (1.500.000,00 or 1,500,000.00, a
side written D/K or DB/CR), dates (day first, Indonesian month names, the day and the month only with the year of
the period of the statement), the pending rows (PEND) left for the next statement, the summary below the table
(Saldo Awal, Mutasi Kredit, Mutasi Debet, Saldo Akhir), and the narration of their BI-FAST, SKN, RTGS transfers,
cheques and giros (``narration.py``). None of the layouts is confirmed by a sample published by a bank
(UNCONFIRMED).

Indonesia has no IBAN: the account number of the file picks the journal. A file without an Indonesian sign (an
Indonesian bank recognised, or rupiah written above the table or in the names of its columns) is left to the
readers of the other countries.
"""
import csv
import datetime
import io
import re
from collections import Counter

from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader, ISO_DATE, \
    NUMERIC_DATE, TIME

from . import banks, narration

MONTHS = {name: number for number, names in enumerate((
    ('jan', 'january', 'januari'), ('feb', 'february', 'februari', 'peb'), ('mar', 'march', 'maret'),
    ('apr', 'april'), ('may', 'mei'), ('jun', 'june', 'juni'), ('jul', 'july', 'juli'),
    ('aug', 'august', 'agu', 'agt', 'ags', 'agustus'), ('sep', 'sept', 'september'),
    ('oct', 'october', 'okt', 'oktober'), ('nov', 'november', 'nop', 'nopember'),
    ('dec', 'december', 'des', 'desember')), start=1) for name in names}
NAMED_DATE = re.compile(r'^(\d{1,2})[/\-. ]*([A-Za-z]{3,9})[/\-., ]*(\d{4}|\d{2})$')
# BCA writes the day and the month only: the year is the one of the period of the statement
DAY_MONTH = re.compile(r'^(\d{1,2})[/\-.](\d{1,2})$')
SIDE = re.compile(r'\s*\(?(CR|DR|DB)\.?\)?\s*$|\s+(C|D|K)\.?\s*$', re.IGNORECASE)
AMOUNT = re.compile(r'^\d+(?:\.\d+)?$')
RUPIAH = re.compile(r'(?<![A-Za-z])(?:IDR|Rp\.?|rupiah)(?![A-Za-z])', re.IGNORECASE)
CURRENCY = re.compile(r'\b(?:currency|kode\s+mata\s+uang|mata\s*uang|valuta)\s*[:;\-]?\s*([A-Z]{3}|Rp)\b',
                      re.IGNORECASE)
PERIOD = re.compile(
    r'(?i)\bperiode?(?:\s+transaksi)?\b\s*[:\-]?\s*(?P<start>[0-9A-Za-z/\-. ]{6,20}?)\s*'
    r'(?:-|s/?d|sd|sampai(?:\s+dengan)?|to|until)\s*(?P<end>[0-9A-Za-z/\-. ]{6,20}?)\s*$')


def number(text):
    """An amount written 1.500.000,00 (Indonesian) or 1,500,000.00: when both signs are used, the last one is the
    decimal sign; when one is used, it is the decimal sign only with one or two digits after it (the rupiah has no
    amounts with three decimals), and a thousands sign otherwise. :raise ValueError: not an amount"""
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


class IndonesianReader(BankTableReader):
    country = 'ID'
    statement_key = 'om_id_bank'
    currencies = ('IDR',)
    currency_marks = (r'rp\.?', r'rupiah')
    ROLE_OF_COLUMN = banks.ROLE_OF_COLUMN
    column_suffixes = ('amount', 'amt', 'idr', 'rp')
    opening_words = ('saldoawal', 'openingbalance', 'openingbal', 'balancebf', 'broughtforward',
                     'balancebroughtforward')
    closing_words = ('saldoakhir', 'closingbalance', 'closingbal', 'balancecf', 'carriedforward',
                     'balancecarriedforward')
    footer_words = (
        'mutasikredit', 'mutasidebet', 'mutasidebit', 'totalmutasi', 'totaltransaksi', 'ringkasan', 'dicetak',
        *BankTableReader.footer_words,
    )
    account_words = re.compile(r'\b(?:a/?c|account|acct|rekening|rek|norek)\b', re.IGNORECASE)
    statement_words = re.compile(r'(?i)statement|transactions|rekening\s+koran|mutasi|laporan\s+transaksi')

    def __init__(self):
        super().__init__()
        self._period = None

    def detect_bank(self, text, iban):
        return banks.detect_bank(text)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank in banks.BANKS else 'Bank'

    def narration(self, label, bank):
        return narration.parse(label)

    def notes(self, details):
        return []

    def in_currency(self, text):
        return bool(RUPIAH.search(text))

    def _read_text(self, text):
        """A CSV file separated by semicolons with amounts written 1,500,000.00 (BNI) has more commas than
        semicolons: the separator is the one that splits most rows into the same number of cells."""
        lines = text.splitlines()[:self.header_rows + 20]
        best, best_score = None, 0
        for delimiter in (',', '\t', ';', '|'):
            if not any(delimiter in line for line in lines):
                continue
            try:
                rows = list(csv.reader(io.StringIO('\n'.join(lines), newline=''), delimiter=delimiter))
            except csv.Error:
                continue
            sizes = Counter(len(row) for row in rows if len(row) > 2)
            score = sizes.most_common(1)[0][1] if sizes else 0
            if score > best_score:
                best, best_score = delimiter, score
        if best is None:
            return super()._read_text(text)
        try:
            return list(csv.reader(io.StringIO(text, newline=''), delimiter=best))
        except csv.Error:
            return []

    # ------------------------------------------------------------------
    # The layout: the period of the statement, the side column without a name, the description in two columns
    # ------------------------------------------------------------------

    def _find_layout(self, rows, filename):
        # the year of the dates written without it is the one of the period above the table
        self._period = self._find_period(rows[:self.header_rows])
        layout = super()._find_layout(rows, filename)
        if layout:
            header = rows[layout['header']]
            labels = [index for index, cell in enumerate(header)
                      if self.ROLE_OF_COLUMN.get(self._column_key(cell)) == 'label']
            layout['labels'] = labels
        return layout

    def _find_period(self, rows):
        """:return: (first day, last day) of the period written above the table, or None"""
        for row in rows:
            line = ' '.join(self.text(cell) for cell in row if self.text(cell) and self.text(cell) not in (':', ';'))
            match = PERIOD.search(line)
            if match:
                start, end = self._date(match['start'].strip()), self._date(match['end'].strip())
                if start and end and start <= end:
                    return start, end
        return None

    def _columns(self, row):
        columns, sides = super()._columns(row)
        if columns and 'amount' in columns and 'amount' not in sides.values():
            # BCA: the column after the amount, without a name, holds CR / DB
            index = columns['amount'] + 1
            if index < len(row) and not self.text(row[index]):
                sides[index] = 'amount'
        return columns, sides

    def _statement(self, rows, layout):
        """The pending rows (PEND) are left out: they come in the next statement with their date. The description
        written in two columns (Mandiri) is read as one."""
        columns, header = layout['columns'], layout['header']
        labels = layout.get('labels') or []
        rows = list(rows)
        for index in range(header + 1, len(rows)):
            row = rows[index]
            if self.key(self._cell(row, columns['date'])) == 'pend':
                rows[index] = []
            elif len(labels) > 1:
                row = list(row)
                parts = [' '.join(self.text(self._cell(row, column)).split()) for column in labels]
                row[columns['label']] = ' / '.join(part for part in parts if part)
                rows[index] = row
        return super()._statement(rows, layout)

    def _read_details(self, rows):
        info = super()._read_details(rows)
        if 'currency' not in info:
            for row in rows:
                match = CURRENCY.search(' '.join(self.text(cell) for cell in row if self.text(cell)))
                if match:
                    info['currency'] = 'IDR' if match[1].lower() == 'rp' else match[1].upper()
                    break
        return info

    def _side_column(self, row, layout, role):
        for index, side_of in layout['side_of'].items():
            if side_of == role:
                side = self.key(self._cell(row, index))
                if side in ('dr', 'db', 'd', 'debit', 'debet', 'withdrawal'):
                    return 'dr'
                if side in ('cr', 'c', 'k', 'kr', 'credit', 'kredit', 'deposit'):
                    return 'cr'
        return None

    # ------------------------------------------------------------------
    # Cells
    # ------------------------------------------------------------------

    def _date(self, value):
        """:return: the date of a cell, written day first as in Indonesia, or None; a day and a month without the
        year (BCA) take the year of the period of the statement"""
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return None
        text = TIME.sub('', self.text(value).lstrip("'"))
        if not text or len(text) > 20:
            return None
        try:
            match = DAY_MONTH.match(text)
            if match:
                return self._day_in_period(int(match[1]), int(match[2])) if self._period else None
            match = NUMERIC_DATE.match(text)
            if match:
                return datetime.date(self.year(match[3]), int(match[2]), int(match[1]))
            match = NAMED_DATE.match(text)
            if match and match[2].lower() in MONTHS:
                return datetime.date(self.year(match[3]), MONTHS[match[2].lower()], int(match[1]))
            match = ISO_DATE.match(text)
            if match:
                return datetime.date(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            return None
        return None

    def _day_in_period(self, day, month):
        """the date of a day and a month in the period of the statement, which may run over a new year"""
        start, end = self._period
        for year in (end.year, start.year):
            candidate = datetime.date(year, month, day)
            if start <= candidate <= end:
                return candidate
        return datetime.date(end.year, month, day)

    def _money(self, value, number_of_row):
        if value is None or isinstance(value, bool) or isinstance(value, (int, float)) \
                or isinstance(value, (datetime.date, datetime.datetime)):
            return super()._money(value, number_of_row)
        text = self.text(value)
        if text in ('', '-', '--', '0', '0.00', '0,00', '.00', 'NA', 'N/A', 'nil', 'Nil'):
            return (0.0 if text.startswith('0') or text == '.00' else None), None
        side = None
        match = SIDE.search(text)
        if match and match.start() > 0:
            side = 'dr' if (match[1] or match[2]).upper().startswith('D') else 'cr'
            text = text[:match.start()]
        text = re.sub(r'(?i)^(idr|rp\.?)\s*', '', text.strip())
        text = re.sub(r'(?i)\s*(idr|rp\.?)$', '', text).replace(' ', '')
        negative = False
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
    return IndonesianReader().parse(data, filename, options)

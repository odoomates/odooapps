"""The statements downloaded from the online banking of the Saudi banks, in Excel (.xls, .xlsx), CSV or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``) through the reader of the GCC banks (``om_l10n_gcc_bank_statement``): this reader adds the Saudi banks
(``banks.py``: their IBAN codes, SWIFT codes and names, the names of their columns), the narration of their
transfers, SADAD payments and cheques (``narration.py``), and the Hijri dates. None of the layouts is confirmed by a
public sample of the bank yet.

The Gregorian date is read when the bank also gives the Hijri one. A statement with Hijri dates only is refused with
a message: the online banking of the Saudi banks also gives the Gregorian dates, and no Hijri calendar table is
shipped.

A file without a Saudi sign (a Saudi bank recognised, a Saudi IBAN, or riyals written above the table or in the
names of its columns) is left to the readers of the other countries; a bank that also works in another country
needs the Saudi IBAN, SWIFT code or riyal as well.
"""
import re

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

from . import banks, narration
from .banks import GccBankReader, normalise

# a Hijri year in a date of the table
HIJRI_YEARS = (1300, 1600)


class SaudiReader(GccBankReader):
    country = 'SA'
    statement_key = 'om_sa_bank'
    ROLE_OF_COLUMN = {**GccBankReader.ROLE_OF_COLUMN, **banks.ROLE_OF_COLUMN}
    # the riyal written SR
    currency_marks = (*GccBankReader.currency_marks, r'sr\.?')
    statement_words = re.compile(r'(?i)statement|transactions|كشف')

    def __init__(self):
        super().__init__()
        # a name of a column followed by the riyal written in Arabic
        self.column_suffixes = (*self.column_suffixes, 'بريال', 'ريال', 'رس')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text, iban)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank else 'Bank'

    def bank_needs_sign(self, bank):
        return banks.BANKS[bank][4]

    def narration(self, label, bank):
        return narration.parse(label)

    def in_currency(self, text):
        return bool(re.search(r'(?<![A-Za-z])SAR(?![A-Za-z])|ريال سعودي|ر\.س', normalise(text), re.IGNORECASE))

    def _adapt_columns(self, columns):
        # the Gregorian date when the bank also gives the Hijri one
        if 'gregorian' in columns:
            columns['date'] = columns['gregorian']
        super()._adapt_columns(columns)
        if 'date' not in columns and 'hijri' in columns:
            # a statement with Hijri dates only: refused by ``_accept_columns`` when it is Saudi
            columns['date'] = None

    def _accept_columns(self, columns):
        if columns.get('date') is None and 'hijri' in columns:
            raise StatementFileError(
                'The statement gives Hijri dates only: download it with the Gregorian dates from the online '
                'banking.')
        return super()._accept_columns(columns)

    def year(self, text):
        year = int(text)
        if HIJRI_YEARS[0] <= year <= HIJRI_YEARS[1]:
            raise StatementFileError(
                'The statement gives Hijri dates (year %s): download it with the Gregorian dates from the online '
                'banking.' % year)
        return super().year(text)


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return SaudiReader().parse(data, filename, options)

"""The statements downloaded from the online banking of the UAE banks, in Excel (.xls, .xlsx), CSV or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``) through the reader of the GCC banks (``om_l10n_gcc_bank_statement``): this reader adds
the UAE banks (``banks.py``: their IBAN codes, SWIFT codes and names, the names of their columns) and the narration
of their transfers and cheques (``narration.py``). None of the layouts is confirmed by a public sample of the bank
yet.

A file without a UAE sign (a UAE bank recognised, a UAE IBAN, or dirhams written above the table or in the names
of its columns) is left to the readers of the other countries.
"""
from odoo.addons.om_l10n_gcc_bank_statement.parsers.gcc_bank import GccBankReader

from . import banks, narration


class UaeReader(GccBankReader):
    country = 'AE'
    statement_key = 'om_ae_bank'
    ROLE_OF_COLUMN = {**GccBankReader.ROLE_OF_COLUMN, **banks.ROLE_OF_COLUMN}
    # the dirham written Dh, Dhs or with its sign
    currency_marks = (*GccBankReader.currency_marks, r'dhs?\.?', '⃃')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text, iban)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank else 'Bank'

    def narration(self, label, bank):
        return narration.parse(label)


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return UaeReader().parse(data, filename, options)

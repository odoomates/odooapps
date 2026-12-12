"""The statements downloaded from the online banking of the Qatari banks, in Excel (.xls, .xlsx), CSV or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``) through the reader of the GCC banks (``om_l10n_gcc_bank_statement``): this reader adds
the Qatari banks (``banks.py``). The columns are read by the English and Arabic names of the GCC reader; no layout
of a Qatari bank is confirmed by a sample yet.

A file without a Qatari sign (a Qatari IBAN, a SWIFT code of a Qatari bank, or riyals written above the table or
in the names of its columns) is left to the readers of the other countries.
"""
from odoo.addons.om_l10n_gcc_bank_statement.parsers.gcc_bank import GccBankReader

from . import banks


class QatarReader(GccBankReader):
    country = 'QA'
    statement_key = 'om_qa_bank'
    # the riyal written QR
    currency_marks = (*GccBankReader.currency_marks, r'qr\.?')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text, iban)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank else 'Bank'

    def bank_needs_sign(self, bank):
        return True


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return QatarReader().parse(data, filename, options)

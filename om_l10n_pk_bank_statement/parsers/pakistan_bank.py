"""The statements downloaded from the online banking of the Pakistani banks, in Excel (.xls, .xlsx), CSV or text.

The table is read by the bank table engine of the statement import (``om_account_bank_statement_import``
``parsers/bank_table.py``): this reader adds the Pakistani banks (``banks.py``: their IBAN codes, SWIFT codes and
names, the names of their columns) and the narration of their IBFT, Raast and RTGS transfers and cheques
(``narration.py``). None of the layouts is confirmed by a sample published by a bank (UNCONFIRMED).

A file without a Pakistani sign (a Pakistani bank recognised, a PK IBAN, or rupees written above the table or in
the names of its columns) is left to the readers of the other countries; Standard Chartered, which works in many
countries, needs the PK IBAN or the rupee as well when only its name is seen.
"""
from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader

from . import banks, narration


class PakistanReader(BankTableReader):
    country = 'PK'
    statement_key = 'om_pk_bank'
    # PKkk BBBB AAAAAAAAAAAAAAAA: four letters of the bank, then sixteen digits of the account
    iban_length = 24
    iban_bank_length = 4
    currencies = ('PKR',)
    currency_marks = (r'rs\.?', r'rupees?')
    ROLE_OF_COLUMN = banks.ROLE_OF_COLUMN
    column_suffixes = ('amount', 'amt', 'pkr', 'rs')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text, iban)

    def bank_name(self, bank):
        return banks.BANKS[bank][0] if bank in banks.BANKS else 'Bank'

    def bank_needs_sign(self, bank):
        return bank == 'scb'

    def narration(self, label, bank):
        return narration.parse(label)


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return PakistanReader().parse(data, filename, options)

"""The CSV and Excel statements downloaded from the online banking of the UK banks, read by the bank table engine
of the statement import (``om_account_bank_statement_import`` ``parsers/bank_table.py``).

UNCONFIRMED: no UK bank publishes the layout of its CSV export. The profiles below follow the files these banks are
commonly seen to give (the titles of their columns); a file whose header matches none of them is still read when it
shows a UK sign (a GB IBAN, or pounds written above the table or in its header) and has a balance column, and is
left to the readers of the other countries otherwise.
"""
import re

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError
from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader

# bank: (name, the titles of the columns its export has (normalised), a bank also working outside the UK)
PROFILES = {
    'monzo': ('Monzo', {'transactionid', 'date', 'name', 'amount', 'currency'}, False),
    'starling': ('Starling Bank', {'date', 'counterparty', 'reference', 'amountgbp'}, False),
    'barclays': ('Barclays', {'number', 'date', 'account', 'amount', 'subcategory', 'memo'}, False),
    'lloyds': ('Lloyds Bank', {'transactiondate', 'transactiontype', 'sortcode', 'accountnumber',
                               'transactiondescription', 'debitamount', 'creditamount'}, False),
    'natwest': ('NatWest', {'date', 'type', 'description', 'value', 'accountnumber'}, False),
    'revolut': ('Revolut Business', {'datecompletedutc', 'id', 'type', 'state', 'description', 'amount',
                                     'paymentcurrency'}, True),
    'wise': ('Wise', {'transferwiseid', 'date', 'amount', 'currency', 'description'}, True),
}
# banks recognised by their name above the table or in the name of the file
NAMES = {
    'barclays': 'barclays', 'hsbc': 'hsbc', 'lloyds': 'lloyds', 'natwest': 'natwest', 'royalbankofscotland': 'rbs',
    'santander': 'santander', 'starling': 'starling', 'monzo': 'monzo', 'nationwide': 'nationwide',
    'metrobank': 'metro', 'tsb': 'tsb', 'halifax': 'halifax', 'tide': 'tide',
}
BANK_NAMES = {
    'hsbc': 'HSBC UK', 'rbs': 'Royal Bank of Scotland', 'santander': 'Santander UK', 'nationwide': 'Nationwide',
    'metro': 'Metro Bank', 'tsb': 'TSB', 'halifax': 'Halifax', 'tide': 'Tide',
    **{key: name for key, (name, _columns, _abroad) in PROFILES.items()},
}
ROLE_OF_COLUMN = {
    # Monzo
    'name': 'partner', 'time': 'time', 'type': 'transaction_type', 'notesandtags': 'notes', 'currency': 'currency',
    # Starling
    'counterparty': 'partner', 'amountgbp': 'amount', 'balancegbp': 'balance', 'spendingcategory': 'category',
    # Barclays
    'memo': 'label', 'subcategory': 'transaction_type', 'account': 'account',
    # Lloyds
    'transactiontype': 'transaction_type', 'sortcode': 'sort_code', 'accountnumber': 'account',
    # NatWest
    'value': 'amount', 'accountname': 'account_name',
    # HSBC, Santander and others
    'paidout': 'debit', 'paidin': 'credit',
    # Revolut Business
    'datecompletedutc': 'date', 'datestartedutc': 'started', 'id': 'transaction_id', 'state': 'state',
    'payer': 'partner', 'paymentcurrency': 'currency', 'fee': 'fee',
    # Wise
    'transferwiseid': 'transaction_id', 'paymentreference': 'ref', 'payername': 'partner', 'payeename': 'partner',
    'merchant': 'partner',
}
# Revolut: the transactions that moved money
DONE_STATES = ('completed', '')


def sort_code_account(text):
    """(sort code, account number) written in ``text``: a GB IBAN, or 6 and 8 digits ('20-32-06 13152170',
    '601613-31926819'); ('', '') otherwise."""
    compact = re.sub(r'\s', '', text or '').upper()
    if re.fullmatch(r'GB\d{2}[A-Z]{4}\d{14}', compact):
        return compact[8:14], compact[14:]
    digits = re.sub(r'\D', '', text or '')
    if len(digits) == 14:
        return digits[:6], digits[6:]
    return '', ''


def journal_sort_code_account(bank_account):
    """(sort code, account number) of the bank account of a journal: its GB IBAN, else its sort code (the clearing
    number labelled "Sort Code") and its account number of 8 digits (7 digits get a leading zero, as UK banks
    do)."""
    number = (bank_account.sanitized_account_number or '').upper()
    if re.fullmatch(r'GB\d{2}[A-Z]{4}\d{14}', number):
        return number[8:14], number[14:]
    if len(number) == 7 and number.isdigit():
        number = '0' + number
    sort_code = re.sub(r'\D', '', bank_account.clearing_number or '')
    return (sort_code if len(sort_code) == 6 else ''), (number if len(number) == 8 and number.isdigit() else '')


class UkReader(BankTableReader):
    country = 'GB'
    statement_key = 'om_uk_bank'
    # GBkk BBBB SSSSSS AAAAAAAA: four letters of the bank, then the sort code and the account number
    iban_length = 22
    iban_bank_length = 4
    currencies = ('GBP',)
    currency_marks = ('£',)
    ROLE_OF_COLUMN = ROLE_OF_COLUMN

    def __init__(self):
        self._profile = None

    # ------------------------------------------------------------------
    # The bank
    # ------------------------------------------------------------------

    def _find_layout(self, rows, filename):
        # the UK exports mostly start with their header: the bank is known by the titles of the columns
        self._profile = None
        for row in rows[:self.header_rows]:
            keys = {self.key(cell) for cell in row if self.text(cell)}
            profile = next((bank for bank, (_name, columns, _abroad) in PROFILES.items() if columns <= keys), None)
            if profile:
                self._profile = profile
                break
        return super()._find_layout(rows, filename)

    def detect_bank(self, text, iban):
        if self._profile:
            return self._profile, 'name'
        key = self.key(text)
        for name, bank in NAMES.items():
            if name in key:
                return bank, 'name'
        return None, None

    def bank_name(self, bank):
        return BANK_NAMES.get(bank, 'Bank')

    def bank_needs_sign(self, bank):
        # a bank known by the columns of its export needs nothing more (Revolut and Wise keep accounts in many
        # currencies: the currency column gives the currency of the statement); a bank known by its name only may
        # be a branch abroad (Barclays, HSBC...): the GB IBAN or pounds are needed too
        return not self._profile

    # ------------------------------------------------------------------
    # The columns
    # ------------------------------------------------------------------

    def _columns(self, row):
        columns, sides = super()._columns(row)
        if columns:
            # Wise: the payer, the payee or the merchant, whichever is written
            roles = self._roles()
            columns['partners'] = tuple(index for index, cell in enumerate(row)
                                        if roles.get(self._column_key(cell)) == 'partner')
        return columns, sides

    def _adapt_columns(self, columns):
        super()._adapt_columns(columns)
        # Starling has no description: the other party is the label
        if 'label' not in columns and 'partner' in columns:
            columns['label'] = columns['partner']

    def text(self, value):
        # the apostrophe some banks write before a text so that Excel keeps it as is
        text = super().text(value)
        return text[1:].strip() if text.startswith("'") else text

    def _statement(self, rows, layout):
        state = layout['columns'].get('state')
        if state is not None:
            # Revolut: pending, declined or reverted payments moved no money (and have no completion date)
            header = layout['header']
            rows = rows[:header + 1] + [row for row in rows[header + 1:]
                                        if self.key(self._cell(row, state)) in DONE_STATES]
        return super()._statement(rows, layout)

    def _transaction(self, row, number, day, label, layout):
        columns = layout['columns']

        def cell(role):
            return self.text(self._cell(row, columns.get(role)))

        transaction = super()._transaction(row, number, day, label, layout)
        if not transaction:
            return transaction
        partner = next((self.text(self._cell(row, index)) for index in columns.get('partners', ())
                        if self.text(self._cell(row, index))), '')
        if partner:
            transaction['partner_name'] = partner
        notes = [note for note in (transaction.get('narration'), cell('notes') and 'Notes: %s' % cell('notes'))
                 if note]
        if 'fee' in columns:
            fee, _side = self._money(self._cell(row, columns['fee']), number)
            if fee:
                # Revolut: the balance is after the fee
                transaction['amount'] = round(transaction['amount'] - abs(fee), 2)
                notes.append('Fee: %.2f' % abs(fee))
        transaction['narration'] = '\n'.join(notes) or None
        transaction['_currency'] = cell('currency').upper() or None
        sort_code, account = sort_code_account(cell('account'))
        if not account and cell('sort_code'):
            sort_code, account = re.sub(r'\D', '', cell('sort_code')), re.sub(r'\D', '', cell('account'))
        transaction['_account'] = sort_code + account if len(sort_code) == 6 and len(account) == 8 else None
        return transaction

    def _finish(self, transactions, info, summary, layout):
        currencies = {transaction.pop('_currency', None) for transaction in transactions} - {None}
        accounts = {transaction.pop('_account', None) for transaction in transactions} - {None}
        if len(currencies) > 1:
            raise StatementFileError('The file mixes several currencies (%s): export one statement per currency.'
                                     % ', '.join(sorted(currencies)))
        if currencies and not info.get('currency'):
            info['currency'] = currencies.pop()
        elif not info.get('currency') and layout['bank'] in ('starling', 'barclays', 'lloyds', 'natwest'):
            info['currency'] = 'GBP'
        if len(accounts) == 1 and not info.get('account'):
            info['account'] = accounts.pop()
        return super()._finish(transactions, info, summary, layout)

    # ------------------------------------------------------------------
    # The journal
    # ------------------------------------------------------------------

    def match_journal(self, statement, journals):
        """The journal of the sort code and account number of the file (written as a GB IBAN or as 6 + 8 digits)
        against the GB IBAN, or the sort code and account number, of the bank account of the journal; the account
        number alone when the journal has no sort code and only one journal has that number."""
        sort_code, account = sort_code_account(statement.get('account_number'))
        if not account:
            return super().match_journal(statement, journals)
        exact = journals.filtered(lambda journal: journal_sort_code_account(journal.bank_account_id)
                                  == (sort_code, account))
        if len(exact) == 1:
            return exact
        loose = journals.filtered(lambda journal: journal_sort_code_account(journal.bank_account_id)
                                  == ('', account))
        return loose if len(loose) == 1 else journals.browse()


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return UkReader().parse(data, filename, options)

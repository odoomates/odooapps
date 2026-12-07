"""The M-Pesa business statements and the statements of the Kenyan banks, in Excel (.xls, .xlsx), CSV or text.

**M-Pesa.** The statement downloaded from the M-Pesa business (organisation) portal has a few rows about the
organisation (its name, its short code, the period) above a table whose columns are, as commonly published::

    Receipt No. | Completion Time | Initiation Time | Details | Transaction Status | Paid In | Withdrawn |
    Balance | Balance Confirmed | Reason Type | Other Party Info | Linked Transaction ID | A/C No.

The personal M-Pesa statement has the first columns only (Receipt No., Completion Time, Details, Transaction Status,
Paid In, Withdrawn, Balance). This layout is not confirmed by a sample or a specification published by Safaricom
(UNCONFIRMED). The table is found by its header row whatever the rows above it; only the completed transactions are
taken (a failed, cancelled or reversed-pending line moves no money); a charge (a withdrawal whose reason type or
details say charge, fee or cost) stays a line of its own. The M-Pesa receipt number is the unique identifier of the
transaction: importing the same statement, or a statement of an overlapping period, again skips the transactions
already imported, in CSV or Excel alike. The account number typed by the customer (A/C No. of a Paybill payment) is
the reference of the line and is added to its label, and the other party is its partner name, so that the bank
reconciliation finds the open invoice whose number the customer typed.

**Banks.** The tables of the Kenyan banks are read by the bank table engine of the statement import
(``om_account_bank_statement_import`` ``parsers/bank_table.py``) with the usual column names; the banks are
recognised by their SWIFT code or their name (``banks.py``). None of their layouts is confirmed by a sample
published by a bank (UNCONFIRMED). A table without a Kenyan sign (a Kenyan bank or Kenyan shillings) is left to the
readers of the other countries.
"""
import datetime
import re

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError
from odoo.addons.om_account_bank_statement_import.parsers.bank_table import BankTableReader, Reading

from . import banks

# the columns of the M-Pesa statement, by their name in lower case without spaces nor punctuation
MPESA_COLUMNS = {
    'receiptno': 'receipt', 'receiptnumber': 'receipt', 'receipt': 'receipt', 'mpesareceiptno': 'receipt',
    'completiontime': 'date', 'completiondate': 'date',
    'initiationtime': 'initiated',
    'details': 'label', 'description': 'label',
    'transactionstatus': 'status', 'status': 'status',
    'paidin': 'credit', 'withdrawn': 'debit', 'withdrawal': 'debit', 'paidout': 'debit',
    'balance': 'balance',
    'balanceconfirmed': 'confirmed',
    'reasontype': 'reason',
    'otherpartyinfo': 'party', 'otherparty': 'party',
    'linkedtransactionid': 'linked',
    'acno': 'account_ref', 'accountno': 'account_ref', 'accountnumber': 'account_ref', 'billrefnumber': 'account_ref',
}
COMPLETED = ('completed', 'complete', 'success', 'successful')
CHARGE = re.compile(r'(?i)\b(?:charges?|fees?|costs?|tariff)\b')
SHORT_CODE = re.compile(
    r'(?i)\b(?:short\s*code|shortcode|pay\s*bill(?:\s*number)?|till(?:\s*number)?|organi[sz]ation\s*number|'
    r'business\s*number)\b[^0-9]{0,20}(\d{5,7})\b')
TIME = re.compile(r'(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AP]M)?', re.IGNORECASE)
# "254712345678 - JANE WANJIKU", "2547******678 - JANE WANJIKU", "600123 - KENYA SUPPLIES LTD"
PARTY = re.compile(r'^\s*[\d*Xx#+]{4,}\s*[-–:]\s*(?P<name>.*\S)\s*$')
# the details of a Paybill payment: "Pay Bill Online from 2547****678 - JANE WANJIKU Acc. INV/2026/00001"
DETAILS_PARTY = re.compile(r'(?i)\b(?:from|to)\s+[\d*Xx#+]{4,}\s*[-–]\s*(?P<name>.+?)\s*(?:\bAcc\.?\s|$)')
DETAILS_ACCOUNT = re.compile(r'(?i)\bAcc(?:ount)?\.?\s*(?:No\.?)?\s*[:#]?\s*(?P<ref>\S+)\s*$')


class KenyaReader(BankTableReader):
    country = 'KE'
    statement_key = 'om_ke_bank'
    currencies = ('KES',)
    currency_marks = (r'kshs?\.?',)
    ROLE_OF_COLUMN = banks.ROLE_OF_COLUMN
    column_suffixes = ('amount', 'amt', 'kes', 'kshs', 'ksh')

    def detect_bank(self, text, iban):
        return banks.detect_bank(text, iban)

    def bank_name(self, bank):
        if bank == 'mpesa':
            return 'M-Pesa'
        return banks.BANKS[bank][0] if bank in banks.BANKS else 'Bank'

    def bank_needs_sign(self, bank):
        return bank in banks.BANKS and banks.BANKS[bank][3]

    # ------------------------------------------------------------------
    # M-Pesa
    # ------------------------------------------------------------------

    def read(self, data, filename):
        if data:
            for rows in self._read_tables(data, (filename or '').lower()):
                header = self._mpesa_header(rows)
                if header is None:
                    continue
                index, columns = header
                try:
                    statement = self._mpesa_statement(rows, index, columns)
                except StatementFileError as error:
                    return Reading(self, 2, error=error)
                return Reading(self, 2, statements=[statement])
        return super().read(data, filename)

    def _mpesa_header(self, rows):
        """ :return: (index of the header row, {role: column index}) of an M-Pesa statement, or None """
        for index, row in enumerate(rows[:self.header_rows]):
            columns = {}
            for position, cell in enumerate(row):
                role = MPESA_COLUMNS.get(self.key(cell))
                if role and role not in columns:
                    columns[role] = position
            if {'receipt', 'date', 'credit', 'debit'} <= columns.keys():
                return index, columns
        return None

    def _mpesa_statement(self, rows, header, columns):
        above = [[self.text(cell) for cell in row if self.text(cell)] for row in rows[:header]]
        short_code = None
        for cells in above:
            match = SHORT_CODE.search(' '.join(cells))
            if match:
                short_code = match[1]
                break
        transactions = []
        for number, row in enumerate(rows[header + 1:], start=header + 2):
            if self._is_blank(row) or self._same_row(row, rows[header]):
                continue
            transaction = self._mpesa_transaction(row, number, columns)
            if transaction:
                transactions.append(transaction)
        if not transactions:
            raise StatementFileError('The M-Pesa statement has no completed transaction.')
        transactions = self._mpesa_order(transactions)
        self._mpesa_unique_ids(transactions)
        opening = closing = None
        if all(transaction['om_ke_balance'] is not None for transaction in transactions) \
                and self._chain_breaks(self._as_chain(transactions)) is None:
            first = transactions[0]
            opening = round(first['om_ke_balance'] - first['amount'], 2)
            closing = transactions[-1]['om_ke_balance']
        for transaction in transactions:
            transaction.pop('moment')
            transaction.pop('row')
        period = '%s - %s' % (transactions[0]['date'].isoformat(), transactions[-1]['date'].isoformat())
        return {
            'name': ' '.join(part for part in ('M-Pesa', short_code, period) if part),
            'date': max(transaction['date'] for transaction in transactions),
            'balance_start': opening,
            'balance_end_real': closing,
            'currency_code': 'KES',
            'account_number': short_code,
            'transactions': transactions,
            'match_by_content': False,
            self.statement_key: 'mpesa',
        }

    def _mpesa_transaction(self, row, number, columns):
        """ :return: the transaction of a row of the M-Pesa table, or None for a row that moved no money """
        def cell(role):
            return self._cell(row, columns.get(role))

        receipt = self.text(cell('receipt'))
        value = cell('date')
        day = self._date(value)
        debit, _side = self._money(cell('debit'), number)
        credit, _side = self._money(cell('credit'), number)
        if not receipt and day is None:
            return None
        if day is None:
            if debit or credit:
                raise StatementFileError('Row %s of the M-Pesa statement has an amount, but its completion time %r '
                                         'cannot be read.' % (number, self.text(value)))
            return None
        status = self.key(cell('status'))
        if status and status not in COMPLETED:
            return None
        if debit and credit:
            raise StatementFileError('Row %s of the M-Pesa statement has both a Paid In and a Withdrawn amount.'
                                     % number)
        amount = round(abs(credit or 0.0) - abs(debit or 0.0), 2)
        if not amount:
            return None
        if not receipt:
            raise StatementFileError('Row %s of the M-Pesa statement has no receipt number.' % number)
        balance, _side = self._money(cell('balance'), number) if columns.get('balance') is not None else (None, None)
        details = ' '.join(self.text(cell('label')).split())
        reason = ' '.join(self.text(cell('reason')).split())
        party = ' '.join(self.text(cell('party')).split())
        account_ref = self.text(cell('account_ref')).strip()
        linked = self.text(cell('linked')).strip()
        if not account_ref:
            match = DETAILS_ACCOUNT.search(details)
            account_ref = match['ref'] if match else ''
        partner_name = self._party_name(party) or self._party_name_of_details(details)
        charge = amount < 0 and bool(CHARGE.search(reason) or CHARGE.search(details))
        label = details or reason or receipt
        if account_ref and account_ref.upper() not in label.upper():
            label = '%s - A/C No. %s' % (label, account_ref)
        notes = [note for note in (
            'M-Pesa receipt: %s' % receipt,
            'Completion time: %s' % self.text(value),
            reason and 'Reason type: %s' % reason,
            party and 'Other party: %s' % party,
            account_ref and 'A/C No.: %s' % account_ref,
            linked and 'Linked transaction: %s' % linked,
        ) if note]
        return {
            'date': day,
            'payment_ref': label,
            'amount': amount,
            'partner_name': partner_name,
            'account_number': None,
            'ref': account_ref or receipt,
            'narration': '\n'.join(notes),
            'transaction_type': 'Charge' if charge and not reason else (reason or None),
            'om_ke_receipt': receipt,
            'om_ke_charge': charge,
            'om_ke_balance': balance,
            'moment': self._moment(day, value),
            'row': number,
        }

    def _party_name(self, party):
        """ the name of the other party written after its phone number or its short code """
        if not party:
            return None
        match = PARTY.match(party)
        if match:
            return match['name']
        return party if not any(char.isdigit() for char in party) else None

    def _party_name_of_details(self, details):
        match = DETAILS_PARTY.search(details or '')
        return match['name'] if match else None

    def _moment(self, day, value):
        """ the completion time of a transaction, to put the transactions of a day in their order """
        if isinstance(value, datetime.datetime):
            return value
        match = TIME.search(self.text(value))
        if not match:
            return datetime.datetime.combine(day, datetime.time())
        hour = int(match[1]) % 24
        if match[4]:
            hour = hour % 12 + (12 if match[4].upper() == 'PM' else 0)
        return datetime.datetime.combine(day, datetime.time(hour, int(match[2]) % 60, int(match[3] or 0) % 60))

    def _as_chain(self, transactions):
        return [{'balance': transaction['om_ke_balance'], 'amount': transaction['amount']}
                for transaction in transactions]

    def _mpesa_order(self, transactions):
        """ :return: the transactions oldest first. M-Pesa writes the newest first: the balances tell the order of
        the transactions of the same second, else the completion times do. """
        if len(transactions) < 2:
            return transactions
        if all(transaction['om_ke_balance'] is not None for transaction in transactions):
            for candidate in (transactions[::-1], transactions):
                if self._chain_breaks(self._as_chain(candidate)) is None:
                    return candidate
        newest_first = transactions[0]['moment'] > transactions[-1]['moment']
        ordered = transactions[::-1] if newest_first else list(transactions)
        return sorted(ordered, key=lambda transaction: transaction['moment'])

    def _mpesa_unique_ids(self, transactions):
        """ The receipt number identifies the transaction; its charge, which may carry the same receipt number,
        gets its own identifier. """
        seen = {}
        for transaction in transactions:
            base = 'KE:MPESA:%s%s' % (transaction['om_ke_receipt'], ':CHARGE' if transaction['om_ke_charge'] else '')
            seen[base] = seen.get(base, 0) + 1
            transaction['unique_import_id'] = base if seen[base] == 1 else '%s:%s' % (base, seen[base])
            transaction.pop('om_ke_charge')


def parse(data, filename, options=None):
    """ See ``om_account_bank_statement_import/parsers/__init__.py``. """
    return KenyaReader().parse(data, filename, options)

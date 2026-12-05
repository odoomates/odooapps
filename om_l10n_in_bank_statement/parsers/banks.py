"""The Indian banks whose statement files are recognised, and the names of the columns of their tables.

A bank is recognised from the rows above the table of its statement (its name, the IFSC code of the branch) or
from the name of the file. The columns are found by their names, the same way for every bank: the banks only
add their own names to the common ones.

``source`` tells where the layout comes from:

* ``sample``: checked against a layout published by the bank or a public sample of its statement;
* ``common``: the layout as the customers of the bank commonly describe it, not checked against a sample.
"""

# code: (name, IFSC prefix, words of the bank in the rows above the table or in the file name, source)
BANKS = {
    'sbi': ('State Bank of India', 'SBIN', ('state bank of india', 'onlinesbi', 'sbi'), 'sample'),
    'hdfc': ('HDFC Bank', 'HDFC', ('hdfc bank', 'hdfc'), 'sample'),
    'icici': ('ICICI Bank', 'ICIC', ('icici bank', 'icici'), 'common'),
    'axis': ('Axis Bank', 'UTIB', ('axis bank', 'axis'), 'common'),
    'kotak': ('Kotak Mahindra Bank', 'KKBK', ('kotak mahindra', 'kotak'), 'common'),
    'federal': ('Federal Bank', 'FDRL', ('federal bank', 'fedbank', 'federal'), 'common'),
    'sib': ('South Indian Bank', 'SIBL', ('south indian bank', 'sibnet'), 'common'),
}

# the role of a column, by its name written in lower case without spaces nor punctuation (and without a
# trailing "inr"): the names used by the Indian banks
COLUMNS = {
    'date': (
        'txndate', 'transactiondate', 'trandate', 'date', 'postdate', 'postingdate', 'txnposteddate',
        'transactionposteddate', 'bookingdate', 'trndate', 'tdate',
    ),
    'value_date': ('valuedate', 'valuedt', 'valuedat', 'valdate', 'valuedte', 'vdate'),
    'label': (
        'description', 'narration', 'particulars', 'transactionremarks', 'remarks', 'details',
        'transactiondetails', 'transactiondescription', 'transactionparticulars', 'narrative',
    ),
    'ref': (
        'refnochequeno', 'chqrefno', 'chqrefnumber', 'chequenumber', 'chqno', 'chequeno', 'refno', 'refnumber',
        'chequedetails', 'chqnorefno', 'chequerefno', 'referenceno', 'referencenumber', 'instrumentno',
        'chqdno', 'chequenorefno', 'refchqno', 'chqrefno', 'chequereferenceno', 'chq', 'cheque',
    ),
    'debit': (
        'debit', 'withdrawalamt', 'withdrawals', 'withdrawal', 'withdrawalamount', 'dr', 'debitamount',
        'withdrawaldr', 'debitamt', 'debits', 'withdrawalsdr', 'debitdr',
    ),
    'credit': (
        'credit', 'depositamt', 'deposits', 'deposit', 'depositamount', 'cr', 'creditamount', 'depositcr',
        'creditamt', 'credits', 'depositscr', 'creditcr',
    ),
    'amount': ('amount', 'transactionamount', 'txnamount', 'tranamount', 'amt'),
    'side': ('drcr', 'crdr', 'debitcredit', 'creditdebit', 'type', 'drcrindicator'),
    'balance': (
        'balance', 'closingbalance', 'availablebalance', 'runningbalance', 'bal', 'balanceamount',
        'availablebal', 'closingbal', 'ledgerbalance',
    ),
    'transaction_id': ('tranid', 'transactionid', 'txnid', 'tranno', 'transactionno'),
    'transaction_type': ('trantype', 'transactiontype', 'txntype', 'mode'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text):
    """ :return: the code of the bank of a statement, from the text of the rows above its table and the name of
    its file (an IFSC code first, then the name of the bank written first), or None """
    upper = text.upper()
    for code, (_name, prefix, _words, _source) in BANKS.items():
        if _has_ifsc(upper, prefix):
            return code
    lower = ' %s ' % _words_only(text.lower())
    found = []
    for code, (_name, _prefix, words, _source) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return min(found)[1] if found else None


def _has_ifsc(upper, prefix):
    index = upper.find(prefix + '0')
    while index != -1:
        code = upper[index:index + 11]
        before = upper[index - 1:index] if index else ' '
        after = upper[index + 11:index + 12]
        if len(code) == 11 and code.isalnum() and not before.isalnum() and not after.isalnum():
            return True
        index = upper.find(prefix + '0', index + 1)
    return False


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

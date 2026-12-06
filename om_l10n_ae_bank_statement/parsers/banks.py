"""The UAE banks whose statement files are recognised, and the names of the columns of their tables.

A bank is recognised from its IBAN (the three digits after the check digits are the code of the bank), its SWIFT
code or its name, in the rows above the table of its statement or in the name of the file. The columns are found
by their names, the same way for every bank: the banks only add their own names to the common ones.

``source`` tells where the layout comes from:

* ``sample``: checked against a layout published by the bank or a public sample of its statement;
* ``common``: the layout as the customers of the bank commonly describe it, not checked against a sample nor a
  specification of the bank. No layout below is confirmed by a public sample yet, nor are the IBAN bank codes
  (they are the codes commonly given for these banks, not taken from a list published by the Central Bank).
"""

# code: (name, IBAN bank code, SWIFT prefix, words of the bank in the rows above the table or the file name, source)
BANKS = {
    'enbd': ('Emirates NBD', '026', 'EBIL', ('emirates nbd', 'emiratesnbd', 'enbd'), 'common'),
    'adcb': ('Abu Dhabi Commercial Bank', '030', 'ADCB', ('abu dhabi commercial bank', 'adcb'), 'common'),
    'fab': ('First Abu Dhabi Bank', '035', 'NBAD', ('first abu dhabi bank', 'bankfab', 'fab'), 'common'),
    'mashreq': ('Mashreq', '033', 'BOML', ('mashreqbank', 'mashreq'), 'common'),
    'dib': ('Dubai Islamic Bank', '024', 'DUIB', ('dubai islamic bank', 'dib'), 'common'),
    'rakbank': ('RAKBANK', '040', 'NRAK', ('national bank of ras al khaimah', 'rakbank', 'rak bank'), 'common'),
    'cbd': ('Commercial Bank of Dubai', '023', 'CBDU', ('commercial bank of dubai', 'cbd'), 'common'),
    'eib': ('Emirates Islamic', '034', 'MEBL', ('emirates islamic', 'emiratesislamic'), 'common'),
}
BANK_OF_CODE = {code: bank for bank, (_name, code, _swift, _words, _source) in BANKS.items()}

# the role of a column, by its name written in lower case without spaces nor punctuation (and without a
# trailing "aed"): the names used by the UAE banks, on top of the names of the GCC banks
COLUMNS = {
    'date': (
        'transactiondate', 'txndate', 'trandate', 'date', 'postingdate', 'postdate', 'bookingdate', 'trxdate',
        'transdate', 'entrydate',
    ),
    'value_date': ('valuedate', 'valuedt', 'valdate', 'effectivedate'),
    'label': (
        'description', 'narration', 'narrative', 'particulars', 'transactiondetails', 'transactiondescription',
        'details', 'remarks', 'transactionremarks', 'transactionnarrative', 'paymentdetails',
    ),
    'ref': (
        'chequeno', 'chequenumber', 'chqno', 'chequenumberreference', 'chequenoreference', 'refno', 'reference',
        'referenceno', 'referencenumber', 'customerreference', 'chequereference', 'chqrefno', 'instrumentno',
        'bankreference',
    ),
    'debit': (
        'debit', 'debits', 'debitamount', 'withdrawal', 'withdrawals', 'withdrawalamount', 'dr', 'moneyout',
        'paidout', 'debitamt',
    ),
    'credit': (
        'credit', 'credits', 'creditamount', 'deposit', 'deposits', 'depositamount', 'cr', 'moneyin', 'paidin',
        'creditamt',
    ),
    'amount': ('amount', 'transactionamount', 'txnamount', 'tranamount'),
    'side': ('drcr', 'crdr', 'debitcredit', 'creditdebit', 'drcrindicator', 'type'),
    'balance': (
        'balance', 'runningbalance', 'availablebalance', 'ledgerbalance', 'closingbalance', 'bookbalance',
        'balanceamount',
    ),
    'transaction_id': ('transactionid', 'transactionreference', 'tranid', 'txnid', 'transactionno'),
    'transaction_type': ('transactiontype', 'trantype', 'txntype'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text, iban=None):
    """ :return: (the code of the bank of a statement, how it was found: 'iban', 'swift' or 'name'), from its IBAN,
    then from the text of the rows above its table and the name of its file (a SWIFT code first, then the name of
    the bank written first), or (None, None) """
    if iban and len(iban) >= 7 and iban[:2] == 'AE' and iban[4:7] in BANK_OF_CODE:
        return BANK_OF_CODE[iban[4:7]], 'iban'
    upper = ' %s ' % _words_only(text.upper())
    for code, (_name, _iban_code, swift, _words, _source) in BANKS.items():
        for size in (8, 11):
            if any(len(word) == size and word.startswith(swift + 'AE') for word in upper.split()):
                return code, 'swift'
    lower = ' %s ' % _words_only(text.lower())
    found = []
    for code, (_name, _iban_code, _swift, words, _source) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

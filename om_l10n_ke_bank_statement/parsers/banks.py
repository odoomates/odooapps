"""The Kenyan banks whose statement files are recognised, and the names of the columns of the tables of Kenya.

A bank is recognised from its SWIFT code or its name, in the rows above the table of its statement or in the name of
the file. Kenya has no IBAN: the journal is found by the account number. The columns are found by their names, the
same way for every bank.

No statement layout of a Kenyan bank is confirmed by a sample or a specification published by the bank
(UNCONFIRMED): the tables are read with the usual column names of bank statements. The SWIFT codes are the commonly
published ones. KCB, Equity, NCBA and Stanbic also work in other countries of the region: their name alone is not
enough, the file must also show Kenyan shillings or the Kenyan SWIFT code.
"""

# code: (name, SWIFT bank code, words of the bank in the rows above the table or the file name, works abroad too)
BANKS = {
    'kcb': ('KCB Bank Kenya', 'KCBL', ('kcb bank kenya', 'kenya commercial bank', 'kcb bank', 'kcb'), True),
    'equity': ('Equity Bank Kenya', 'EQBL', ('equity bank kenya', 'equity bank'), True),
    'coop': ('Co-operative Bank of Kenya', 'KCOO', (
        'co operative bank of kenya', 'cooperative bank of kenya', 'co operative bank', 'cooperative bank',
        'co op bank', 'coop bank'), False),
    'ncba': ('NCBA Bank Kenya', 'CBAF', ('ncba bank kenya', 'ncba bank', 'ncba'), True),
    'stanbic': ('Stanbic Bank Kenya', 'SBIC', ('stanbic bank kenya', 'stanbic bank', 'stanbic'), True),
}
BANK_OF_CODE = {code: bank for bank, (_name, code, _words, _abroad) in BANKS.items()}

# the role of a column, by its name written in lower case without spaces nor punctuation (and without a trailing
# "kes" or "ksh"), on top of the common names of the bank table reader
COLUMNS = {
    'date': ('transactiondate', 'txndate', 'trandate', 'date', 'postingdate', 'postdate', 'bookingdate', 'trxdate'),
    'value_date': ('valuedate', 'valuedt', 'valdate'),
    'label': (
        'description', 'narration', 'narrative', 'particulars', 'transactiondetails', 'transactiondescription',
        'details', 'remarks', 'paymentdetails',
    ),
    'ref': ('chequeno', 'chequenumber', 'chqno', 'refno', 'reference', 'referenceno', 'referencenumber',
            'customerreference', 'bankreference'),
    'debit': ('debit', 'debits', 'debitamount', 'withdrawal', 'withdrawals', 'withdrawn', 'moneyout', 'paidout'),
    'credit': ('credit', 'credits', 'creditamount', 'deposit', 'deposits', 'moneyin', 'paidin'),
    'amount': ('amount', 'transactionamount', 'txnamount'),
    'side': ('drcr', 'crdr', 'debitcredit'),
    'balance': ('balance', 'runningbalance', 'availablebalance', 'ledgerbalance', 'bookbalance'),
    'transaction_id': ('transactionid', 'transactionreference', 'tranid', 'txnid'),
    'transaction_type': ('transactiontype', 'trantype', 'txntype'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text, iban=None):
    """ :return: (the code of the bank of a statement, how it was found: 'swift' or 'name') from the text of the
    rows above its table and the name of its file (a Kenyan SWIFT code first, then the name of the bank written
    first), or (None, None) """
    upper = _words_only(text.upper())
    for word in upper.split():
        # a SWIFT code of a Kenyan bank: the code of the bank, KE and the code of the place (and the branch)
        if len(word) in (8, 11) and word[4:6] == 'KE' and word[:4] in BANK_OF_CODE:
            return BANK_OF_CODE[word[:4]], 'swift'
    lower = ' %s ' % _words_only(text.lower())
    found = []
    for code, (_name, _swift, words, _abroad) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

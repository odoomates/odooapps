"""The Pakistani banks whose statement files are recognised, and the names of the columns of their tables.

A bank is recognised from its IBAN (the four letters after the check digits are the code of the bank), its SWIFT
code or its name, in the rows above the table of its statement or in the name of the file. The columns are found
by their names, the same way for every bank: the banks only add their own names to the common ones.

``source`` tells where the layout comes from:

* ``sample``: checked against a layout published by the bank or a public sample of its statement;
* ``common``: the layout as the customers of the bank commonly describe it, not checked against a sample nor a
  specification of the bank. No statement layout below is confirmed by a public sample yet (UNCONFIRMED). The IBAN
  bank codes are those of the IBFT bank code table published by Allied Bank in its myABL Business guide; the SWIFT
  codes are the commonly published ones.
"""

# code: (name, IBAN bank code, words of the bank in the rows above the table or the file name, source)
BANKS = {
    'hbl': ('Habib Bank Limited', 'HABB', ('habib bank limited', 'habib bank ltd', 'habib bank', 'hbl'), 'common'),
    'ubl': ('United Bank Limited', 'UNIL', ('united bank limited', 'united bank ltd', 'ubl'), 'common'),
    'mcb': ('MCB Bank', 'MUCB', ('mcb bank limited', 'mcb bank', 'muslim commercial bank', 'mcb'), 'common'),
    'meezan': ('Meezan Bank', 'MEZN', ('meezan bank limited', 'meezan bank', 'meezan'), 'common'),
    'abl': ('Allied Bank', 'ABPA', ('allied bank limited', 'allied bank', 'myabl', 'abl'), 'common'),
    'alfalah': ('Bank Alfalah', 'ALFH', ('bank alfalah limited', 'bank alfalah', 'alfalah'), 'common'),
    # Standard Chartered works in many countries: only its Pakistani name, its IBAN or its SWIFT code count
    'scb': ('Standard Chartered Pakistan', 'SCBL', (
        'standard chartered bank pakistan', 'standard chartered pakistan', 'scb pakistan'), 'common'),
    'faysal': ('Faysal Bank', 'FAYS', ('faysal bank limited', 'faysal bank', 'faysal'), 'common'),
}
BANK_OF_CODE = {code: bank for bank, (_name, code, _words, _source) in BANKS.items()}

# the role of a column, by its name written in lower case without spaces nor punctuation (and without a
# trailing "pkr" or "rs"): the names used by the Pakistani banks
COLUMNS = {
    'date': (
        'transactiondate', 'txndate', 'trandate', 'date', 'postingdate', 'postdate', 'bookingdate', 'trxdate',
        'transdate', 'entrydate', 'txndatetime', 'transactiondatetime',
    ),
    'value_date': ('valuedate', 'valuedt', 'valdate', 'effectivedate'),
    'label': (
        'description', 'narration', 'narrative', 'particulars', 'transactiondetails', 'transactiondescription',
        'details', 'remarks', 'transactionremarks', 'transactionparticulars', 'transactionnarration',
        'paymentdetails',
    ),
    'ref': (
        'chequeno', 'chequenumber', 'chqno', 'chequenumberreference', 'chequenoreference', 'refno', 'reference',
        'referenceno', 'referencenumber', 'customerreference', 'chequereference', 'chqrefno', 'instrumentno',
        'instrumentnumber', 'chqddno', 'bankreference',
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
    'transaction_id': ('transactionid', 'transactionreference', 'tranid', 'txnid', 'transactionno', 'stan'),
    'transaction_type': ('transactiontype', 'trantype', 'txntype'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text, iban=None):
    """ :return: (the code of the bank of a statement, how it was found: 'iban', 'swift' or 'name') from its IBAN,
    then from the text of the rows above its table and the name of its file (a SWIFT code first, then the name of
    the bank written first), or (None, None) """
    if iban and len(iban) >= 8 and iban[:2] == 'PK' and iban[4:8] in BANK_OF_CODE:
        return BANK_OF_CODE[iban[4:8]], 'iban'
    upper = ' %s ' % _words_only(text.upper())
    for word in upper.split():
        # a SWIFT code of a Pakistani bank: the code of the bank, PK and the code of the place (and the branch)
        if len(word) in (8, 11) and word[4:6] == 'PK' and word[:4] in BANK_OF_CODE:
            return BANK_OF_CODE[word[:4]], 'swift'
    lower = ' %s ' % _words_only(text.lower())
    found = []
    for code, (_name, _iban_code, words, _source) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

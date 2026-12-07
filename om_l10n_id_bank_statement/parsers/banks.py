"""The Indonesian banks whose statement files are recognised, and the names of the columns of their tables.

A bank is recognised from its SWIFT code or its name, in the rows above the table of its statement or in the name
of the file. Indonesia has no IBAN: the account is the account number of the bank. The columns are found by their
names, Indonesian or English, the same way for every bank: the banks only add their own names to the common ones.

``source`` tells where the layout comes from:

* ``sample``: checked against a layout published by the bank or a public sample of its statement;
* ``common``: the layout as the customers of the bank commonly describe it (and as the public importers of these
  files read it), not checked against a sample nor a specification of the bank. No layout below is confirmed by a
  public sample yet: BCA KlikBCA Bisnis CSV, Mandiri Kopra CSV/Excel, BRI and BNI are all UNCONFIRMED. The MT940
  files of BCA and Mandiri are read by the MT940 reader of the statement import, not here.
"""

# code: (name, SWIFT prefix, words of the bank in the rows above the table or the file name, source)
BANKS = {
    'bca': ('Bank Central Asia (BCA)', 'CENAID', ('bank central asia', 'klikbca', 'bca'), 'common'),
    'mandiri': ('Bank Mandiri', 'BMRIID', ('bank mandiri', 'mandiri', 'kopra', 'mcm'), 'common'),
    'bri': ('Bank Rakyat Indonesia (BRI)', 'BRINID', ('bank rakyat indonesia', 'qlola', 'bri'), 'common'),
    'bni': ('Bank Negara Indonesia (BNI)', 'BNINID', ('bank negara indonesia', 'bnidirect', 'bni'), 'common'),
    'cimb': ('CIMB Niaga', 'BNIAID', ('cimb niaga', 'octo'), 'common'),
    'bsi': ('Bank Syariah Indonesia (BSI)', 'BSMDID', ('bank syariah indonesia', 'bsi'), 'common'),
    'permata': ('PermataBank', 'BBBAID', ('permatabank', 'permata'), 'common'),
    'danamon': ('Bank Danamon', 'BDINID', ('bank danamon', 'danamon'), 'common'),
}

# the role of a column, by its name written in lower case without spaces nor punctuation (and without a
# trailing "idr" or "rp"): the names used by the Indonesian banks, in Indonesian and in English
COLUMNS = {
    'date': (
        'tanggal', 'tanggaltransaksi', 'tgltransaksi', 'tgl', 'tgltrx', 'tanggalposting', 'tglposting',
        'transactiondate', 'txndate', 'trandate', 'date', 'postdate', 'postingdate', 'bookingdate', 'trxdate',
        'transdate', 'entrydate', 'tanggaljam', 'datetime',
    ),
    'value_date': ('tanggalefektif', 'tanggalvaluta', 'tglvaluta', 'valuedate', 'valuedt', 'effectivedate'),
    'label': (
        'keterangan', 'uraian', 'uraiantransaksi', 'deskripsi', 'keterangantransaksi', 'berita', 'remark', 'remarks',
        'description', 'narration', 'narrative', 'particulars', 'transactiondetails', 'transactiondescription',
        'details', 'transactionremarks',
    ),
    'ref': (
        'nomorreferensi', 'noreferensi', 'referensi', 'noref', 'refno', 'reference', 'referenceno',
        'referencenumber', 'nocek', 'nomorcek', 'chequeno', 'nojurnal', 'journalno', 'customerreference',
        'bankreference',
    ),
    'debit': (
        'debet', 'debit', 'mutasidebet', 'mutasidebit', 'debitamount', 'debetamount', 'withdrawal', 'withdrawals',
        'keluar', 'uangkeluar', 'dr', 'db',
    ),
    'credit': (
        'kredit', 'credit', 'mutasikredit', 'creditamount', 'kreditamount', 'deposit', 'deposits', 'masuk',
        'uangmasuk', 'cr',
    ),
    'amount': ('jumlah', 'nominal', 'mutasi', 'amount', 'transactionamount', 'txnamount', 'jumlahmutasi'),
    'side': ('dk', 'kd', 'dbcr', 'crdb', 'drcr', 'crdr', 'debetkredit', 'debitcredit', 'tipe', 'type'),
    'balance': ('saldo', 'saldoakhir', 'balance', 'runningbalance', 'ledgerbalance', 'availablebalance'),
    'transaction_id': ('idtransaksi', 'transactionid', 'notransaksi', 'trxid', 'txnid'),
    'transaction_type': ('jenistransaksi', 'kodetransaksi', 'transactiontype', 'transactioncode', 'trxcode'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text):
    """ :return: (the code of the bank of a statement, how it was found: 'swift' or 'name') from the text of the
    rows above its table and the name of its file (a SWIFT code first, then the name of the bank written first),
    or (None, None) """
    upper = ' %s ' % _words_only(text.upper())
    for code, (_name, swift, _words, _source) in BANKS.items():
        for size in (8, 11):
            if any(len(word) == size and word.startswith(swift) for word in upper.split()):
                return code, 'swift'
    lower = ' %s ' % _words_only(text.lower())
    found = []
    for code, (_name, _swift, words, _source) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

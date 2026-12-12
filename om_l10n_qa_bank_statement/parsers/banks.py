"""The Qatari banks whose statement files are recognised.

A bank is recognised from its IBAN (the four letters after the check digits are the code of the bank), its SWIFT
code or its name, in the rows above the table of its statement or in the name of the file. The columns are found
by the names the GCC banks use (``om_l10n_gcc_bank_statement``), the same way for every bank.

Not confirmed: no statement sample nor specification of these banks was read. The IBAN bank codes are the first
four letters of the SWIFT codes of the banks, as Qatari IBANs are commonly described; they are not taken from a
list published by Qatar Central Bank. A bank recognised by its name only also needs a Qatari IBAN or riyals in
the file: these banks also work outside Qatar and some names are common words.
"""

# code: (name, IBAN bank code = SWIFT prefix, words of the bank in the rows above the table or the file name)
BANKS = {
    'qnb': ('QNB', 'QNBA', ('qatar national bank', 'qnb')),
    'cbq': ('Commercial Bank', 'CBQA', ('commercial bank of qatar', 'commercialbank', 'cbq')),
    'doha': ('Doha Bank', 'DOHB', ('doha bank', 'dohabank')),
    'qib': ('Qatar Islamic Bank', 'QISB', ('qatar islamic bank', 'qib')),
    'dukhan': ('Dukhan Bank', 'BRWA', ('dukhan bank', 'dukhanbank', 'barwa bank')),
}
BANK_OF_CODE = {code: bank for bank, (_name, code, _words) in BANKS.items()}


def detect_bank(text, iban=None):
    """ :return: (the code of the bank of a statement, how it was found: 'iban', 'swift' or 'name'), from its IBAN,
    then from the text of the rows above its table and the name of its file (a SWIFT code first, then the name of
    the bank written first), or (None, None) """
    if iban and len(iban) >= 8 and iban[:2] == 'QA' and iban[4:8] in BANK_OF_CODE:
        return BANK_OF_CODE[iban[4:8]], 'iban'
    upper = ' %s ' % _words_only((text or '').upper())
    for code, (_name, swift, _words) in BANKS.items():
        for size in (8, 11):
            if any(len(word) == size and word.startswith(swift + 'QA') for word in upper.split()):
                return code, 'swift'
    lower = ' %s ' % _words_only((text or '').lower())
    found = []
    for code, (_name, _swift, words) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    return (min(found)[1], 'name') if found else (None, None)


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())

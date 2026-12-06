"""The currencies and the IBANs of the six GCC countries.

Plain Python, nothing here reads the database: the readers of the bank statements of the GCC countries and any
other module may import it.
"""
import re

# the fiscal countries (lower case codes) and their currencies
CURRENCIES = {'ae': 'AED', 'sa': 'SAR', 'om': 'OMR', 'bh': 'BHD', 'qa': 'QAR', 'kw': 'KWD'}

# IBAN of each country: (length, length of the bank code after the check digits, the bank code is letters)
IBANS = {
    'AE': (23, 3, False),
    'SA': (24, 2, False),
    'OM': (23, 3, False),
    'BH': (22, 4, True),
    'QA': (29, 4, True),
    'KW': (30, 4, True),
}


def clean_iban(value):
    """``value`` without spaces nor dashes, in upper case."""
    return re.sub(r'[\s\-]', '', value or '').upper()


def iban_checksum_ok(iban):
    """Whether the check digits of ``iban`` are right (ISO 13616, modulo 97)."""
    if len(iban) < 5 or not iban.isalnum():
        return False
    moved = iban[4:] + iban[:4]
    digits = ''.join(str(int(char, 36)) for char in moved)
    return int(digits) % 97 == 1


def iban_parts(value):
    """:return: {'country', 'bank_code', 'account'} of a GCC IBAN, or None when ``value`` is not one: wrong
    length, bank code or check digits."""
    iban = clean_iban(value)
    spec = IBANS.get(iban[:2])
    if not spec:
        return None
    length, bank_length, letters = spec
    if len(iban) != length or not iban[2:4].isdigit() or not iban_checksum_ok(iban):
        return None
    bank_code = iban[4:4 + bank_length]
    if (letters and not bank_code.isalpha()) or (not letters and not bank_code.isdigit()):
        return None
    return {'country': iban[:2], 'bank_code': bank_code, 'account': iban[4 + bank_length:]}
